"""A registered run as a model record (format `phoskintime-model/1`): one folder that anyone can simulate with
phoskintime alone, published as one Zenodo record per run (docs/decisions.md, 2026-12-26).

`release_model(run_id, out)` writes:

    RUN_CARD.json, run_spec.toml, <mechanism>.toml   copied from the registered run
    MODEL.toml                what the record is (schema/phoskintime-model-1.schema.json)
    model/model.xml           the fitted SBML, from the run's bundle
    model/model.omex          COMBINE archive: the SBML and the README; the bundle's PEtab problem only with data
    bundle/<run>.pkt.zip      only with data
    DATA_LICENSE.md           only with data
    pyproject.toml, uv.lock   phoskintime pinned, as the kit runs it
    simulate.py               simulate, compare with expected/, plot (`# %%` cells)
    expected/                 the timecourse at the run's times, and the tolerances of the comparison
    webapp/                   the static simulator: model curves only (never observed points)
    README.md, CITATION.cff   what the record is and how to cite it
    FILES.sha256              the sha256 of every other file

Two levels, set by the licence: with data (the run is registered public and its licence record lets the data be
redistributed) and without data (everything else). A network goes by reference: its manifest, hashes and command,
never its edges. Unfitted runs get no record. Nothing here publishes; `zenodo.py` does, and only drafts on zenodo.org.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tomllib
import zipfile
from datetime import datetime, timezone
from importlib.metadata import version as _version
from pathlib import Path

import tomlkit

from . import licence as L
from . import register as R
from . import studies as SS
from .util import ROOT, sha256_file

FORMAT = "phoskintime-model/1"
RECORD_LICENCE = "CC-BY-4.0"        # the record's own files (model, curves, scripts): model output, not data
TOLERANCE = {"rtol": 1e-5, "atol": 1e-8}
SCENARIO = "timecourse"
FILES = "FILES.sha256"
RELEASES = {"zenodo.org": "releases.json",                    # per place: models/, private/models/; in git
            "sandbox.zenodo.org": "releases.sandbox.json"}      # test records: not in git (.gitignore)
HERE = Path(__file__).resolve().parent
TEMPLATES = HERE / "templates"
NOT_LEGAL_ADVICE = "This is not legal advice."


class ReleaseError(ValueError):
    pass


def schema_path() -> Path:
    """schema/phoskintime-model-1.schema.json: in the repository's schema/, or in the installed package."""
    for p in (HERE / "schema", HERE.parents[1] / "schema"):
        if (p / "phoskintime-model-1.schema.json").is_file():
            return p / "phoskintime-model-1.schema.json"
    raise FileNotFoundError("schema/phoskintime-model-1.schema.json is missing from this installation")


def find_run(run_id: str, root=ROOT) -> tuple[Path, dict, str]:
    """(folder, card, place) of a registered run. An unfitted run is refused: it gets no record."""
    root = Path(root)
    unfitted = [p for v in R.UNFITTED.values() for p in (root / v).glob(f"*/{run_id}/RUN_CARD.json")]
    if unfitted:
        raise ReleaseError(f"{run_id} is an unfitted run ({unfitted[0].parent.relative_to(root)}): unfitted runs get "
                           "no record (docs/decisions.md, 2026-12-26)")
    hits = [(p, place) for place, v in R.PLACES.items() for p in (root / v).glob(f"*/{run_id}/RUN_CARD.json")]
    if len(hits) != 1:
        raise ReleaseError(f"{run_id}: {len(hits)} registered runs of that id under {', '.join(R.PLACES.values())}")
    card_path, place = hits[0]
    return card_path.parent, json.loads(card_path.read_text()), place


def level_of(card: dict, root=ROOT) -> tuple[bool, str]:
    """(with data, why). Data go into a record only from a run registered public whose licence record, as it stands
    now, lets the data be redistributed."""
    key = card["study_key"]
    if card.get("visibility") != "public":
        return False, "the run is registered private: the record holds no data"
    try:
        lic = L.load(key, root)
    except L.LicenceError as e:
        return False, f"the licence record does not load ({e}): the record holds no data"
    if not L.may_publish_bundle(lic):
        return False, f"licences/{key}.toml does not let the data be redistributed: the record holds no data"
    return True, f"registered public, and licences/{key}.toml lets the data be redistributed ({lic['license']})"


def _member(bundle: Path, suffix: str) -> list[str]:
    with zipfile.ZipFile(bundle) as z:
        return [n for n in z.namelist() if n.endswith(suffix) or f"/{suffix}" in n]


def _times(bundle: Path, card: dict) -> list[float]:
    """The run's times (minutes), from the bundle's trajectories table."""
    import io
    import pandas as pd
    with zipfile.ZipFile(bundle) as z:
        names = [n for n in z.namelist() if n.endswith("tables/trajectories.parquet")]
        if not names:
            raise ReleaseError(f"{bundle.name}: no tables/trajectories.parquet, so the run's times are unknown")
        table = pd.read_parquet(io.BytesIO(z.read(names[0])))
    times = sorted({float(t) for t in table["time"].dropna()})
    if not times:
        raise ReleaseError(f"{bundle.name}: the trajectories table has no times")
    return times


def _petab_members(bundle: Path) -> list[str]:
    with zipfile.ZipFile(bundle) as z:
        return [n for n in z.namelist() if "/petab/v1/" in f"/{n}" and not n.endswith("/")]


def _network(card: dict) -> dict:
    """The run's network, by reference: its terms and hashes (the card's), never its edges."""
    net = card.get("network")
    if not isinstance(net, dict):
        return {"storage": "none"}
    terms = net.get("licences") or {}
    return {"storage": "by reference", "licences": [str(x) for x in terms.get("licences") or []],
            "non_commercial": bool(terms.get("non_commercial")), "no_redistribution": bool(terms.get("no_redistribution")),
            "files_sha256": {str(k): str(v) for k, v in (net.get("files_sha256") or {}).items()},
            "input_sha256": str(net.get("input_sha256") or ""), "ptmweave": str(net.get("ptmweave_version") or ""),
            "command": str(net.get("command") or ""),
            "note": "the network's edges are not in this record's files; the SBML holds the kinase-site reactions the "
                    "fit used"}


def _restricted(network: dict) -> bool:
    return network["storage"] != "none" and (network["non_commercial"] or network["no_redistribution"])


def _study(card: dict) -> dict:
    ref = card.get("data_ref") or {}
    lic = card.get("licence") or {}
    if SS.is_study_source(ref):
        return {"source": SS.SOURCE, "study": ref.get("study"), "doi": ref.get("doi") or "",
                "paper_doi": ref.get("paper_doi") or "", "sha256": ref.get("bundle_sha256") or "",
                "licence": lic.get("license") or ""}
    return {"source": "chronosptm", "study_key": card["study_key"], "doi": ref.get("doi") or lic.get("doi") or "",
            "paper_doi": ref.get("doi") or lic.get("doi") or "", "sha256": ref.get("records_sha256") or "",
            "licence": lic.get("license") or ""}


def _authors(root: Path) -> list[dict]:
    """The registry's authors, from its CITATION.cff (yaml is read by the few keys it needs)."""
    for cff in (root / "CITATION.cff", ROOT / "CITATION.cff"):
        if cff.is_file():
            out, cur = [], None
            for line in cff.read_text().splitlines():
                s = line.strip()
                if s.startswith("- family-names:"):
                    cur = {"family": s.split(":", 1)[1].strip().strip('"')}; out.append(cur)
                elif cur is not None and s.startswith("given-names:"):
                    cur["given"] = s.split(":", 1)[1].strip().strip('"')
                elif cur is not None and s.startswith("orcid:"):
                    cur["orcid"] = s.split(":", 1)[1].strip().strip('"')
                elif s.startswith(("title:", "abstract:", "doi:", "identifiers:", "license:")):
                    cur = None
            if out:
                return [{"name": f"{a['family']}, {a.get('given', '')}".strip(", "), **({"orcid": a["orcid"]} if "orcid" in a else {})}
                        for a in out]
    raise ReleaseError("no CITATION.cff with authors: a record needs its creators")


def _seeds(spec: dict) -> dict:
    fit = spec.get("fit", {})
    return {"seed": int(fit.get("seed", 42)), "n_starts": int(fit.get("n_starts", 4))}


def _related(study: dict) -> list[dict]:
    out = []
    if study.get("source") == SS.SOURCE and study.get("doi"):
        out.append({"identifier": study["doi"], "relation": "isDerivedFrom", "scheme": "doi", "what": "the study version"})
    if study.get("paper_doi") and study.get("paper_doi") != study.get("doi"):
        out.append({"identifier": study["paper_doi"], "relation": "references", "scheme": "doi", "what": "the paper"})
    elif study.get("source") == "chronosptm" and study.get("doi"):
        out.append({"identifier": study["doi"], "relation": "references", "scheme": "doi", "what": "the paper"})
    out.append({"identifier": "https://github.com/bibymaths/phoskintime-models", "relation": "isCompiledBy",
                "scheme": "url", "what": "the kit that made the record"})
    return out


def lock_environment(folder: Path, kit_lock: Path = ROOT / "uv.lock") -> dict:
    """pyproject.toml and uv.lock of the record: phoskintime at the version the kit runs, every package pinned to the
    kit's own lock (`uv lock`, offline from uv's cache when it can, so the record runs what the release ran)."""
    lock = tomllib.loads(kit_lock.read_text())
    pins = {p["name"]: p["version"] for p in lock["package"] if (p.get("source") or {}).get("registry")}
    if "phoskintime" not in pins:
        raise ReleaseError(f"{kit_lock}: phoskintime is not in the kit's lock")

    def write(constraints):
        doc = tomlkit.document()
        doc["project"] = {"name": f"{folder.name.lower().replace('_', '-')}-model", "version": "1",
                          "requires-python": "==3.14.*", "dependencies": [f"phoskintime=={pins['phoskintime']}"]}
        doc["tool"] = {"uv": {"package": False, "constraint-dependencies": sorted(f"{k}=={v}" for k, v in constraints.items())}}
        (folder / "pyproject.toml").write_text(
            "# The environment of this model record: phoskintime and every package it needs, at the versions the record\n"
            "# was made with (uv.lock). `uv run --locked python simulate.py` installs exactly these.\n" + tomlkit.dumps(doc))

    def relock():
        # offline first (uv's cache, no network); a cache without these packages (a fresh machine, CI) locks from
        # the index instead. Every version is pinned by constraint-dependencies either way, so the lock is the same.
        r = subprocess.run(["uv", "lock", "--offline", "--quiet"], cwd=folder, capture_output=True, text=True)
        if r.returncode:
            r = subprocess.run(["uv", "lock", "--quiet"], cwd=folder, capture_output=True, text=True)
        if r.returncode:
            raise ReleaseError(f"uv lock in the record failed: {r.stderr.strip()[-600:]}")

    write(pins); relock()
    used = {p["name"]: p["version"] for p in tomllib.loads((folder / "uv.lock").read_text())["package"]
            if (p.get("source") or {}).get("registry")}
    write(used); relock()                 # pyproject pins only what the record uses
    return used


def _expected(model_xml: Path, times: list[float], out: Path) -> None:
    from .pkt import timecourse
    traj = timecourse(model_xml, times)
    out.mkdir(parents=True, exist_ok=True)
    traj[["scenario", "time", "variable", "value"]].sort_values(["scenario", "variable", "time"]).to_csv(
        out / "timecourse.csv", index=False, float_format="%.17g")
    (out / "tolerances.json").write_text(json.dumps({
        **TOLERANCE, "recorded_with": {"phoskintime": _version("phoskintime")},
        "compare": "numpy.isclose(now, expected, rtol, atol) on value, per scenario, time and variable; every row of "
                   "one must be in the other", "times_unit": "min"}, indent=2) + "\n")


def _omex(folder: Path, bundle: Path, with_data: bool) -> dict:
    from .pkt import write_omex
    entries = [(folder / "model" / "model.xml", "./model.xml", True), (folder / "README.md", "./README.md", False)]
    tmp = folder / ".omex-petab"
    if with_data:
        with zipfile.ZipFile(bundle) as z:
            for name in _petab_members(bundle):
                rel = name.split("petab/v1/", 1)[1]
                target = tmp / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(name))
                entries.append((target, f"./petab/{rel}", False))
    try:
        report = write_omex(folder / "model" / "model.omex", entries)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if report.get("errors"):
        raise ReleaseError(f"model.omex: {report['errors']}")
    return report


def _files_list(folder: Path) -> None:
    lines = [f"{sha256_file(p)}  {p.relative_to(folder).as_posix()}" for p in sorted(folder.rglob("*"))
             if p.is_file() and p.name != FILES]
    (folder / FILES).write_text("\n".join(lines) + "\n")


def _readme(model: dict, card: dict, level_why: str) -> str:
    study = model["study"]
    src = (f"phoskintime-studies {study['study']} (doi:{study['doi']})" if study["source"] == SS.SOURCE
           else f"ChronosPTM study {study['study_key']} (paper doi:{study['doi']})")
    data = model["level"] == "data"
    lines = [
        f"# {model['title']}", "",
        f"A PhosKinTime model fitted to {src}, registered in phoskintime-models as run `{model['id']}`. "
        "This folder is one Zenodo record; it never changes (a new fit is a new run and a new record).", "",
        "## What is here", "",
        "- `model/model.xml`: the fitted model (SBML). `model/model.omex`: a COMBINE archive of it"
        + (" with the run's PEtab problem (measurements included)." if data else ", without the data."),
        "- `simulate.py`: simulates the model with phoskintime and compares it with `expected/`, the curves recorded "
        "when the record was made, within the tolerances in `expected/tolerances.json`.",
        "- `webapp/`: the model in the browser (model curves only). Serve the folder, e.g. `python -m http.server`; "
        "opening `index.html` from disk does not work.",
        "- `RUN_CARD.json`: the run's card from the registry: hashes of the bundle, run spec, mechanism and data.",
        "- `run_spec.toml` and the mechanism file: how the run was set up.",
        "- `MODEL.toml`: what this record is (format " + FORMAT + "); `FILES.sha256`: every file's hash.",
    ]
    if data:
        lines.append(f"- `bundle/`: the run bundle with its inputs, under the data's licence (`DATA_LICENSE.md`).")
    lines += ["", "## Data", "", ("This record holds the study's data: " if data else "This record holds no data of the "
              "study: no run bundle, no PEtab measurements, no observed points. ") + level_why + ".",
              "The fitted parameters and curves are model output, derived from the data; they are not the measured values.",
              "", "## Simulate it", "", "```", "uv run --locked python simulate.py            # simulate, compare, plot",
              "uv run --locked python simulate.py --check    # compare only", "```", "",
              "`uv.lock` pins phoskintime " + model["tools"]["phoskintime"] + " and every package it needs.", "",
              "## What it assumes", "",
              f"- Drive: {(card.get('drive_assumption') or {}).get('statement', 'not recorded')}",
              f"- Starting state: {(card.get('starting_fraction') or {}).get('statement', 'not recorded')}",
              f"- Fit: {(card.get('fit_status') or {}).get('status', 'not recorded')}. A model that ran is not a validated "
              "model; its identifiability is not assessed here.", "",
              "## Network", ""]
    net = model["network"]
    if net["storage"] == "none":
        lines.append("The run used no network.")
    else:
        lines.append(f"Stored by reference: the edges are not in this record ({', '.join(net['licences']) or 'licences not '
                     'recorded'}). `RUN_CARD.json` holds the network's hashes" + (f"; it was built with `{net['command']}`."
                     if net["command"] else "."))
    lines += ["", "## Licence and citation", "",
              f"The record's own files are {RECORD_LICENCE}" + (f"; the data in `bundle/` are under the licence in "
              "`DATA_LICENSE.md`." if data else "."), f"Cite the record (`CITATION.cff`) and the study ({src}). "
              + NOT_LEGAL_ADVICE, ""]
    return "\n".join(lines)


def _citation(model: dict) -> str:
    def q(s):
        return json.dumps(str(s))
    lines = ["cff-version: 1.2.0", 'message: "If you use this model, please cite this record and the study it was fitted to."',
             "type: dataset", f"title: {q(model['title'])}", "authors:"]
    for a in model["authors"]:
        fam, _, giv = a["name"].partition(", ")
        lines += [f"  - family-names: {q(fam)}"] + ([f"    given-names: {q(giv)}"] if giv else []) + \
                 ([f"    orcid: {q(a['orcid'])}"] if a.get("orcid") else [])
    lines += [f"license: {RECORD_LICENCE}", f"version: {q(model['version'])}", f"date-released: {model['created'][:10]}",
              "keywords:", '  - "PhosKinTime"', '  - "phoskintime-model"', '  - "kinetic model"', "references:"]
    for r in model["related_identifiers"]:
        if r["scheme"] == "doi":
            lines += [f"  - type: {'dataset' if r['relation'] == 'isDerivedFrom' else 'article'}",
                      f"    title: {q(r['what'])}", "    authors:", '      - name: "see the DOI"', f"    doi: {q(r['identifier'])}"]
    lines += ["  - type: software", '    title: "PhosKinTime"', "    authors:", '      - name: "PhosKinTime authors"',
              f"    version: {q(model['tools']['phoskintime'])}"]
    return "\n".join(lines) + "\n"


def synthetic(card: dict) -> bool:
    """The run's data are invented or emulated (a test run): such a record goes to the sandbox only."""
    ref = card.get("data_ref") or {}
    codes = [w.get("code") for w in (card.get("bundle") or {}).get("warnings", [])]
    return "synthetic" in codes or bool(ref.get("emulated")) or ref.get("data_origin") == "invented"


def model_record(card: dict, card_bytes: bytes, spec: dict, root: Path, with_data: bool, level_why: str,
                 tools: dict) -> dict:
    study = _study(card)
    where = study.get("study") or study.get("study_key")
    return {
        "format": FORMAT, "id": card["run_id"], "version": "v1", "kind": "fitted",
        "title": f"PhosKinTime model {card['run_id']} ({where})",
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "level": "data" if with_data else "no data", "level_reason": level_why,
        "licence": RECORD_LICENCE, "synthetic": synthetic(card),
        "study": study,
        "run": {"card_sha256": hashlib.sha256(card_bytes).hexdigest(), "bundle_file": card["bundle"]["file"],
                "bundle_sha256": card["bundle"]["sha256"], "run_spec_sha256": card["run_spec_sha256"],
                "mechanism_file": card["mechanism"]["file"], "mechanism_sha256": card["mechanism"]["sha256"],
                "registered_utc": card["registered_utc"], "visibility": card["visibility"],
                "fit_status": str((card.get("fit_status") or {}).get("status", "not recorded")),
                "seeds": _seeds(spec)},
        "network": _network(card),
        "tools": {"phoskintime": tools["phoskintime"], "phoskintime-models": _version("phoskintime-models"),
                  "python": "3.14", "locked_packages": len(tools)},
        "contents": {
            "model_xml": "the fitted SBML, from the run bundle (provenance/model/model.xml)",
            "omex": "SBML and README, with the bundle's PEtab problem" if with_data else "SBML and README; no PEtab, no data",
            "bundle": "included, under DATA_LICENSE.md" if with_data else "not included: " + level_why,
            "webapp": "model curves only; observed points are never attached",
            "expected": f"the timecourse at the run's times, compared within rtol {TOLERANCE['rtol']}, atol {TOLERANCE['atol']}",
            "network": "by reference: manifest and hashes in RUN_CARD.json, never the edges"},
        "authors": _authors(root),
        "related_identifiers": _related(study),
    }


def release_model(run_id: str, out, *, root=ROOT, kit_lock: Path | None = None) -> Path:
    """Write the model record of a registered run to `out` (a new folder); returns its MODEL.toml."""
    from .pkt import bundle_sbml, webapp_of_model
    root, out = Path(root), Path(out).resolve()
    folder, card, place = find_run(run_id, root)
    if card.get("kind") != "fitted":
        raise ReleaseError(f"{run_id}: kind {card.get('kind')!r}; only fitted runs get a record")
    if card.get("WARNING"):
        raise ReleaseError(f"{run_id}: {card['WARNING']}; such a run gets no record")
    bundle = folder / card["bundle"]["file"]
    if sha256_file(bundle) != card["bundle"]["sha256"]:
        raise ReleaseError(f"{bundle}: its sha256 is not the card's; run pkt-models verify")
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    with_data, why = level_of(card, root)
    if with_data and _restricted(_network(card)) and (edges := R.edges_in_bundle(bundle)):
        with_data = False
        why = (f"the bundle holds the network's edges ({', '.join(edges[:3])}), whose terms keep them out of a record "
               "(the network goes by reference): the record holds no data")
    out.mkdir(parents=True, exist_ok=True)
    card_bytes = (folder / "RUN_CARD.json").read_bytes()
    (out / "RUN_CARD.json").write_bytes(card_bytes)
    shutil.copyfile(folder / "run_spec.toml", out / "run_spec.toml")
    shutil.copyfile(folder / card["mechanism"]["file"], out / card["mechanism"]["file"])
    (out / "model").mkdir()
    try:
        sbml = bundle_sbml(bundle)
    except Exception as e:                      # the library's ModelError: the bundle holds no model
        raise ReleaseError(f"{bundle.name}: no fitted model in the bundle ({e})") from None
    (out / "model" / "model.xml").write_text(sbml, encoding="utf-8")
    times = _times(bundle, card)
    _expected(out / "model" / "model.xml", times, out / "expected")
    tools = lock_environment(out, kit_lock or ROOT / "uv.lock")
    shutil.copyfile(TEMPLATES / "simulate.py", out / "simulate.py")
    webapp = webapp_of_model(out / "model" / "model.xml", out / ".webapp", end=max(times))
    shutil.copytree(webapp, out / "webapp")
    shutil.rmtree(out / ".webapp", ignore_errors=True)
    if with_data:
        (out / "bundle").mkdir()
        shutil.copyfile(bundle, out / "bundle" / bundle.name)
        shutil.copyfile(folder / R.DATA_LICENCE, out / R.DATA_LICENCE)
    spec = tomllib.loads((folder / "run_spec.toml").read_text())
    model = model_record(card, card_bytes, spec, root, with_data, why, tools)
    (out / "README.md").write_text(_readme(model, card, why))
    _omex(out, bundle, with_data)
    (out / "CITATION.cff").write_text(_citation(model))
    (out / "MODEL.toml").write_text("# A PhosKinTime model record (" + FORMAT + "), written by pkt-models release-model.\n"
                                    + tomlkit.dumps(model))
    problems = check_schema(out)
    if problems:
        raise ReleaseError("MODEL.toml does not follow the schema: " + "; ".join(problems))
    _files_list(out)
    return out / "MODEL.toml"


def check_schema(folder) -> list[str]:
    import jsonschema
    model = tomllib.loads((Path(folder) / "MODEL.toml").read_text())
    schema = json.loads(schema_path().read_text())
    return [f"{'/'.join(map(str, e.absolute_path)) or '(top)'}: {e.message}"
            for e in sorted(jsonschema.Draft202012Validator(schema).iter_errors(model), key=lambda e: list(e.absolute_path))]


# ---- the archive, the register of releases, and the checks ---------------------------------------------------------
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
RELEASES_FORMAT = "phoskintime-models-releases/1"
EDGE_FILES = ("edges.csv", "edges.parquet", "nodes.csv", "nodes.parquet", "network_entities.csv")


def archive(folder, target) -> dict:
    """The record as one deterministic zip, as phoskintime-studies writes its bundles: entries `<run id>/<path>`
    sorted, timestamps 1980-01-01, mode 0644, deflate level 9. Returns file, sha256, md5 and size."""
    folder, target = Path(folder), Path(target)
    name = tomllib.loads((folder / "MODEL.toml").read_text())["id"]
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w") as z:
        for p in sorted((p for p in folder.rglob("*") if p.is_file()), key=lambda p: p.relative_to(folder).as_posix()):
            info = zipfile.ZipInfo(f"{name}/{p.relative_to(folder).as_posix()}", date_time=FIXED_TIME)
            info.compress_type, info.create_system, info.external_attr = zipfile.ZIP_DEFLATED, 3, 0o100644 << 16
            z.writestr(info, p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    raw = target.read_bytes()
    return {"file": target.name, "sha256": hashlib.sha256(raw).hexdigest(), "md5": hashlib.md5(raw).hexdigest(),
            "size": len(raw)}


def archive_name(run_id: str) -> str:
    """`<run id>-model-v1.zip`: never `<Id>-v<n>.zip`, the name of a study bundle in phoskintime-studies."""
    return f"{run_id}-model-v1.zip"


def releases_path(place: str, root=ROOT, host: str = "zenodo.org") -> Path:
    return Path(root) / R.PLACES[place] / RELEASES[host]


def load_releases(place: str, root=ROOT, host: str = "zenodo.org") -> dict:
    p = releases_path(place, root, host)
    return json.loads(p.read_text()) if p.is_file() else {"format": RELEASES_FORMAT, "releases": []}


def release_entry(run_id: str, host: str, root=ROOT) -> dict | None:
    _, _, place = find_run(run_id, root)
    hits = [e for e in load_releases(place, root, host)["releases"] if e["run_id"] == run_id]
    return hits[0] if hits else None


def record_release(run_id: str, entry: dict, root=ROOT) -> Path:
    """Add or update the run's entry in the register of its place and host (releases.json for zenodo.org,
    releases.sandbox.json for test records)."""
    _, card, place = find_run(run_id, root)
    host = entry["record"]["host"]
    doc = load_releases(place, root, host)
    doc["releases"] = [e for e in doc["releases"] if e["run_id"] != run_id]
    doc["releases"].append({"run_id": run_id, "study_key": card["study_key"], **entry})
    doc["releases"].sort(key=lambda e: (e["study_key"], e["run_id"]))
    p = releases_path(place, root, host)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    return p


def _listed(folder: Path) -> dict[str, str]:
    out = {}
    for line in (folder / FILES).read_text().splitlines():
        if line.strip():
            sha, _, rel = line.partition("  ")
            out[rel] = sha
    return out


def _webapp_has_data(folder: Path) -> list[str]:
    found = []
    for b in (folder / "webapp").rglob("bundle.json"):
        doc = json.loads(b.read_text())
        for answer in (doc.get("answers") or {}).values():
            for name, panel in (answer.get("panels") or {}).items():
                if (panel.get("declaration") or {}).get("data") or (panel.get("data") or {}).get("series"):
                    found.append(f"{b.relative_to(folder)} panel {name}")
    return found


def _omex_petab(folder: Path) -> list[str]:
    p = folder / "model" / "model.omex"
    if not p.is_file():
        return []
    with zipfile.ZipFile(p) as z:
        return [n for n in z.namelist() if "petab" in n.lower() or n.lower().endswith(("measurements.tsv", "measurement.tsv"))]


def verify_record(folder, root=ROOT, registry: bool = True) -> list[str]:
    """What shows that a record folder is not the registered run's, has changed, or holds data it may not hold.
    registry=False: a record downloaded elsewhere, checked on its own (its files, schema, card and level)."""
    folder, errs = Path(folder), []
    if not (folder / "MODEL.toml").is_file() or not (folder / FILES).is_file():
        return [f"{folder}: no MODEL.toml or {FILES}: not a model record"]
    listed = _listed(folder)
    there = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p.name != FILES}
    errs += [f"{rel}: in the record, not in {FILES}" for rel in sorted(there - set(listed))]
    errs += [f"{rel}: listed in {FILES}, missing" for rel in sorted(set(listed) - there)]
    errs += [f"{rel}: sha256 changed" for rel in sorted(there & set(listed)) if sha256_file(folder / rel) != listed[rel]]
    errs += [f"MODEL.toml: {e}" for e in check_schema(folder)]
    model = tomllib.loads((folder / "MODEL.toml").read_text())
    if hashlib.sha256((folder / "RUN_CARD.json").read_bytes()).hexdigest() != model["run"]["card_sha256"]:
        errs.append("RUN_CARD.json: not the card MODEL.toml names")
    reg = card = None
    if registry:
        try:
            reg, card, _ = find_run(model["id"], root)
        except ReleaseError as e:
            errs.append(f"the registry: {e}")
    if reg is not None:
        if (reg / "RUN_CARD.json").read_bytes() != (folder / "RUN_CARD.json").read_bytes():
            errs.append(f"RUN_CARD.json: not the registered card of {model['id']}")
        if card["bundle"]["sha256"] != model["run"]["bundle_sha256"]:
            errs.append("MODEL.toml run.bundle_sha256 is not the registered bundle's")
    data = model["level"] == "data"
    bundles = [p for p in folder.rglob("*.pkt.zip")]
    if not data:
        errs += [f"{p.relative_to(folder)}: a run bundle in a record without data" for p in bundles]
        if (folder / R.DATA_LICENCE).exists():
            errs.append(f"{R.DATA_LICENCE}: in a record without data")
        errs += [f"model/model.omex holds {n}: PEtab in a record without data" for n in _omex_petab(folder)]
    else:
        want = folder / "bundle" / model["run"]["bundle_file"]
        if not want.is_file() or sha256_file(want) != model["run"]["bundle_sha256"]:
            errs.append(f"bundle/{model['run']['bundle_file']}: missing or not the registered bundle")
    errs += [f"{w}: observed points in the web app" for w in _webapp_has_data(folder)]
    errs += [f"{p.relative_to(folder)}: network tables in the record (the network goes by reference)"
             for p in folder.rglob("*") if p.name in EDGE_FILES]
    return errs


def verify_release(run_id: str, record=None, archive_file=None, root=ROOT) -> tuple[list[str], list[str]]:
    """(errors, notes) of a run's release: the register entry, the record and the registered card, both ways."""
    errs, notes = [], []
    folder, card, place = find_run(run_id, root)
    entries = [e for host in RELEASES for e in load_releases(place, root, host)["releases"] if e["run_id"] == run_id]
    card_sha = hashlib.sha256((folder / "RUN_CARD.json").read_bytes()).hexdigest()
    if not entries:
        notes.append(f"{run_id}: no release recorded in {R.PLACES[place]}/{RELEASES['zenodo.org']} or "
                     f"{RELEASES['sandbox.zenodo.org']} (no draft yet)")
    for e in entries:
        where = f"releases.json ({e['record']['host']}, {e['record'].get('doi') or 'no DOI'})"
        if e["card_sha256"] != card_sha:
            errs.append(f"{where}: names another card than the registered one")
    if record is not None:
        errs += verify_record(record, root)
        files_sha = sha256_file(Path(record) / FILES) if (Path(record) / FILES).is_file() else None
        for e in entries:
            if e.get("files_sha256") != files_sha:
                errs.append(f"releases.json ({e['record']['host']}): another record than {record} ({FILES} differs)")
    if archive_file is not None:
        sha = sha256_file(archive_file)
        if entries and all(e["archive"]["sha256"] != sha for e in entries):
            errs.append(f"{Path(archive_file).name}: sha256 {sha} is not a recorded release's")
    return errs, notes


def verify_registered_releases(root=ROOT) -> list[str]:
    """Every entry of releases.json names a registered run and its card as it is now (for `pkt-models verify`)."""
    errs = []
    for place in R.PLACES:
        for e in (e for host in RELEASES for e in load_releases(place, root, host)["releases"]):
            try:
                folder, _, there = find_run(e["run_id"], root)
            except ReleaseError as x:
                errs.append(f"{R.PLACES[place]}/{RELEASES[e['record']['host']]}: {x}")
                continue
            if there != place:
                errs.append(f"{e['run_id']}: released from {place}, registered {there}")
            elif hashlib.sha256((folder / "RUN_CARD.json").read_bytes()).hexdigest() != e["card_sha256"]:
                errs.append(f"{e['run_id']}: the released card is not the registered one")
    return errs
