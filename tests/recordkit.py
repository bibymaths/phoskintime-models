"""What the record tests share: a registry of the test kit's invented runs (tests/studykit.py: stub bundles, the
library's bundle check replaced) whose bundles carry a real SBML, the one phoskintime builds for an invented model
without data (the `invented_sbml` fixture in conftest.py), and a trajectories table at invented times. Nothing here is
a fit of any data."""
import io
from pathlib import Path
import pandas as pd
import pytest
from pktmodels import release as REL
from tests import studykit as S

TIMES = [0.0, 15.0, 60.0, 180.0]
RECORD = 'doi = "10.0000/{n}"\nlicense = "{lic}"\nredistribute_data = {ok}\nnumeric_values_ok = {ok}\nattribution = "{att}"\n{more}'


def members(sbml: str, petab=False, edges=False) -> dict:
    buf = io.BytesIO()
    pd.DataFrame({"time": TIMES, "state": "x", "value_pred": [1.0, 1.1, 1.2, 1.3]}).to_parquet(buf)
    out = {"provenance/model/model.xml": sbml, "tables/trajectories.parquet": buf.getvalue()}
    if petab:
        out["petab/v1/measurements.tsv"] = "observableId\ttime\tmeasurement\nobs_x\t15\t1.2\n"   # invented
    if edges:
        out["provenance/study/folder/network/edges.csv"] = "source_id,target_id\nK00001,P42229-Y-694-phospho\n"
    return out


@pytest.fixture
def reg(tmp_path, monkeypatch, invented_sbml):
    k = S.kit(tmp_path, monkeypatch)

    def record(key=S.KEY, lic="CC-BY-4.0", ok="true", more=""):
        (k.root / "licences" / f"{key}.toml").write_text(RECORD.format(n=key, lic=lic, ok=ok, att="Doe et al. (invented).",
                                                                       more=more))
    record()
    k.record, k.sbml = record, invented_sbml
    return k


def run(reg, run_id="r1", *, petab=False, edges=False, **kw):
    card = reg.go(S.spec(run={"id": run_id}), bundle_args={"members": members(reg.sbml, petab, edges)}, **kw)
    return card


def released(reg, tmp_path, run_id="r1", **kw) -> Path:
    run(reg, run_id, **kw)
    return REL.release_model(run_id, tmp_path / "record", root=reg.root).parent
