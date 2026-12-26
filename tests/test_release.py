"""`pkt-models release-model` and `verify-release`: a registered run as a model record (phoskintime-model/1).

The runs are the test kit's invented ones (tests/studykit.py: stub bundles, the library's bundle check replaced). So
that the record holds a real model, each stub bundle carries an SBML that phoskintime builds for an invented model
without data (`api.build_model`, parameters drawn from the prior, seed 1) and a trajectories table at invented times.
Nothing here is a fit of any data."""
import io, json, subprocess, sys, tomllib, zipfile
from pathlib import Path
import pandas as pd
import pytest
from pktmodels import cli, release as REL
from pktmodels.pkt import api
from pktmodels.util import sha256_file
from tests import studykit as S

TIMES = [0.0, 15.0, 60.0, 180.0]
RECORD = 'doi = "10.0000/{n}"\nlicense = "{lic}"\nredistribute_data = {ok}\nnumeric_values_ok = {ok}\nattribution = "{att}"\n{more}'


@pytest.fixture(scope="session")
def sbml(tmp_path_factory) -> str:
    """The SBML of an invented model (study_demo's mechanism with an invented exponential drive, one edge)."""
    work = tmp_path_factory.mktemp("invented_model")
    mech = (S.MECH.read_text() + '\n[[inputs]]\nid = "kinase_drive"\nkind = "expr"\nvalue = "exp(-0.02 * t)"\n'
            'grid = [0, 15, 60, 180]\ndoc = "invented"\n')
    (work / "mechanism.toml").write_text(mech)
    edges = pd.DataFrame([{"protein": "P42229", "psite": "Y_694", "kinase": "K00001", "alpha": 1.0}])
    api().build_model(work / "mechanism.toml", edges, parameters={"tf_scale": 1.0}, provenance={"tf_scale": "placeholder"},
                      draw_from_prior=True, seed=1, time_points={k: TIMES for k in ("protein", "rna", "phospho")},
                      out=work / "model")
    return (work / "model" / "model.xml").read_text()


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
def reg(tmp_path, monkeypatch, sbml):
    k = S.kit(tmp_path, monkeypatch)

    def record(key=S.KEY, lic="CC-BY-4.0", ok="true", more=""):
        (k.root / "licences" / f"{key}.toml").write_text(RECORD.format(n=key, lic=lic, ok=ok, att="Doe et al. (invented).",
                                                                       more=more))
    record()
    k.record, k.sbml = record, sbml
    return k


def run(reg, run_id="r1", *, petab=False, edges=False, **kw):
    card = reg.go(S.spec(run={"id": run_id}), bundle_args={"members": members(reg.sbml, petab, edges)}, **kw)
    return card


def released(reg, tmp_path, run_id="r1", **kw) -> Path:
    run(reg, run_id, **kw)
    return REL.release_model(run_id, tmp_path / "record", root=reg.root).parent


# ---- the record -------------------------------------------------------------------------------------------------------
def test_a_record_without_data_follows_the_schema_and_lists_every_file(reg, tmp_path):
    rec = released(reg, tmp_path, petab=True)           # private: no data, even though the bundle has PEtab
    have = {p.relative_to(rec).as_posix() for p in rec.rglob("*") if p.is_file()}
    assert {"RUN_CARD.json", "run_spec.toml", "mechanism.toml", "MODEL.toml", "model/model.xml", "model/model.omex",
            "pyproject.toml", "uv.lock", "simulate.py", "expected/timecourse.csv", "expected/tolerances.json",
            "README.md", "CITATION.cff", "FILES.sha256"} <= have
    assert any(h.startswith("webapp/") and h.endswith("index.html") for h in have)
    assert not any(h.startswith("bundle/") for h in have) and "DATA_LICENSE.md" not in have
    model = tomllib.loads((rec / "MODEL.toml").read_text())
    assert model["format"] == "phoskintime-model/1" and model["level"] == "no data" and model["kind"] == "fitted"
    assert "registered private" in model["level_reason"] and model["study"]["source"] == "chronosptm"
    assert model["run"]["bundle_sha256"] == json.loads((rec / "RUN_CARD.json").read_text())["bundle"]["sha256"]
    assert REL.check_schema(rec) == [] and REL.verify_record(rec, reg.root) == []
    assert REL._omex_petab(rec) == [] and REL._webapp_has_data(rec) == []
    assert (rec / "model" / "model.xml").read_text() == reg.sbml          # the bundle's SBML, as it is


def test_with_data_the_bundle_its_licence_and_the_petab_problem_are_in_the_record(reg, tmp_path):
    rec = released(reg, tmp_path, petab=True, visibility="public")
    model = tomllib.loads((rec / "MODEL.toml").read_text())
    assert model["level"] == "data"
    bundle = rec / "bundle" / model["run"]["bundle_file"]
    assert sha256_file(bundle) == model["run"]["bundle_sha256"] and (rec / "DATA_LICENSE.md").is_file()
    with zipfile.ZipFile(rec / "model" / "model.omex") as z:
        assert "petab/measurements.tsv" in z.namelist() and "model.xml" in z.namelist()
    assert REL.verify_record(rec, reg.root) == []


def test_the_licence_record_as_it_stands_now_sets_the_level(reg, tmp_path):
    run(reg, visibility="public")
    reg.record(ok="false")                                 # the owner withdrew the data after registration
    model = tomllib.loads(REL.release_model("r1", tmp_path / "rec", root=reg.root).read_text())
    assert model["level"] == "no data" and "does not let the data be redistributed" in model["level_reason"]


def test_a_bundle_that_holds_the_edges_of_a_non_commercial_network_stays_out(reg, tmp_path):
    reg.record(more="accepts_non_commercial_network = true\n")
    nc = {"licences": ["CC BY-NC-SA 3.0"], "non_commercial": True, "no_redistribution": False}
    run(reg, visibility="public", terms=nc, edges=True)
    model = tomllib.loads(REL.release_model("r1", tmp_path / "rec", root=reg.root).read_text())
    assert model["level"] == "no data" and "network goes by reference" in model["level_reason"]
    assert model["network"]["non_commercial"] and model["network"]["licences"] == ["CC BY-NC-SA 3.0"]
    assert not (tmp_path / "rec" / "bundle").exists()


def test_unfitted_and_unconverged_runs_get_no_record(reg, tmp_path):
    reg.go(S.spec(run={"id": "u1"}), unfitted=True, bundle_args={"members": members(reg.sbml), "fitted": False})
    with pytest.raises(REL.ReleaseError, match="unfitted runs get no record"):
        REL.release_model("u1", tmp_path / "a", root=reg.root)
    reg.go(S.spec(run={"id": "x1"}), allow_unconverged=True, bundle_args={
        "members": members(reg.sbml), "starts": [{"selected_best": True, "convergence_status": "budget_exhausted"}],
        "accepted": 0, "exhausted": 1})
    with pytest.raises(REL.ReleaseError, match="budget exhausted"):
        REL.release_model("x1", tmp_path / "b", root=reg.root)
    with pytest.raises(REL.ReleaseError, match="0 registered runs"):
        REL.release_model("nope", tmp_path / "c", root=reg.root)


def test_a_bundle_without_a_model_is_refused(reg, tmp_path):
    reg.go(S.spec(run={"id": "r1"}))
    with pytest.raises(REL.ReleaseError, match="no fitted model in the bundle"):
        REL.release_model("r1", tmp_path / "rec", root=reg.root)


def test_the_environment_pins_phoskintime_as_the_kit_runs_it(reg, tmp_path):
    rec = released(reg, tmp_path)
    lock = {p["name"]: p["version"] for p in tomllib.loads((rec / "uv.lock").read_text())["package"] if "version" in p}
    kit = {p["name"]: p["version"] for p in tomllib.loads((S.ROOT / "uv.lock").read_text())["package"] if "version" in p}
    assert lock["phoskintime"] == kit["phoskintime"] and all(kit[k] == v for k, v in lock.items() if k in kit)
    assert "ptmweave" not in lock and "phoskintime-models" not in lock             # phoskintime alone
    pins = tomllib.loads((rec / "pyproject.toml").read_text())["tool"]["uv"]["constraint-dependencies"]
    assert {p.split("==")[0] for p in pins} <= set(lock)


# ---- simulate.py and the checks --------------------------------------------------------------------------------------
def test_simulate_py_reproduces_the_recorded_curves_and_a_change_fails(reg, tmp_path):
    rec = released(reg, tmp_path)
    ok = subprocess.run([sys.executable, "simulate.py", "--check"], cwd=rec, capture_output=True, text=True)
    report = json.loads(ok.stdout.strip().splitlines()[-1])
    assert ok.returncode == 0 and report["ok"] and report["rows"] > 0 and report["rows_differing"] == 0, ok.stderr[-800:]
    curves = pd.read_csv(rec / "expected" / "timecourse.csv")
    curves.loc[curves.index[-1], "value"] *= 1.01                      # a deliberate change of 1 %
    curves.to_csv(rec / "expected" / "timecourse.csv", index=False)
    bad = subprocess.run([sys.executable, "simulate.py", "--check"], cwd=rec, capture_output=True, text=True)
    report = json.loads(bad.stdout.strip().splitlines()[-1])
    assert bad.returncode == 1 and not report["ok"] and report["rows_differing"] == 1
    assert "expected/timecourse.csv: sha256 changed" in REL.verify_record(rec, reg.root)


def test_verify_record_finds_added_data_and_unlisted_files(reg, tmp_path):
    rec = released(reg, tmp_path)
    (rec / "bundle").mkdir(); (rec / "bundle" / "x.pkt.zip").write_bytes(b"PK")
    (rec / "network").mkdir(); (rec / "network" / "edges.csv").write_text("a,b\n")
    page = next((rec / "webapp").rglob("bundle.json"))
    doc = json.loads(page.read_text())
    panel = next(iter(next(iter(doc["answers"].values()))["panels"].values()))
    panel["data"]["series"] = [{"t": [15], "y": [1.2]}]
    page.write_text(json.dumps(doc))
    REL._files_list(rec)                                               # even when the list is made again
    errs = "\n".join(REL.verify_record(rec, reg.root))
    assert "a run bundle in a record without data" in errs and "observed points in the web app" in errs
    assert "network tables in the record" in errs


def test_a_record_is_checked_against_the_registered_card(reg, tmp_path):
    rec = released(reg, tmp_path)
    card = json.loads((rec / "RUN_CARD.json").read_text()); card["run_id"] = "other"
    (rec / "RUN_CARD.json").write_text(json.dumps(card))
    errs = "\n".join(REL.verify_record(rec, reg.root))
    assert "RUN_CARD.json: sha256 changed" in errs and "not the card MODEL.toml names" in errs
    assert "not the registered card of r1" in errs


def test_the_archive_is_deterministic(reg, tmp_path):
    rec = released(reg, tmp_path)
    a, b = REL.archive(rec, tmp_path / "a.zip"), REL.archive(rec, tmp_path / "b.zip")
    assert a["sha256"] == b["sha256"] and a["size"] == b["size"]
    with zipfile.ZipFile(tmp_path / "a.zip") as z:
        names = z.namelist()
        assert names == sorted(names) and all(n.startswith("r1/") for n in names)
        assert {i.date_time for i in z.infolist()} == {REL.FIXED_TIME}


def test_the_register_of_releases_is_checked_both_ways(reg, tmp_path):
    rec = released(reg, tmp_path)
    arc = REL.archive(rec, tmp_path / "r1-v1.zip")
    card_sha = REL.tomllib.loads((rec / "MODEL.toml").read_text())["run"]["card_sha256"]
    entry = {"card_sha256": card_sha, "files_sha256": sha256_file(rec / REL.FILES), "archive": arc, "level": "no data",
             "record": {"host": "sandbox.zenodo.org", "id": 1, "doi": "10.5072/zenodo.1", "state": "draft"}}
    REL.record_release("r1", entry, reg.root)
    assert REL.verify_release("r1", rec, tmp_path / "r1-v1.zip", reg.root) == ([], [])
    assert REL.verify_registered_releases(reg.root) == []
    REL.record_release("r1", {**entry, "card_sha256": "0" * 64}, reg.root)
    errs, _ = REL.verify_release("r1", rec, None, reg.root)
    assert any("another card" in e for e in errs) and REL.verify_registered_releases(reg.root)
    REL.record_release("r1", entry, reg.root)
    (tmp_path / "other.zip").write_bytes(b"x")
    errs, _ = REL.verify_release("r1", None, tmp_path / "other.zip", reg.root)
    assert any("is not a recorded release" in e for e in errs)


def test_verify_release_notes_a_run_not_released_yet(reg, tmp_path):
    rec = released(reg, tmp_path)
    errs, notes = REL.verify_release("r1", rec, None, reg.root)
    assert errs == [] and "no release recorded" in notes[0]


def test_the_cli_releases_and_verifies(reg, tmp_path, monkeypatch, capsys):
    run(reg)
    monkeypatch.setattr(cli, "ROOT", reg.root)
    assert cli.main(["release-model", "r1", "--out", str(tmp_path / "rec")]) == 0
    assert "level 'no data'" in capsys.readouterr().out
    assert cli.main(["verify-release", "r1", "--record", str(tmp_path / "rec")]) == 0
    assert capsys.readouterr().out.strip().endswith("OK")
