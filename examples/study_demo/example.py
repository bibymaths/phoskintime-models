"""INVENTED EXAMPLE, from a curated series to a privately registered run. No protein, number or edge here is real.

    python examples/study_demo/example.py                      # pack, fetch, build and check the study folder
    <the printed command>                                      # the fit: you run it
    python examples/study_demo/example.py register <bundle>    # register it privately

Needs a phoskintime with `phoskintime.study`. Everything is written under work/example/ (ignored
by git), which is its own small registry, so nothing reaches the real one. ChronosPTM is emulated offline: a real study
uses `pkt-models fetch --api`."""
import json, shutil, sys
from pathlib import Path
import pandas as pd
from pktmodels import build, chronos, fetch, pack, register, weave
from pktmodels.util import ROOT

HERE = Path(__file__).resolve().parent
KEY, ACC, GENE, KINASE = "Synthetic2026_demo", "P00001", "GENEA", "K00001"


def write_network(folder: Path, acc=ACC, kinase=KINASE) -> None:
    """A hand-written ptmweave-network/1: two invented kinase -> site edges. The second kinase has no data and no drive,
    so phoskintime leaves it out and says so. Real studies use `ptmweave build`."""
    folder.mkdir(parents=True, exist_ok=True)
    site, silent = f"{acc}-Y-10-phospho", "K00002"
    pd.DataFrame([{"id": i, "kind": k, "uniprot": u, "gene": None, "residue": r, "position": p, "ptm": m, "in_input": True}
                  for i, k, u, r, p, m in ((acc, "protein", acc, None, None, None), (kinase, "protein", kinase, None, None, None),
                                           (silent, "protein", silent, None, None, None),
                                           (site, "site", acc, "Y", 10, "phospho"))]).to_csv(folder / "nodes.csv", index=False)
    pd.DataFrame([{"source_id": k, "target_id": site, "edge_type": "enzyme->site", "sign": 1, "score": None,
                   "evidence_class": "curated", "source_db": "invented", "db_version": None, "reference": None,
                   "licence": "CC0"} for k in (kinase, silent)]).to_csv(folder / "edges.csv", index=False)
    (folder / "manifest.json").write_text(json.dumps({
        "format": "ptmweave-network/1", "ptmweave_version": "none: written by the example",
        "created": "2026-01-01T00:00:00+00:00", "input": {"file": "invented", "sha256": "0" * 64, "rows": 1}, "sources": {"invented": {
            "title": "invented", "status": "on", "version": "0", "licence": "CC0", "licence_url": "", "non_commercial": False,
            "redistribution": "yes", "files": [], "score_kind": "none", "score_range": None}},
        "filters": {}, "unmapped": [], "counts": {"nodes": 4, "edges": 2},
        "licences": {"licences": ["CC0"], "non_commercial": False, "no_redistribution": False}}, indent=2) + "\n")


def make_registry(folder: Path) -> Path:
    for sub in ("licences", "runs", "models"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "licences" / f"{KEY}.toml", folder / "licences")
    shutil.copy(HERE / "mechanism.toml", folder)
    shutil.copy(HERE / "spec.toml", folder / "runs" / "study_demo_v1.toml")
    write_network(folder / "network")
    return folder


def build_demo(work: Path) -> tuple[Path, Path]:
    """(study folder, fetched folder) under `work`."""
    root = make_registry(work / "registry")
    p = pack.pack(HERE / "series.csv", root / "private" / "packs", KEY, "Fig. 0", "A", "invented series",
                  uniprot=ACC, gene=GENE, ptm="pY10", doi="10.0000/synthetic", value_type="intensity")
    meta = json.loads((p / "metadata.json").read_text())
    mapping = pd.DataFrame({"uniprot": [ACC], "gene": [GENE]})
    obs, ref = fetch.to_study(chronos.emulate_etl(p), meta["baseline_time"], mapper=weave.mapper(mapping, offline=True),
                              time_unit=meta["time_unit"], emulated=True)
    ref.update({"doi": meta["doi"], "data_origin": meta["data_origin"], "author_year": KEY, "study_id": None,
                "study_name": None, "api_url": None, "via": "emulated ETL (offline)"})
    fetched = root / "private" / "fetched"
    fetch.write_fetched(fetched, obs, ref)
    (fetched / "data_ref.json").write_text(json.dumps(ref, indent=2) + "\n")
    spec_path = root / "runs" / "study_demo_v1.toml"
    study = build.build_study(build.load_run(spec_path), fetched, root / "work" / "study_demo_v1", spec_path=spec_path, root=root)
    return study, fetched


def register_demo(work: Path, bundle) -> Path:
    root = work / "registry"
    spec_path = root / "runs" / "study_demo_v1.toml"
    spec = build.load_run(spec_path)
    return register.register(bundle, spec, root / "private" / "fetched", root / "work" / "study_demo_v1",
                             spec_path=spec_path, mechanism_path=root / "mechanism.toml", root=root)


def main(argv) -> int:
    work = ROOT / "work" / "example"
    if argv[:1] == ["register"] and len(argv) == 2:
        print(register_demo(work, argv[1]))
        return 0
    if argv:
        print(__doc__)
        return 2
    if work.exists():
        print(f"{work} exists: delete it to start again (registered runs are immutable)")
        return 1
    study, _ = build_demo(work)
    print(f"study folder: {study}\nstudy check passed. Now run the fit yourself:\n{build.run_command(study, 'study_demo_v1')}\n"
          "then: python examples/study_demo/example.py register <the .pkt.zip of the run>")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
