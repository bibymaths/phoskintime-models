"""An invented phoskintime-studies version for the tests: a study folder, its bundle and an index, made the way
phoskintime-studies makes them (tools/bundle.py `write_zip`: entries `<id>/<path>` sorted, timestamps 1980-01-01,
unix mode 0644, deflate level 9; the index `phoskintime-study-index/1`). Nothing here is real: not the proteins, the
values, the paper, the DOI or the record. No network is needed."""
import hashlib, json, zipfile
from pathlib import Path
import pandas as pd
import tomlkit
from pktmodels import pkt
from tests.studykit import example

SID, VER = "Synthetic2026", "v1"
SPEC_ID = f"{SID}@{VER}"
ACC, GENE = "P00001", "GENEA"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
TIMES = [0, 15, 60, 180]                          # minutes
PHOSPHO = [0.0, 1.2, 0.8, 0.3]                    # log2 fold changes, invented
PROTEIN = [0.0, 0.1, 0.05, -0.1]
MRNA = [0.0, 0.2, 0.4, 0.1]


def write_study(folder: Path, sid=SID, ver=VER, *, rows=None, units=("min", "min", "min"), licence="CC BY 4.0",
                network_terms=None, deviations=()) -> Path:
    """A study folder as phoskintime-studies publishes one: phoskintime's study folder (`study init`) with the data,
    the record (study.toml) and the curation files."""
    pkt.study().init(folder, name=sid)
    phospho = pd.DataFrame([{"protein": ACC, "gene": GENE, "residue": "Y", "position": 10, "ptm": "phospho",
                             "ptm_id": f"{ACC}-Y-10-phospho", **dict(zip(TIMES, PHOSPHO))}] + list(rows or []))
    protein = pd.DataFrame([{"protein": ACC, "gene": GENE, **dict(zip(TIMES, PROTEIN))}])
    mrna = pd.DataFrame([{"protein": ACC, "gene": GENE, **dict(zip(TIMES, MRNA))}])
    meta = pd.DataFrame([{"sheet": s, "time_unit": u, "value_type": "log2_fc", "baseline": None}
                         for s, u in zip(("phospho", "protein", "mrna"), units)])
    with pd.ExcelWriter(folder / "data.xlsx") as xw:
        for name, table in (("phospho", phospho), ("protein", protein), ("mrna", mrna), ("meta", meta)):
            table.to_excel(xw, sheet_name=name, index=False)
    example.write_network(folder / "network", acc=ACC)
    if network_terms is not None:
        m = json.loads((folder / "network" / "manifest.json").read_text()); m["licences"] = network_terms
        (folder / "network" / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
    if deviations:                                    # as the studies' curate.py does: config.toml and study.toml agree
        config = tomlkit.parse((folder / "config.toml").read_text())
        for d in deviations:
            table, _, key = d["key"].rpartition(".")
            config[table][key] = d["value"]
        (folder / "config.toml").write_text(tomlkit.dumps(config))
    record = {"format": "phoskintime-study/1", "id": sid, "version": ver, "title": "an invented study", "stage": "study check",
              "organism": "none", "paper": {"doi": "10.0000/invented.paper", "citation": "Nobody N, et al. Invented 2026",
                                            "licence": licence, "licence_source": "invented for the tests",
                                            "supplement_licence": "not stated"},
              "bundle": {"licence": licence}, "deviations": list(deviations), "tools": {"phoskintime": "0.8.0"}}
    (folder / "study.toml").write_text(tomlkit.dumps(record))
    (folder / "rows_provenance.csv").write_text("id,mapped_by,src,sheet,n_peptides\n")
    (folder / "left_out.csv").write_text("sheet,row,reason\n")
    (folder / "FILES.tsv").write_text("file\tsha256\n")
    return folder


def write_zip(folder: Path, target: Path, name: str, *, extra: dict | None = None) -> Path:
    """The bundle: every file of the folder as `<name>/<path>`, as tools.bundle.write_zip writes it. extra: more
    entries {arcname: (bytes, unix mode)}, written as they are (for the refusals)."""
    entries = sorted((p.relative_to(folder).as_posix(), p) for p in folder.rglob("*") if p.is_file())
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w") as z:
        for rel, p in entries:
            info = zipfile.ZipInfo(f"{name}/{rel}", date_time=FIXED_TIME)
            info.compress_type, info.create_system, info.external_attr = zipfile.ZIP_DEFLATED, 3, 0o100644 << 16
            z.writestr(info, p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        for arcname, (data, mode) in (extra or {}).items():
            info = zipfile.ZipInfo(arcname, date_time=FIXED_TIME)
            info.create_system, info.external_attr = 3, mode << 16
            z.writestr(info, data)
    return target


def entry(bundle: Path, sid=SID, ver=VER, *, url=None, **changes) -> dict:
    raw = bundle.read_bytes()
    return {"id": sid, "version": ver, "doi": "10.5072/zenodo.100001", "concept_doi": "10.5072/zenodo.100000",
            "record": 100001, "file": f"{sid}-{ver}.zip", "url": url or bundle.name,
            "sha256": hashlib.sha256(raw).hexdigest(), "md5": hashlib.md5(raw).hexdigest(), "size": len(raw),
            "bundle_format": "phoskintime-study/1", "stage": "study check", "organism": "none",
            "layers": {"mrna": "complete", "protein": "complete", "phospho": "complete"}, "licence": "CC BY 4.0",
            "published": "2026-12-26", **changes}


def write_index(path: Path, entries: list[dict], host="sandbox.zenodo.org") -> Path:
    path.write_text(json.dumps({"format": "phoskintime-study-index/1", "generated": "2026-12-26T00:00:00+00:00",
                                "source": {"host": host, "community": "invented"}, "studies": entries}, indent=1))
    return path


def published(tmp_path: Path, sid=SID, ver=VER, *, host="sandbox.zenodo.org", entry_changes=None, extra=None,
              **study) -> tuple[Path, Path]:
    """(index file, bundle) of one invented published version, next to each other under tmp_path/published."""
    pub = tmp_path / "published"
    folder = write_study(tmp_path / "curated" / sid, sid, ver, **study)
    bundle = write_zip(folder, pub / f"{sid}-{ver}.zip", sid, extra=extra)
    index = write_index(pub / "index.json", [entry(bundle, sid, ver, **(entry_changes or {}))], host)
    return index, bundle


def run_spec(**run) -> dict:
    return {"run": {"id": "synthetic_v1", "study": SPEC_ID, **run}, "fit": {"seed": 42, "n_starts": 2}}


def copy_registry(tmp_path: Path) -> Path:
    root = tmp_path / "registry"
    for sub in ("licences", "runs"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root

