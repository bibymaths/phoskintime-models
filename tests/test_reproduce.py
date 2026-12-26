"""`pkt-models reproduce` and `pkt-models drift`, on records of invented runs (tests/recordkit.py).

Most tests simulate with this interpreter (`--here`). One test makes the record's own environment from its uv.lock,
offline from uv's cache, as `--simulate` does; the empty-cache case downloads from PyPI and runs only in
tests/test_zenodo_live.py and the drift workflow."""
import json, re, sys, tomllib, types, zipfile
from pathlib import Path
import pandas as pd
import pytest
import tomlkit
from pktmodels import build as B, cli, register, release as REL, reproduce as RP, zenodo as Z
from tests import studykit as K, studysource as SS
from tests.recordkit import members, reg, released, run  # noqa: F401 - reg is a fixture
from tests.test_zenodo import FakeZenodo, TOKEN


def tamper_curve(folder: Path, factor=1.01) -> None:
    """A deliberate change of one recorded value, with FILES.sha256 made again, so only the comparison can see it."""
    p = folder / "expected" / "timecourse.csv"
    t = pd.read_csv(p)
    t.loc[t.index[-1], "value"] *= factor
    t.to_csv(p, index=False, float_format="%.17g")
    REL._files_list(folder)


def changed_parameter(sbml: str) -> str:
    """The SBML with its first ck_ parameter (a kinase activity) scaled by 1.5."""
    pid, old = next((k, v) for k, v in RP._sbml_parameters(sbml).items() if k.startswith("ck_"))
    tag = re.search(rf'<parameter\b[^>]*\bid="{re.escape(pid)}"[^>]*>', sbml).group(0)
    new = re.sub(r'\bvalue="[^"]*"', f'value="{old * 1.5}"', tag)
    assert new != tag
    return sbml.replace(tag, new, 1)


def local_record(reg, run_id="r1"):
    return REL.release_model(run_id, reg.root / "work" / "records" / run_id, root=reg.root).parent


# ---- reproduce --simulate -------------------------------------------------------------------------------------------
def test_a_run_s_record_reproduces_here_and_the_report_says_how(reg, tmp_path):
    run(reg)
    rep = RP.reproduce("r1", here=True, root=reg.root, out=tmp_path / "w")
    assert rep["ok"] and rep["record_unchanged"] and rep["simulate"]["rows"] > 0 and rep["simulate"]["rows_differing"] == 0
    assert "--here" in rep["environment"] and "not thereby validated" in rep["note"]
    assert json.loads((tmp_path / "w" / "reproduce-r1.json").read_text())["ok"]
    assert set(rep["times"]) == {"locate_s", "environment_s", "simulate_s", "total_s"}


def test_a_deliberate_change_shows_up_as_a_failure(reg, tmp_path):
    run(reg)
    folder = local_record(reg)
    tamper_curve(folder)
    rep = RP.reproduce("r1", here=True, root=reg.root, out=tmp_path / "w")
    assert not rep["ok"] and rep["simulate"]["rows_differing"] == 1 and rep["simulate"]["exit_code"] == 1


def test_a_record_that_does_not_check_is_not_simulated(reg, tmp_path):
    run(reg)
    folder = local_record(reg)
    (folder / "expected" / "timecourse.csv").write_text("scenario,time,variable,value\n")    # FILES.sha256 not redone
    with pytest.raises(RP.ReproduceError, match="sha256 changed"):
        RP.reproduce("r1", here=True, root=reg.root, out=tmp_path / "w")


def test_a_published_record_reproduces_from_its_doi(reg, tmp_path, monkeypatch):
    monkeypatch.setenv("ZENODO_SANDBOX_TOKEN", TOKEN)
    monkeypatch.setenv("PKTMODELS_CACHE", str(tmp_path / "cache"))
    run(reg)
    fake = FakeZenodo()
    z = Z.Zenodo(True, opener=fake)
    Z.draft("r1", z, community="pkt-models-tests", root=reg.root, work=tmp_path / "work")
    Z.publish("r1", z, reg.root)
    rep = RP.reproduce("10.5072/zenodo.101", here=True, root=reg.root, out=tmp_path / "w", opener=fake)
    assert rep["ok"] and rep["located"]["kind"] == "doi" and rep["located"]["host"] == "sandbox.zenodo.org"


def test_the_record_s_own_environment_is_made_from_its_lock(reg, tmp_path):
    """`--simulate` without --here: a new venv from the record's uv.lock (offline here: from uv's cache)."""
    run(reg)
    rep = RP.reproduce("r1", offline=True, root=reg.root, out=tmp_path / "w")
    assert rep["ok"], rep["simulate"]
    assert rep["python"] == str(tmp_path / "w" / "venv-r1" / "bin" / "python") and rep["python"] != sys.executable
    assert rep["simulate"]["phoskintime"] == rep["pinned"]["phoskintime"]


# ---- refit and compare ----------------------------------------------------------------------------------------------
def test_refit_of_a_chronosptm_run_gives_the_commands_and_fits_nothing(reg, tmp_path):
    run(reg)
    out = RP.refit("r1", root=reg.root, out=tmp_path / "refit")
    assert not out["fetched_and_built"] and out["steps"]["fetch"].startswith("pkt-models fetch --pack")
    assert out["fit (the owner runs it; not run here)"].startswith("phoskintime study run ")
    assert not (tmp_path / "refit" / "runs").exists()


def test_refit_of_a_study_version_fetches_it_and_builds_it_again(tmp_path, monkeypatch, invented_sbml):
    monkeypatch.setenv("PKTMODELS_CACHE", str(tmp_path / "cache"))
    monkeypatch.delenv("PKTMODELS_STUDY_INDEX", raising=False)
    from pktmodels.pkt import api as _api
    monkeypatch.setattr(_api(), "check_bundle", lambda b: types.SimpleNamespace(ok=True, errors=[], warnings=[]))
    from pktmodels import studies
    root = SS.copy_registry(tmp_path)
    index, _ = SS.published(tmp_path)
    fetched = studies.to_fetched(SS.SPEC_ID, tmp_path / "fetched", index=str(index)).parent
    spec = SS.run_spec()
    study = B.build_study(spec, fetched, root / "work" / "synthetic_v1", root=root)
    bundle = K.write_bundle(tmp_path / "b.pkt.zip", study, "synthetic_v1", members=members(invented_sbml))
    spec_path = tmp_path / "spec.toml"; spec_path.write_text(tomlkit.dumps(spec))
    register.register(bundle, spec, fetched, study, spec_path=spec_path, mechanism_path=B.mechanism_file(spec, root, fetched),
                      root=root)
    out = RP.refit("synthetic_v1", root=root, out=tmp_path / "refit", index=str(index))
    assert out["fetched_and_built"] and (tmp_path / "refit" / "study" / "config.toml").is_file()
    assert out["steps"]["fetch"] == f"pkt-models fetch --study {SS.SPEC_ID} --out {tmp_path / 'refit' / 'fetched'}"
    assert "synthetic_v1-refit" in out["fit (the owner runs it; not run here)"]
    assert not (tmp_path / "refit" / "runs").exists()                          # nothing was fitted


def test_compare_gives_the_size_of_the_difference_not_a_verdict(reg, tmp_path):
    card = run(reg)
    bundle = Path(card).parent / json.loads(Path(card).read_text())["bundle"]["file"]
    same = RP.compare("r1", bundle, root=reg.root)
    assert same["same_structure"] and same["within_record_tolerance"] and same["parameters"]["max_relative_change"] == 0
    other = tmp_path / "refit.pkt.zip"
    with zipfile.ZipFile(bundle) as zin, zipfile.ZipFile(other, "w") as zout:
        for i in zin.infolist():
            body = zin.read(i)
            if i.filename.endswith("provenance/model/model.xml"):
                body = changed_parameter(body.decode()).encode()
            zout.writestr(i, body)
    moved = RP.compare("r1", other, root=reg.root)
    assert moved["same_structure"] and abs(moved["parameters"]["max_relative_change"] - 0.5) < 1e-9
    assert moved["parameters"]["largest"][0][0].startswith("ck_") and "optimiser's noise" in moved["note"]


# ---- drift ----------------------------------------------------------------------------------------------------------
def test_drift_reports_a_record_that_moved_and_writes_its_issue(reg, tmp_path):
    run(reg); run(reg, "r2")
    a, b = local_record(reg, "r1"), local_record(reg, "r2")
    tamper_curve(b, 1.05)
    rows = RP.drift(records=[a, b], root=reg.root, out=tmp_path / "d", here=True)
    assert [(r["run_id"], r["moved"]) for r in rows] == [("r1", False), ("r2", True)]
    assert json.loads((tmp_path / "d" / "drift.json").read_text()) == rows
    title, body = RP.issue_text(rows[1])
    assert title.startswith("drift: r2 (") and "rows differing: 1 of" in body and "does not say which result is right" in body


def test_drift_takes_the_published_records_of_the_register(reg, tmp_path):
    run(reg)
    folder = local_record(reg)
    arc = REL.archive(folder, tmp_path / "r1-model-v1.zip")
    base = {"card_sha256": tomllib.loads((folder / "MODEL.toml").read_text())["run"]["card_sha256"],
            "files_sha256": "x", "archive": arc, "level": "no data"}
    REL.record_release("r1", {**base, "record": {"host": "zenodo.org", "id": 5, "doi": "10.5281/zenodo.5", "state": "draft"}}, reg.root)
    assert RP.published(reg.root) == []
    REL.record_release("r1", {**base, "record": {"host": "zenodo.org", "id": 5, "doi": "10.5281/zenodo.5", "state": "published"}}, reg.root)
    assert RP.published(reg.root) == [{"run_id": "r1", "doi": "10.5281/zenodo.5", "host": "zenodo.org"}]
    assert RP.published(reg.root, sandbox=True) == []


def test_drift_with_nothing_published_checks_nothing(reg, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ROOT", reg.root)
    assert cli.main(["drift", "--here", "--out", str(tmp_path / "d")]) == 0
    assert "nothing to check" in capsys.readouterr().out


def test_the_cli_reproduces_and_says_pass_or_fail(reg, tmp_path, monkeypatch, capsys):
    run(reg)
    monkeypatch.setattr(cli, "ROOT", reg.root)
    assert cli.main(["reproduce", "r1", "--simulate", "--here", "--out", str(tmp_path / "w")]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith("PASS: r1")
    tamper_curve(local_record(reg))
    assert cli.main(["reproduce", "r1", "--simulate", "--here", "--out", str(tmp_path / "w2")]) == 1
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith("FAIL: r1")


def test_the_drift_workflow_opens_one_issue_per_record_that_moved_and_none_twice():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import drift_issues
    moved = {"ref": "10.5281/zenodo.7", "run_id": "a", "moved": True, "pinned": "0.8.0", "latest": "0.9.0",
             "simulate": {"rows": 10, "rows_differing": 2, "rtol": 1e-5, "atol": 1e-8, "rows_only_in_one": 0,
                          "max_abs_difference": 0.1}}
    same = {**moved, "run_id": "b", "ref": "10.5281/zenodo.8", "moved": False}
    broken = {"ref": "10.5281/zenodo.9", "run_id": "c", "moved": True, "latest": "0.9.0", "error": "ZenodoError: x"}
    todo = drift_issues.plan([moved, same, broken], set())
    assert [t for t, _ in todo] == ["drift: a (10.5281/zenodo.7) with phoskintime 0.9.0",
                                    "drift: c (10.5281/zenodo.9) with phoskintime 0.9.0"]
    assert "error: `ZenodoError: x`" in todo[1][1]
    assert drift_issues.plan([moved], {todo[0][0]}) == []
    wf = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "drift.yml").read_text()
    assert "pkt-models drift --json drift.json" in wf and "drift_issues.py drift.json --open" in wf and "issues: write" in wf


# ---- with the network (PyPI): `pytest -m live` ------------------------------------------------------------------------
@pytest.mark.live
def test_a_record_reproduces_from_an_empty_uv_cache(reg, tmp_path):
    run(reg)
    rep = RP.reproduce("r1", fresh_cache=True, root=reg.root, out=tmp_path / "w")
    print(f"\nempty uv cache: {rep['times']}, phoskintime {rep['simulate'].get('phoskintime')}")
    assert rep["ok"], rep["simulate"]


@pytest.mark.live
def test_drift_with_the_latest_releases(reg, tmp_path):
    run(reg)
    rows = RP.drift(records=[local_record(reg)], root=reg.root, out=tmp_path / "d")
    print(f"\ndrift: {[(r['run_id'], r['pinned'], r['latest'], r['moved'], r['seconds'], r['environment_s']) for r in rows]}")
    assert rows[0]["latest"] == RP.latest_version("phoskintime") and "error" not in rows[0]
