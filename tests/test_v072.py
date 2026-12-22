"""What phoskintime 0.7.2 added: per-series sd, KinOpt/TFOpt inputs, the reports on the run card, priors, the study smoke
test and the old builder. Invented numbers throughout."""
import inspect, json, shutil, subprocess, sys, zipfile
import pandas as pd, pytest
from pktmodels import build, cli, fetch, legacy, pkt, register
from pktmodels.util import ROOT
from tests import studykit as S

needs_study = pytest.mark.skipif(not pkt.has_study(), reason="needs a phoskintime with phoskintime.study")
needs_071 = pytest.mark.skipif(pkt.has_study(), reason="the old builder runs with phoskintime 0.7.1 only")


@pytest.fixture
def reg(tmp_path, monkeypatch):
    return S.kit(tmp_path, monkeypatch)


def _card(path):
    return json.loads(path.read_text())


def test_sd_is_one_per_series_from_chronosptm_sigma(tmp_path):
    recs = [{**r, "sigma": s} for r, s in zip(S.records(), (0.1, 0.2, 0.2, 0.1))]
    obs, ref = fetch.to_study(recs, 0.0, mapper=S.mapper)
    assert list(obs.sd.round(6).unique()) == [round((0.025) ** 0.5, 6)] and "root mean square" in ref["errors"]["sd"]
    assert fetch.sheet(obs).columns.tolist()[len(fetch.ID_COLUMNS)] == "sd"


def test_no_sd_is_written_when_a_value_lacks_an_error():
    recs = [{**r, "sigma": s} for r, s in zip(S.records(), (0.1, None, 0.2, 0.1))]
    obs, ref = fetch.to_study(recs, 0.0, mapper=S.mapper)
    assert "sd" not in obs and ref["errors"]["sd"] is None


# --- KinOpt and TFOpt results ---

def _tool(path, edges_sha=None):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("run.kinopt/manifest.json", json.dumps({"network": {"edges_sha256": edges_sha}} if edges_sha else {}))


def _folder(tmp_path, edges_sha=None, name="a.kinopt.zip"):
    S.example.write_network(tmp_path / "network")
    (tmp_path / "tools").mkdir()
    _tool(tmp_path / "tools" / name, edges_sha)
    return {"tools": {"kinopt": f"results/{name}"}}


@pytest.mark.parametrize("sha, said", [(None, "not recorded"), ("0" * 64, "0" * 64)])
def test_a_tool_result_of_another_or_unknown_network_is_a_mismatch(tmp_path, sha, said):
    found = build.tool_network_mismatches(tmp_path, _folder(tmp_path, sha))
    assert [(m["tool"], m["network_of_the_tool_run"]) for m in found] == [("kinopt", said)]


def test_a_tool_bundle_that_records_the_study_network_matches(tmp_path):
    S.example.write_network(tmp_path / "other")
    s = _folder(tmp_path, build.network_sha256_of(tmp_path / "other" / "edges.csv"))
    assert build.tool_network_mismatches(tmp_path, s) == []


def test_unknown_tool_keys_are_refused():
    with pytest.raises(ValueError, match="unknown key"):
        build.tool_inputs({"tools": {"kinopt_results": "x"}})


def test_register_refuses_a_mismatched_tool_input_unless_allowed(reg, monkeypatch):
    found = [{"tool": "kinopt", "file": "r.xlsx", "network_of_the_tool_run": "not recorded", "network_of_the_study": "ab"}]
    monkeypatch.setattr(build, "tool_network_mismatches", lambda folder, spec: found)
    reg.refused(register.MismatchError, "allow-network-mismatch")
    assert _card(reg.go(allow_network_mismatch=True))["tool_network_mismatch"] == found


@pytest.mark.parametrize("name", ["provenance/study/folder/tools/a.kinopt.zip", "provenance/inputs/03_tfopt.xlsx"])
def test_tool_results_in_a_bundle_count_as_edges(tmp_path, name):
    with zipfile.ZipFile(tmp_path / "b.zip", "w") as z:
        z.writestr(f"r1.pkt/{name}", "x")
    assert register.edges_in_bundle(tmp_path / "b.zip") == [name]


# --- the run card ---

def test_card_names_tfs_without_data_and_labels_latent_ones(reg):
    regulators = {"data_drive_fallback": {"T1": "drop", "T2": "latent", "T3": "state"}}
    labels = _card(reg.go(bundle_args={"metadata": {"regulators": regulators}}))["labels"]
    assert labels["tfs_without_data"] == {"T1": "edges dropped", "T2": "unobserved (latent)", "T3": "own state, not observed"}


def test_card_says_whether_r0_was_fitted(reg, tmp_path):
    assert _card(reg.go())["starting_fraction"]["fitted_mrna_start"] is False
    table = tmp_path / "p.parquet"
    pd.DataFrame({"parameter": ["Rstart_P1"], "provenance": ["fitted"]}).to_parquet(table)
    args = {"members": {"tables/parameter_provenance.parquet": table.read_bytes()}}
    assert _card(reg.go(S.spec(run={"id": "r2"}), bundle_args=args))["starting_fraction"]["fitted_mrna_start"] is True


# --- with the library ---

@needs_study
@pytest.mark.parametrize("observation_model", sorted(build.PRIORS))
def test_the_priors_the_kit_selects_pass_the_mass_check_in_a_run(tmp_path, observation_model):
    """The kit writes no prior of its own; phoskintime checks each prior's mass when it builds the problem."""
    S.example.build_demo(tmp_path)
    root = tmp_path / "registry"
    spec = build.load_run(root / "runs" / "study_demo_v1.toml")
    spec["fit"] = {**spec["fit"], "observation_model": observation_model}
    out = build.build_study(spec, root / "private" / "fetched", root / "work" / "p", root=root)
    assert pkt.study().run(out, root / "work" / "runs" / "p")


@needs_study
def test_noise_data_is_refused_while_prescribed_rows_have_no_sd(tmp_path):
    """The kit does not invent an sd for a prescribed input (docs/GAPS.md P-18). Change this when phoskintime skips them."""
    root = S.example.make_registry(tmp_path / "registry")
    fetched = S.write_fetched(tmp_path / "fetched", S.records(sigma=0.1))
    spec = build.load_run(root / "runs" / "study_demo_v1.toml")
    spec["config"] = {"networkmodel": {"noise": "data"}}
    S.example.write_network(root / "network", acc="P42229")
    with pytest.raises(ValueError, match="protein rows have no positive sd"):
        build.build_study(spec, fetched, root / "work" / "n", root=root)


@needs_study
def test_study_init_map_check_gives_no_warning():
    done = subprocess.run([sys.executable, str(ROOT / "tools" / "study_smoke.py")], capture_output=True, text=True)
    assert done.returncode == 0 and "no errors, no warnings" in done.stdout, done.stdout[-2000:] + done.stderr[-2000:]


@needs_071
def test_the_legacy_builder_writes_a_project_phoskintime_071_accepts(tmp_path):
    S.example.make_registry(tmp_path / "registry")
    fetched = S.write_fetched(tmp_path / "fetched")
    spec = build.load_run(tmp_path / "registry" / "runs" / "study_demo_v1.toml")
    shutil.copy(pkt.shipped_file("models/distributive.toml"), tmp_path / "registry" / "mechanism.toml")   # format 1
    config = legacy.build_project(spec, fetched, tmp_path / "p", root=tmp_path / "registry")
    assert pkt.api().validate_inputs(config).ok


@needs_study
def test_the_legacy_builder_refuses_a_newer_phoskintime(tmp_path):
    with pytest.raises(RuntimeError, match="0.7.1"):
        legacy.build_project({}, tmp_path, tmp_path / "p")


@needs_study
def test_tool_workbooks_named_in_the_run_spec_reach_the_run_and_its_bundle(tmp_path):
    root = S.example.make_registry(tmp_path / "registry")
    S.example.build_demo(tmp_path / "other")
    (root / "results").mkdir()
    for name, row in {"Alpha Values": {"Gene": "P00001", "Psite": "Y_10", "Kinase": "K00001", "Alpha": 1.0},
                      "Beta Values": {"Kinase": "K00001", "Psite": "", "Beta": 1.0}}.items():
        mode = "a" if (root / "results" / "kinopt_results.xlsx").is_file() else "w"
        with pd.ExcelWriter(root / "results" / "kinopt_results.xlsx", mode=mode, engine="openpyxl") as xw:
            pd.DataFrame([row]).to_excel(xw, sheet_name=name, index=False)
    spec = build.load_run(root / "runs" / "study_demo_v1.toml")
    spec["tools"] = {"kinopt": "results/kinopt_results.xlsx"}
    fetched = tmp_path / "other" / "registry" / "private" / "fetched"
    with pytest.raises(ValueError, match="allow-network-mismatch"):
        build.build_study(spec, fetched, root / "work" / "no", root=root)
    out = build.build_study(spec, fetched, root / "work" / "t", root=root, allow_network_mismatch=True)
    bundle = next(pkt.study().run(out, root / "work" / "runs" / "study_demo_v1").glob("*.zip"))
    assert "provenance/study/folder/tools/kinopt_results.xlsx" in register.edges_in_bundle(bundle)


@pytest.mark.parametrize("flags, seen", [([], False), (["--allow-network-mismatch"], True)])
def test_the_build_command_passes_its_arguments_to_build_study(tmp_path, monkeypatch, flags, seen):
    calls = []
    real = build.build_study
    def record(*args, **kwargs):
        inspect.signature(real).bind(*args, **kwargs)          # a name build_study does not take is an error
        calls.append(kwargs["allow_network_mismatch"])
        return tmp_path
    monkeypatch.setattr(build, "build_study", record)
    spec = ROOT / "examples" / "study_demo" / "spec.toml"
    assert cli.main(["build", str(spec), "fetched", "--out", str(tmp_path), *flags]) == 0 and calls == [seen]
