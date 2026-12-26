"""Reproduce a model record, and watch records drift as the tools move on (docs/decisions.md, Phase 4).

    pkt-models reproduce <DOI | run id> --simulate            # fresh venv from the record's uv.lock, simulate, compare
    pkt-models reproduce <DOI | run id> --simulate --fresh-cache   # ... and an empty uv cache (everything downloaded)
    pkt-models reproduce <DOI | run id> --refit               # fetch the study, build it again, print the fit commands
    pkt-models reproduce <DOI | run id> --compare BUNDLE      # a refit's bundle against the record
    pkt-models drift                                          # every published record: pinned tools against the latest

`--simulate` runs the record's own simulate.py, which calls phoskintime's integration (api.simulate); nothing here
integrates or fits. A record that reproduces has not been validated by it. `--refit` never fits: the owner runs the fit.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from . import build as B
from . import release as REL
from . import studies as SS
from . import zenodo as Z
from .util import ROOT

PYPI = "https://pypi.org/pypi/{name}/json"
SIM_TIMEOUT = 1800


class ReproduceError(RuntimeError):
    pass


# ---- the record -----------------------------------------------------------------------------------------------------
def locate(ref: str, *, root=ROOT, work=None, opener=None) -> tuple[Path, dict]:
    """The record folder of a DOI (downloaded, checked on its own) or of a run id (the local record, or one made now
    from the registry). Returns (folder, what was located)."""
    root = Path(root)
    work = Path(work or root / "work" / "reproduce")
    hit = Z.parse_doi(ref)
    if hit:
        zip_path, facts = Z.download_record(ref, opener=opener)
        where = work / f"{facts['host']}-{facts['record_id']}"
        if where.exists():
            shutil.rmtree(where)
        folder = Z.unpack_record(zip_path, where)
        errs = REL.verify_record(folder, root, registry=False)
        if errs:
            raise ReproduceError(f"{ref}: the downloaded record does not check: " + "; ".join(errs[:5]))
        return folder, {"kind": "doi", **facts}
    folder = root / "work" / "records" / ref
    if not (folder / "MODEL.toml").is_file():
        folder = Path(tempfile.mkdtemp(prefix=f"record-{ref}-", dir=_mk(work))) / ref
        REL.release_model(ref, folder, root=root)
    errs = REL.verify_record(folder, root)
    if errs:
        raise ReproduceError(f"{folder}: not the registered run's record: " + "; ".join(errs[:5]))
    return folder, {"kind": "run id", "run_id": ref, "folder": str(folder)}


def _mk(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---- environments ---------------------------------------------------------------------------------------------------
def _uv(args: list[str], *, env=None, cwd=None, timeout=SIM_TIMEOUT) -> subprocess.CompletedProcess:
    uv = shutil.which("uv")
    if not uv:
        raise ReproduceError("uv is not on PATH: it makes the record's environment from its uv.lock (https://docs.astral.sh/uv/)")
    return subprocess.run([uv, *args], env=env, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def locked_environment(folder: Path, venv: Path, *, offline=False, cache=None) -> Path:
    """A new venv with exactly the record's uv.lock (`uv sync --locked`); returns its python."""
    if venv.exists():
        shutil.rmtree(venv)
    env = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(venv)}
    env.pop("VIRTUAL_ENV", None)
    if cache:
        env["UV_CACHE_DIR"] = str(cache)
    r = _uv(["sync", "--locked", "--project", str(folder), "--python", "3.14", *(["--offline"] if offline else [])], env=env)
    if r.returncode:
        raise ReproduceError(f"uv sync --locked of the record failed: {r.stderr.strip()[-800:]}")
    return venv / "bin" / "python"


def latest_environment(venv: Path, packages=("phoskintime",), *, cache=None) -> Path:
    """A new venv with the latest release of each package and of everything it needs (for drift)."""
    if venv.exists():
        shutil.rmtree(venv)
    env = {**os.environ}
    env.pop("VIRTUAL_ENV", None)
    if cache:
        env["UV_CACHE_DIR"] = str(cache)
    for args in (["venv", "--python", "3.14", str(venv)], ["pip", "install", "--python", str(venv / "bin" / "python"), *packages]):
        r = _uv(args, env=env)
        if r.returncode:
            raise ReproduceError(f"uv {' '.join(args[:2])} failed: {r.stderr.strip()[-800:]}")
    return venv / "bin" / "python"


def run_simulate(folder: Path, python) -> dict:
    """The record's `simulate.py --check`, with the given interpreter: its JSON report (its last line)."""
    r = subprocess.run([str(python), "simulate.py", "--check"], cwd=folder, capture_output=True, text=True,
                       timeout=SIM_TIMEOUT, env={**os.environ, "MPLBACKEND": "Agg"})
    lines = [x for x in r.stdout.strip().splitlines() if x.startswith("{")]
    if not lines:
        return {"ok": False, "error": f"simulate.py exited {r.returncode} without a report: {r.stderr.strip()[-800:]}"}
    report = json.loads(lines[-1])
    report["exit_code"] = r.returncode
    return report


def reproduce(ref: str, *, here=False, offline=False, fresh_cache=False, out=None, root=ROOT, opener=None) -> dict:
    """Simulate a record again and compare it with its expected curves; the report is also written to
    `reproduce-<run id>.json` in the work folder. here: with this interpreter (the kit's own environment) instead of a
    fresh venv from the record's uv.lock."""
    t0 = time.perf_counter()
    root = Path(root)
    work = _mk(Path(out) if out else root / "work" / "reproduce")
    folder, located = locate(ref, root=root, work=work, opener=opener)
    model = tomllib.loads((folder / "MODEL.toml").read_text())
    times = {"locate_s": round(time.perf_counter() - t0, 2)}
    t1 = time.perf_counter()
    if here:
        python, how = Path(sys.executable), "this interpreter (--here), not the record's uv.lock"
    else:
        cache = Path(tempfile.mkdtemp(prefix="uv-cache-", dir=work)) if fresh_cache else None
        python = locked_environment(folder, work / f"venv-{model['id']}", offline=offline, cache=cache)
        how = "a new venv from the record's uv.lock" + (" and an empty uv cache" if fresh_cache else "")
    times["environment_s"] = round(time.perf_counter() - t1, 2)
    t2 = time.perf_counter()
    sim = run_simulate(folder, python)
    times["simulate_s"] = round(time.perf_counter() - t2, 2)
    after = REL.verify_record(folder, root, registry=located["kind"] == "run id")
    report = {"ref": ref, "run_id": model["id"], "located": located, "environment": how, "python": str(python),
              "pinned": {"phoskintime": model["tools"]["phoskintime"]}, "simulate": sim, "record_unchanged": not after,
              "ok": bool(sim.get("ok")) and sim.get("exit_code", 1) == 0 and not after, "times": times,
              "note": "a record that reproduces is not thereby validated"}
    times["total_s"] = round(time.perf_counter() - t0, 2)
    (work / f"reproduce-{model['id']}.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


# ---- refit and compare ----------------------------------------------------------------------------------------------
def refit(ref: str, *, root=ROOT, out=None, index=None, offline=False, opener=None) -> dict:
    """Fetch the record's study and build its run spec again (`study check` included); the fit itself is printed, not
    run. A ChronosPTM study is fetched by the owner (its pack and API are theirs), so only the commands are given."""
    root = Path(root)
    folder, _ = locate(ref, root=root, opener=opener)
    model = tomllib.loads((folder / "MODEL.toml").read_text())
    run_id, st = model["id"], model["study"]
    base = _mk(Path(out) if out else root / "work" / "refit" / run_id)
    spec_path = base / "run_spec.toml"
    shutil.copyfile(folder / "run_spec.toml", spec_path)
    mech = folder / model["run"]["mechanism_file"]
    if mech.is_file() and not (base / mech.name).exists():
        shutil.copyfile(mech, base / mech.name)
    fetched, study = base / "fetched", base / "study"
    steps = {"fetch": None, "build": None}
    if st["source"] == SS.SOURCE:
        spec = tomllib.loads(spec_path.read_text())
        if not fetched.exists():
            SS.to_fetched(st["study"], fetched, index=index, offline=offline)
        steps["fetch"] = f"pkt-models fetch --study {st['study']} --out {fetched}"
        if study.exists():
            raise FileExistsError(f"{study} exists: give another --out")
        B.build_study(spec, fetched, study, spec_path=spec_path, root=root)
        steps["build"] = f"pkt-models build {spec_path} {fetched} --out {study}"
        done = True
    else:
        steps["fetch"] = (f"pkt-models fetch --pack PACK --api API_URL --out private/fetched/{st['study_key']}  "
                          "# the ChronosPTM pack and API the owner used")
        steps["build"] = f"pkt-models build {spec_path} private/fetched/{st['study_key']} --out {study}"
        done = False
    fit = B.run_command(study, run_id + "-refit")
    bundle = base / "runs" / f"{run_id}-refit" / "<the run's .pkt.zip>"
    return {"run_id": run_id, "fetched_and_built": done, "folder": str(base), "steps": steps,
            "fit (the owner runs it; not run here)": fit,
            "then": f"pkt-models reproduce {ref} --compare {bundle}",
            "note": "a refit is a new run: register it under a new run id if it is kept"}


def _sbml_parameters(sbml: str) -> dict[str, float]:
    out = {}
    for el in ET.fromstring(sbml.encode()).iter():
        if el.tag.rsplit("}", 1)[-1] == "parameter" and el.get("id") and el.get("value") is not None:
            out[el.get("id")] = float(el.get("value"))
    return out


def compare(ref: str, bundle, *, root=ROOT, opener=None) -> dict:
    """A refit's bundle against the record: the fitted parameters (from both SBMLs) and the timecourse at the record's
    times. A refit differs by the optimiser's noise; the report gives the size, not a verdict on the model."""
    import numpy as np
    import pandas as pd
    from .pkt import bundle_sbml, timecourse
    folder, _ = locate(ref, root=root, opener=opener)
    old = _sbml_parameters((folder / "model" / "model.xml").read_text())
    new_sbml = bundle_sbml(Path(bundle))
    new = _sbml_parameters(new_sbml)
    shared = sorted(set(old) & set(new))
    rel = {k: abs(new[k] - old[k]) / max(abs(old[k]), 1e-12) for k in shared}
    tol = json.loads((folder / "expected" / "tolerances.json").read_text())
    expected = pd.read_csv(folder / "expected" / "timecourse.csv")
    with tempfile.TemporaryDirectory() as d:
        xml = Path(d) / "model.xml"
        xml.write_text(new_sbml, encoding="utf-8")
        now = timecourse(xml, sorted(expected["time"].unique()))[["scenario", "time", "variable", "value"]]
    both = expected.merge(now, on=["scenario", "time", "variable"], how="outer", suffixes=("_record", "_refit"),
                          indicator=True)
    paired = both[both["_merge"] == "both"]
    close = np.isclose(paired["value_refit"], paired["value_record"], rtol=tol["rtol"], atol=tol["atol"])
    diff = (paired["value_refit"] - paired["value_record"]).abs()
    return {
        "ref": ref, "bundle": str(bundle),
        "parameters": {"in_both": len(shared), "only_in_record": sorted(set(old) - set(new)),
                       "only_in_refit": sorted(set(new) - set(old)),
                       "max_relative_change": max(rel.values(), default=0.0),
                       "largest": sorted(rel.items(), key=lambda kv: -kv[1])[:10]},
        "timecourse": {"rows": int(len(paired)), "rows_only_in_one": int((both["_merge"] != "both").sum()),
                       "rows_beyond_record_tolerance": int((~close).sum()), "max_abs_difference": float(diff.max() if len(diff) else 0.0)},
        "same_structure": not (set(old) ^ set(new)) and bool((both["_merge"] == "both").all()),
        "within_record_tolerance": bool(close.all()) and bool((both["_merge"] == "both").all()),
        "note": "a refit differs from the record by the optimiser's noise; this is the size of the difference, not a validation",
    }


# ---- drift ----------------------------------------------------------------------------------------------------------
def latest_version(name: str, opener=None) -> str:
    with Z._send(opener or urllib.request.build_opener(Z.HttpsRedirectOnly), PYPI.format(name=name)) as r:
        return json.loads(r.read())["info"]["version"]


def published(root=ROOT, *, sandbox=False) -> list[dict]:
    """The published records in the registers: zenodo.org, or the sandbox's test records."""
    host = Z.HOSTS[sandbox]
    out = []
    for place in REL.R.PLACES:
        for e in REL.load_releases(place, root, host)["releases"]:
            if e["record"].get("state") == "published" and e["record"].get("doi"):
                out.append({"run_id": e["run_id"], "doi": e["record"]["doi"], "host": host})
    return out


def drift(*, records=(), sandbox=False, root=ROOT, out=None, here=False, opener=None) -> list[dict]:
    """Every published record (and every --record folder) simulated with the latest phoskintime and everything it
    needs, against the curves recorded with the pinned versions. here: this interpreter, for tests."""
    root = Path(root)
    work = _mk(Path(out) if out else root / "work" / "drift")
    targets = [{"ref": r["doi"], "run_id": r["run_id"]} for r in published(root, sandbox=sandbox)]
    targets += [{"ref": str(Path(f).resolve()), "folder": Path(f)} for f in records]
    if not targets:
        return []
    t0 = time.perf_counter()
    if here:
        python = Path(sys.executable)
        latest = {"phoskintime": REL._version("phoskintime"), "how": "this interpreter (--here)"}
    else:
        python = latest_environment(work / "venv-latest")
        r = subprocess.run([str(python), "-c", "from importlib.metadata import version; print(version('phoskintime'))"],
                           capture_output=True, text=True)
        latest = {"phoskintime": r.stdout.strip(), "how": "a new venv with the latest releases"}
    env_s = round(time.perf_counter() - t0, 2)
    rows = []
    for t in targets:
        t1 = time.perf_counter()
        try:
            folder = t["folder"] if "folder" in t else locate(t["ref"], root=root, work=work, opener=opener)[0]
            model = tomllib.loads((Path(folder) / "MODEL.toml").read_text())
            sim = run_simulate(Path(folder), python)
            rows.append({"ref": t["ref"], "run_id": model["id"], "pinned": model["tools"]["phoskintime"],
                         "latest": latest["phoskintime"], "moved": not (sim.get("ok") and sim.get("exit_code") == 0),
                         "simulate": sim, "seconds": round(time.perf_counter() - t1, 2), "environment_s": env_s})
        except Exception as e:                       # one record that cannot be checked is a finding, not a crash
            rows.append({"ref": t["ref"], "run_id": t.get("run_id", "?"), "moved": True, "error": f"{type(e).__name__}: {e}",
                         "latest": latest["phoskintime"], "seconds": round(time.perf_counter() - t1, 2)})
    (work / "drift.json").write_text(json.dumps(rows, indent=1) + "\n")
    return rows


def issue_text(row: dict) -> tuple[str, str]:
    """(title, body) of the drift issue of one record that moved (the drift workflow opens it, once)."""
    title = f"drift: {row['run_id']} ({row['ref']}) with phoskintime {row.get('latest', '?')}"
    sim = row.get("simulate") or {}
    lines = [f"`pkt-models drift` found that the record **{row['run_id']}** no longer reproduces its expected curves "
             "with the latest tools.", "",
             f"- record: {row['ref']}", f"- pinned phoskintime: {row.get('pinned', '?')}",
             f"- latest phoskintime: {row.get('latest', '?')}"]
    if "error" in row:
        lines.append(f"- error: `{row['error']}`")
    else:
        lines += [f"- rows differing: {sim.get('rows_differing')} of {sim.get('rows')} "
                  f"(rtol {sim.get('rtol')}, atol {sim.get('atol')})",
                  f"- rows only in one table: {sim.get('rows_only_in_one')}",
                  f"- largest absolute difference: {sim.get('max_abs_difference')}"]
    lines += ["", "The record itself does not change. Next: run "
              f"`pkt-models reproduce {row['ref']} --simulate` (pinned tools) to confirm the record still reproduces, "
              "then decide whether the change in the tools is a fix or a regression.",
              "", "Drift says the tools changed what the model computes; it does not say which result is right."]
    return title, "\n".join(lines)
