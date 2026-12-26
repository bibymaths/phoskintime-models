"""A published phoskintime-studies version as the data of a run: `id@version` -> index -> record -> download -> sha256
-> unpack -> the fetched-folder contract (`data.xlsx`, `ids_input.csv`, `ids.csv`, `long.csv`, `data_ref.json`).

The resolution is copied from phoskintime-studies' `tools/fetch.py` (`load_index`, `resolve`, `record_url`,
`fetch_study`), not imported: the studies repository is not a dependency. Its formats: a study bundle
(`phoskintime-study/1`, a deterministic zip of one study folder, entries `<id>/<path>`) and the index
(`phoskintime-study-index/1`: per published version the DOI, file URL, sha256, md5 and size).

- The index: `--index` (a path or an https URL), else `$PKTMODELS_STUDY_INDEX`, else the studies repository's published
  `index.json`. An index is cached per host (`<cache>/index.<host>.json`); offline, only a local file or that copy.
- The bundle: downloaded only over https from the index's host (zenodo.org or sandbox.zenodo.org), after the record
  (Zenodo's records API, by the DOI's record number) is shown to serve the file the index names; a local index may name
  a local file (tests). The sha256 and md5 must be the index's, or nothing is kept. Cached under
  `<cache>/studies/<host>/<id>/<version>/` (`$PKTMODELS_CACHE`, default `~/.cache/pktmodels`).
- Unpacking refuses any entry outside `<id>/`, an absolute or `..` path, and a link. The bundle's `study.toml` must
  name the id, version and format the index gives.
- Ids: the workbook's own. A phospho row takes its `ptm_id`; a protein or mRNA row its accession, as phoskintime reads
  a study folder without an id table. Rows that phoskintime would send to ptmweave map must be the ones the kit
  lists, or the fetch is refused. Values, units and value types stay as the bundle gives them: nothing is converted.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import tomllib
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import fetch as F
from .util import sha256_file

SOURCE = "phoskintime-studies"
INDEX_FORMAT = "phoskintime-study-index/1"
BUNDLE_FORMAT = "phoskintime-study/1"
HOSTS = ("zenodo.org", "sandbox.zenodo.org")
STUDY_ID = re.compile(r"[A-Z][A-Za-z]+[0-9]{4}[a-z]?")
VERSION = re.compile(r"v[1-9][0-9]*")
INDEX_ENV, CACHE_ENV = "PKTMODELS_STUDY_INDEX", "PKTMODELS_CACHE"
DEFAULT_INDEX = "https://raw.githubusercontent.com/bibymaths/phoskintime-studies/main/index.json"
STUDY_DIR = "study"                 # the unpacked bundle, in the fetched folder: <out>/study/<id>/
TIMEOUT = 300
LICENCE_IDS = {"CC BY 4.0": "CC-BY-4.0", "CC BY-NC 4.0": "CC-BY-NC-4.0", "CC0": "CC0", "CC0 1.0": "CC0",
               "public domain": "public-domain"}


class StudySourceError(ValueError):
    pass


def parse(spec: str) -> tuple[str, str]:
    """`Russier2025@v1` -> ("Russier2025", "v1"). The version is required: a run names the data it was fitted to."""
    sid, at, ver = str(spec).partition("@")
    if not (at and STUDY_ID.fullmatch(sid) and VERSION.fullmatch(ver)):
        raise StudySourceError(f"{spec!r}: a study version is <id>@v<n>, such as Russier2025@v1")
    return sid, ver


def cache_root() -> Path:
    return Path(os.environ.get(CACHE_ENV) or Path.home() / ".cache" / "pktmodels").expanduser()


def _https(url: str) -> bool:
    return urllib.parse.urlsplit(url).scheme == "https"


def _open(url: str):
    if not _https(url):
        raise StudySourceError(f"{url}: only https is read")
    req = urllib.request.Request(url, headers={"User-Agent": "pkt-models", "Accept": "application/json, */*"})
    return urllib.request.urlopen(req, timeout=TIMEOUT)


def _check_index(idx, src: str) -> str:
    """The index's host, after checking its format; an index that is not one is refused."""
    if not isinstance(idx, dict) or idx.get("format") != INDEX_FORMAT:
        got = idx.get("format") if isinstance(idx, dict) else type(idx).__name__
        raise StudySourceError(f"{src}: index format {got!r}, expected {INDEX_FORMAT!r}")
    host = (idx.get("source") or {}).get("host")
    if host not in HOSTS:
        raise StudySourceError(f"{src}: index host {host!r} is not one of {HOSTS}")
    if not isinstance(idx.get("studies"), list):
        raise StudySourceError(f"{src}: the index lists no studies")
    return host


def load_index(index: str | None = None, *, offline: bool = False) -> tuple[dict, str, bool]:
    """(index, where it came from, whether it is a local file). Online: the given path or URL, else $PKTMODELS_STUDY_INDEX,
    else the studies repository's index.json; a URL's index is cached as <cache>/index.<host>.json. Offline: a local
    file, else the cached zenodo.org index."""
    src = index or os.environ.get(INDEX_ENV) or DEFAULT_INDEX
    if _https(src):
        if offline:
            cached = cache_root() / f"index.{HOSTS[0]}.json"
            if index or not cached.is_file():
                raise StudySourceError(f"offline: {src} is a URL; give a local index file (cached: {cached})")
            idx = json.loads(cached.read_text())
            _check_index(idx, str(cached))
            return idx, src, False
        with _open(src) as r:
            idx = json.load(r)
        host = _check_index(idx, src)
        cached = cache_root() / f"index.{host}.json"
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(idx, indent=1, sort_keys=True) + "\n")
        return idx, src, False
    if urllib.parse.urlsplit(src).scheme not in ("", "file"):
        raise StudySourceError(f"{src}: an index is a local file or an https URL")
    path = Path(urllib.parse.urlsplit(src).path if src.startswith("file:") else src).expanduser().resolve()
    if not path.is_file():
        raise StudySourceError(f"no index at {path}")
    idx = json.loads(path.read_text())
    _check_index(idx, str(path))
    return idx, str(path), True


def resolve(idx: dict, spec: str) -> dict:
    """The index entry of id@version: exactly one, naming a study bundle."""
    sid, ver = parse(spec)
    hits = [e for e in idx["studies"] if e.get("id") == sid and e.get("version") == ver]
    if len(hits) != 1:
        known = sorted(f"{e.get('id')}@{e.get('version')}" for e in idx["studies"] if e.get("id") == sid)
        raise StudySourceError(f"{spec}: {len(hits)} entries in the index (versions of {sid}: {known or 'none'})")
    e = hits[0]
    if e.get("file") != f"{sid}-{ver}.zip" or e.get("bundle_format") != BUNDLE_FORMAT \
            or not re.fullmatch(r"[0-9a-f]{64}", str(e.get("sha256", ""))):
        raise StudySourceError(f"{spec}: the index entry (file {e.get('file')!r}, format {e.get('bundle_format')!r}) "
                               "is not a study bundle with a sha256")
    return e


def record_url(e: dict, host: str) -> str:
    """The bundle's download link, as the DOI's record serves it (GET /api/records/<id> on the index's host). A Zenodo
    DOI ends in zenodo.<record id>; sandbox DOIs (prefix 10.5072) are not registered at doi.org."""
    recid = str(e["doi"]).rsplit("zenodo.", 1)[-1]
    if not recid.isdigit():
        raise StudySourceError(f"{e['id']}@{e['version']}: DOI {e['doi']} names no Zenodo record")
    with _open(f"https://{host}/api/records/{recid}") as r:
        rec = json.load(r)
    links = [f["links"]["self"] for f in rec.get("files", []) if f.get("key") == e["file"]]
    if links != [e["url"]]:
        raise StudySourceError(f"{e['id']}@{e['version']}: record {recid} serves {links}, the index says {e['url']}")
    if urllib.parse.urlsplit(links[0]).hostname != host:
        raise StudySourceError(f"{e['id']}@{e['version']}: the file is served from another host than {host}")
    return links[0]


def _hashes(path: Path) -> tuple[str, str]:
    s, m = hashlib.sha256(), hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            s.update(chunk); m.update(chunk)
    return s.hexdigest(), m.hexdigest()


def download(e: dict, idx: dict, *, local_index: bool, index_dir: Path | None = None, offline: bool = False) -> Path:
    """The cached bundle of an index entry, downloaded if needed; its sha256 and md5 are the index's."""
    host = idx["source"]["host"]
    target = cache_root() / "studies" / host / e["id"] / e["version"] / e["file"]
    if target.is_file() and _hashes(target) == (e["sha256"], e.get("md5", _hashes(target)[1])):
        return target
    if offline and not local_index:
        raise StudySourceError(f"{e['id']}@{e['version']}: offline and not in the cache ({target})")
    url = str(e.get("url", ""))
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkstemp(dir=target.parent, prefix=".part-")[1])
    try:
        if _https(url):
            if offline:
                raise StudySourceError(f"{e['id']}@{e['version']}: offline, and the bundle is at {url}")
            with _open(record_url(e, host)) as r, open(tmp, "wb") as out:
                shutil.copyfileobj(r, out, 1 << 20)
        elif local_index:                       # a local index (tests, a mirror) may name a local bundle
            src = Path(urllib.parse.urlsplit(url).path if url.startswith("file:") else url)
            src = src if src.is_absolute() else (index_dir or Path.cwd()) / src
            shutil.copyfile(src, tmp)
        else:
            raise StudySourceError(f"{e['id']}@{e['version']}: the index names {url!r}; a published index names https")
        sha, md5 = _hashes(tmp)
        if sha != e["sha256"] or ("md5" in e and md5 != e["md5"]):
            raise StudySourceError(f"{e['id']}@{e['version']}: the downloaded bundle has sha256 {sha}, md5 {md5}; the "
                                   f"index says {e['sha256']}, {e.get('md5')} ({e.get('doi')}); nothing kept")
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    return target


def unpack(bundle: Path, dest: Path, sid: str) -> Path:
    """The bundle's study folder, unpacked into dest/<id>/. Any entry outside <id>/, an absolute path, `..` or a link
    is refused before anything is written."""
    with zipfile.ZipFile(bundle) as z:
        infos = z.infolist()
        for i in infos:
            name, kind = i.filename, (i.external_attr >> 16) & 0o170000
            parts = name.split("/")
            if name.startswith("/") or "\\" in name or ".." in parts or parts[0] != sid or len(parts) < 2 \
                    or kind == 0o120000 or i.is_dir():
                raise StudySourceError(f"{bundle.name}: entry {name!r} is not a file of the study folder {sid}/")
        folder = dest / sid
        if folder.exists():
            shutil.rmtree(folder)
        for i in infos:
            out = dest / i.filename
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, open(out, "wb") as fh:
                shutil.copyfileobj(src, fh)
    return folder


def record(folder: Path) -> dict:
    """The study's study.toml."""
    p = folder / "study.toml"
    if not p.is_file():
        raise StudySourceError(f"{folder}: no study.toml: not a phoskintime-studies bundle")
    return tomllib.loads(p.read_text(encoding="utf-8"))


def _clean(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    return f"{v:g}" if isinstance(v, float) else str(v)


def _times(table: pd.DataFrame) -> list[str]:
    out = []
    for c in table.columns:
        try:
            float(str(c)); out.append(c)
        except ValueError:
            pass
    return out


def ids_of(sheets: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(ids_input.csv, ids.csv) of the workbook's own ids: a phospho row's ptm_id, a protein or mRNA row's accession."""
    seen: dict[tuple, tuple[str, str, str]] = {}
    for layer in ("phospho", "protein", "mrna"):
        if layer not in sheets:
            continue
        for r in sheets[layer].to_dict("records"):
            key = tuple(_clean(r.get(c)) for c in F.ENTITY)
            if layer == "phospho":
                pid = _clean(r.get("ptm_id"))
                got = (pid, "ok", "ptm_id of the bundle's data.xlsx") if pid else \
                    ("", "unknown", "no ptm_id in the bundle's data.xlsx")
            else:
                acc = _clean(r.get("protein"))
                got = (acc, "ok", "accession of the bundle's data.xlsx") if acc else ("", "unknown", "no accession")
            if key in seen and seen[key][0] != got[0]:
                raise StudySourceError(f"{layer}: entity {key} has two ids in the bundle's data.xlsx: {seen[key][0]}, {got[0]}")
            seen.setdefault(key, got)
    keys = sorted(seen)
    ids_input = pd.DataFrame(keys, columns=F.ENTITY)
    ids = pd.DataFrame([{"input_row": i, "id": seen[k][0], "status": seen[k][1], "reason": seen[k][2]}
                        for i, k in enumerate(keys)])
    return ids_input, ids


def _phoskintime_agrees(folder: Path, sheets: dict) -> None:
    """The rows phoskintime would give to ptmweave map (those without ptm_id) are the protein and mRNA rows and the
    phospho rows the kit found without one: else the kit and phoskintime read the workbook differently."""
    from .pkt import study
    theirs = sorted({tuple(map(str, e)) for e in study().folder.entities(folder)})
    mine = set()
    for layer in ("phospho", "protein", "mrna"):
        for r in sheets.get(layer, pd.DataFrame()).to_dict("records"):
            if layer != "phospho" or not _clean(r.get("ptm_id")):
                mine.add(tuple(_clean(r.get(c)) for c in F.ENTITY))
    if theirs != sorted(mine):
        extra, missing = sorted(set(theirs) - mine), sorted(mine - set(theirs))
        raise StudySourceError(f"{folder.name}: phoskintime and the kit read the workbook's entities differently "
                               f"({len(extra)} only phoskintime's, {len(missing)} only the kit's, e.g. "
                               f"{(extra or missing)[0]}); refusing the fetch")


def _units(meta: pd.DataFrame, sheets: dict) -> tuple[str, dict]:
    rows = {r["sheet"]: r for r in meta.to_dict("records")}
    used = [s for s in ("phospho", "protein", "mrna") if s in sheets]
    units = {rows[s]["time_unit"] for s in used if s in rows}
    if len(units) != 1:
        raise StudySourceError(f"the meta sheet gives the time units {sorted(units)}: one unit for every sheet is needed")
    return units.pop(), {s: rows[s]["value_type"] for s in used if s in rows}


def observations(sheets: dict, ids_input: pd.DataFrame, ids: pd.DataFrame) -> pd.DataFrame:
    """The phospho sheet as a long table (layer, ptm_id, status, condition, replicate, time, value), as the bundle gives
    the values; blank cells are no observation."""
    if "phospho" not in sheets:
        return pd.DataFrame(columns=["layer", "ptm_id", "status", "condition", "replicate", "time", "value"])
    table = F.attach_ids(sheets["phospho"], ids_input, ids)
    keep = [c for c in ("ptm_id", "status", "condition", "replicate") if c in table.columns]
    long = table.melt(id_vars=keep, value_vars=_times(table), var_name="time", value_name="value").dropna(subset=["value"])
    for c in ("condition", "replicate"):
        long[c] = long[c].astype(str) if c in long else ""
    long["time"] = long.time.astype(float)
    return long.assign(layer="phospho")


def to_fetched(spec: str, out, *, index: str | None = None, offline: bool = False) -> Path:
    """Fetch id@version and write the fetched folder; returns its data_ref.json."""
    sid, ver = parse(spec)
    idx, src, local = load_index(index, offline=offline)
    e = resolve(idx, spec)
    bundle = download(e, idx, local_index=local, index_dir=Path(src).parent if local else None, offline=offline)
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    folder = unpack(bundle, out / STUDY_DIR, sid)
    rec = record(folder)
    if (rec.get("format"), rec.get("id"), rec.get("version")) != (BUNDLE_FORMAT, sid, ver):
        raise StudySourceError(f"{bundle.name}: study.toml says {rec.get('format')!r} {rec.get('id')}@{rec.get('version')}, "
                               f"the index {BUNDLE_FORMAT!r} {spec}")
    if not (folder / "data.xlsx").is_file():
        raise StudySourceError(f"{spec}: the bundle has no data.xlsx")
    sheets = F.read_sheets(folder / "data.xlsx")
    if "meta" not in sheets:
        raise StudySourceError(f"{spec}: data.xlsx has no meta sheet (time unit and value type per sheet)")
    unit, value_types = _units(sheets["meta"], sheets)
    ids_input, ids = ids_of(sheets)
    _phoskintime_agrees(folder, sheets)
    shutil.copyfile(folder / "data.xlsx", out / "data.xlsx")             # as published: nothing converted
    ids_input.to_csv(out / F.ID_FILES[0], index=False)
    ids.to_csv(out / F.ID_FILES[1], index=False)
    obs = observations(sheets, ids_input, ids)
    F.long_table(obs).to_csv(out / "long.csv", index=False)
    if any("sd" in sheets[s].columns for s in ("phospho", "protein", "mrna") if s in sheets):
        rows = [r.assign(sheet=s)[[c for c in (*F.ENTITY, "ptm_id", "condition", "replicate", "sd", "sheet") if c in r.assign(sheet=s)]]
                for s in ("phospho", "protein", "mrna") if s in sheets and "sd" in sheets[s].columns for r in [sheets[s]]]
        pd.concat(rows, ignore_index=True).to_csv(out / "errors.csv", index=False)
    ok = obs[obs.status == "ok"]
    net = folder / "network" / "manifest.json"
    data_ref = {
        "source": SOURCE, "via": "index", "emulated": False,
        "data_origin": f"phoskintime-studies {spec} (doi {e.get('doi')}), curated from the paper's files in its FILES.tsv",
        "id": sid, "version": ver, "study": spec, "author_year": sid,
        "doi": e.get("doi"), "concept_doi": e.get("concept_doi"), "record": e.get("record"), "file": e["file"],
        "bundle_sha256": e["sha256"], "bundle_md5": e.get("md5"), "bundle_format": BUNDLE_FORMAT,
        "index_url": src if not local else f"local file {Path(src).name}", "index_host": idx["source"]["host"],
        "index_community": (idx.get("source") or {}).get("community"), "index_generated": idx.get("generated"),
        "local_index": local, "published": e.get("published"), "stage": rec.get("stage"),
        "paper_doi": (rec.get("paper") or {}).get("doi"), "paper_licence": (rec.get("paper") or {}).get("licence"),
        "bundle_licence": (rec.get("bundle") or {}).get("licence") or e.get("licence"),
        "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "study_time_unit": unit, "time_unit": unit,
        "value_type": next(iter(set(value_types.values()))) if len(set(value_types.values())) == 1 else value_types,
        "value_types": value_types,
        "layers": {s: int(ids_of({s: sheets[s]})[1].query("status == 'ok'").id.nunique()) for s in ("phospho", "protein", "mrna") if s in sheets},
        "n_sites": int(ok.ptm_id.nunique()), "times": sorted(float(t) for t in ok.time.unique()),
        "conditions": sorted(c for c in ok.condition.unique() if c) if "condition" in sheets.get("phospho", {}) else [],
        "replicates": sorted(r for r in ok.replicate.unique() if r) if "replicate" in sheets.get("phospho", {}) else [],
        "n_unmapped_records": int((ids.status != "ok").sum()),
        "unmapped_by_status": {k: int(v) for k, v in ids[ids.status != "ok"].status.value_counts().sort_index().items()},
        "deviations": rec.get("deviations", []), "tools": rec.get("tools", {}),
        "network_sha256": sha256_file(net) if net.is_file() else None,
        "study_folder": f"{STUDY_DIR}/{sid}",
    }
    (out / "data_ref.json").write_text(json.dumps(data_ref, indent=2, default=str) + "\n")
    return out / "data_ref.json"


def data_changes(data_ref: dict) -> str:
    """The card's and DATA_LICENSE.md's statement of what was done to the values, for a study version."""
    return (f"Values as phoskintime-studies {data_ref.get('study')} publishes them (value type per sheet: "
            f"{data_ref.get('value_types')}; time unit {data_ref.get('study_time_unit')}); what the curation derived "
            "is listed in the bundle's study.toml [[derived]], and every source row it left out in left_out.csv. "
            "The kit changed no value; the conversion phoskintime makes for the fit is recorded in the run's bundle.")


def is_study_source(data_ref: dict) -> bool:
    return data_ref.get("source") == SOURCE


def study_folder(fetched) -> Path:
    """The unpacked bundle of a fetched folder."""
    ref = json.loads((Path(fetched) / "data_ref.json").read_text())
    folder = Path(fetched) / ref["study_folder"]
    if not (folder / "study.toml").is_file():
        raise StudySourceError(f"{fetched}: the unpacked study bundle {ref['study_folder']} is missing (fetch again)")
    return folder


def licence_draft(folder: Path, data_ref: dict) -> str:
    """licences/<id>.toml drafted from the bundle's study.toml and network manifest. `numeric_values_ok` and
    `redistribute_data` are left out: they are the owner's decision, and until they are set nothing is published."""
    rec = record(folder)
    paper, bundle = rec.get("paper") or {}, rec.get("bundle") or {}
    stated = str(paper.get("licence", "not stated"))
    lic = LICENCE_IDS.get(stated, "unknown" if stated.lower() in ("", "not stated") else stated.replace(" ", "-"))
    man = {}
    if (folder / "network" / "manifest.json").is_file():
        man = (json.loads((folder / "network" / "manifest.json").read_text()).get("licences") or {})
    citation = paper.get("citation", rec["id"])
    attribution = (f"Data from {citation}, doi:{paper.get('doi', '?')} ({stated}), as curated in phoskintime-studies "
                   f"{data_ref['study']} (doi:{data_ref.get('doi')}).")
    lines = [
        f"# Licence record of {rec['id']}, DRAFTED by pkt-models fetch --study {data_ref['study']} from the bundle's",
        "# study.toml and network/manifest.json. Not legal advice. The owner reads the licence, then sets the two keys",
        "# below (numeric_values_ok, redistribute_data). Until both are set the record does not load and nothing of",
        "# this study is published.",
        "#",
        "# numeric_values_ok = false      # the owner's decision",
        "# redistribute_data = false      # the owner's decision; true only for an open licence (docs/LICENSING.md)",
        f"doi = {json.dumps(str(paper.get('doi', '')))}",
        f"license = {json.dumps(lic)}",
        f"license_as_stated = {json.dumps(stated)}",
        f"license_source = {json.dumps(str(paper.get('licence_source', '')))}",
        f"supplement_licence = {json.dumps(str(paper.get('supplement_licence', 'not stated')))}",
        f"bundle_licence = {json.dumps(str(bundle.get('licence', '')))}",
        f"study_version = {json.dumps(data_ref['study'])}",
        f"study_doi = {json.dumps(str(data_ref.get('doi') or ''))}",
        f"attribution = {json.dumps(attribution)}",
        f"network_licences = {json.dumps(list(man.get('licences', [])))}",
        f"network_non_commercial = {json.dumps(bool(man.get('non_commercial')))}",
        f"network_no_redistribution = {json.dumps(bool(man.get('no_redistribution')))}",
        "# accepts_non_commercial_network = false   # the owner's decision, needed for a public run on such a network",
    ]
    return "\n".join(lines) + "\n"
