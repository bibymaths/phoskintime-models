"""A phoskintime-studies version as the data of a run: `fetch --study`, `[run] study`, `build` from the bundle, the run
card, the licence draft and `Study.from_study`. The study, its bundle and its index are invented (tests/studysource.py);
nothing here downloads, except the `live` test, which is skipped unless asked for."""
import hashlib, importlib.util, io, json, os, tomllib, types
from pathlib import Path
import pandas as pd
import pytest
import tomlkit
from pktmodels import build as B, cli, licence as L, register, studies
from pktmodels.util import ROOT, sha256_file
from tests import studysource as SS
from tests.studykit import write_bundle


@pytest.fixture(autouse=True)
def _cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PKTMODELS_CACHE", str(tmp_path / "cache"))
    monkeypatch.delenv("PKTMODELS_STUDY_INDEX", raising=False)


def fetched(tmp_path, **published):
    index, bundle = SS.published(tmp_path, **published)
    studies.to_fetched(SS.SPEC_ID, tmp_path / "fetched", index=str(index))
    return tmp_path / "fetched"


# ---- the version and the index ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("spec", ["Synthetic2026", "Synthetic2026@1", "Synthetic2026@v0", "synthetic2026@v1", "S@v1"])
def test_a_study_version_is_named_with_its_version(spec):
    with pytest.raises(studies.StudySourceError, match="<id>@v<n>"):
        studies.parse(spec)
    assert studies.parse("Russier2025@v1") == ("Russier2025", "v1")


@pytest.mark.parametrize("change, match", [({"format": "phoskintime-study-index/2"}, "index format"),
                                           ({"source": {"host": "example.org"}}, "index host")])
def test_an_index_of_another_format_or_host_is_refused(tmp_path, change, match):
    index, _ = SS.published(tmp_path)
    doc = {**json.loads(index.read_text()), **change}
    index.write_text(json.dumps(doc))
    with pytest.raises(studies.StudySourceError, match=match):
        studies.to_fetched(SS.SPEC_ID, tmp_path / "out", index=str(index))


def test_a_version_not_in_the_index_is_refused_with_the_versions_it_has(tmp_path):
    index, _ = SS.published(tmp_path)
    with pytest.raises(studies.StudySourceError, match=r"0 entries.*Synthetic2026@v1"):
        studies.to_fetched("Synthetic2026@v2", tmp_path / "out", index=str(index))


def test_offline_a_url_index_is_not_read(tmp_path):
    with pytest.raises(studies.StudySourceError, match="offline"):
        studies.load_index("https://example.org/index.json", offline=True)


def test_only_https_is_read():
    with pytest.raises(studies.StudySourceError, match="only https"):
        studies._open("http://zenodo.org/api/records/1")


# ---- the fetch ----------------------------------------------------------------------------------------------------------
def test_fetch_writes_the_folder_contract_and_where_the_data_came_from(tmp_path):
    out = fetched(tmp_path)
    assert {"data.xlsx", "ids_input.csv", "ids.csv", "long.csv", "data_ref.json"} <= {p.name for p in out.iterdir()}
    assert not (out / "errors.csv").exists()                          # the invented study gives no sd
    bundle = tmp_path / "published" / f"{SS.SID}-{SS.VER}.zip"
    ref = json.loads((out / "data_ref.json").read_text())
    assert ref["source"] == "phoskintime-studies" and (ref["id"], ref["version"]) == (SS.SID, SS.VER)
    assert ref["doi"] == "10.5072/zenodo.100001" and ref["bundle_sha256"] == hashlib.sha256(bundle.read_bytes()).hexdigest()
    assert ref["index_url"] == "local file index.json" and ref["local_index"] and ref["index_host"] == "sandbox.zenodo.org"
    assert ref["study_time_unit"] == "min" and ref["value_types"] == {"phospho": "log2_fc", "protein": "log2_fc", "mrna": "log2_fc"}
    # the workbook as published, byte for byte
    assert sha256_file(out / "data.xlsx") == sha256_file(tmp_path / "curated" / SS.SID / "data.xlsx")
    ids = pd.read_csv(out / "ids.csv", dtype=str, keep_default_na=False)
    assert list(ids.columns) == ["input_row", "id", "status", "reason"] and set(ids.status) == {"ok"}
    assert set(ids.id) == {"P00001-Y-10-phospho", "P00001"}
    long = pd.read_csv(out / "long.csv")
    assert list(long.columns) == ["site_id", "condition", "replicate", "time", "value"]
    assert long.site_id.unique().tolist() == ["P00001-Y-10-phospho"] and long.time.tolist() == [0, 15, 60, 180]
    assert long.value.tolist() == SS.PHOSPHO                          # as published: no unit or value change
    sheets, _ = B.fetched_data(out)                                   # the kit reads it as any fetched folder
    assert B.mapped(sheets, "phospho").ptm_id.tolist() == ["P00001-Y-10-phospho"]


def test_a_bundle_whose_sha256_is_not_the_index_s_is_refused_and_not_kept(tmp_path):
    with pytest.raises(studies.StudySourceError, match="sha256"):
        fetched(tmp_path, entry_changes={"sha256": "0" * 64})
    assert not [p for p in (tmp_path / "cache").rglob("*") if p.is_file()]
    assert not (tmp_path / "fetched" / "data.xlsx").exists()


@pytest.mark.parametrize("name, mode", [("../evil.txt", 0o100644), ("/abs.txt", 0o100644), ("Other/x.txt", 0o100644),
                                        ("Synthetic2026/link", 0o120777), ("Synthetic2026/a/../../x", 0o100644)])
def test_a_bundle_entry_outside_its_study_folder_or_a_link_is_refused_before_anything_is_written(tmp_path, name, mode):
    with pytest.raises(studies.StudySourceError, match="not a file of the study folder"):
        fetched(tmp_path, extra={name: (b"x", mode)})
    assert not (tmp_path / "fetched" / "study").exists() and not (tmp_path / "evil.txt").exists()


def test_the_bundle_s_record_must_name_the_version_the_index_gives(tmp_path):
    index, bundle = SS.published(tmp_path, ver="v2")                # the bundle says v2 ...
    doc = json.loads(index.read_text()); doc["studies"][0].update(version="v1", file=f"{SS.SID}-v1.zip")
    index.write_text(json.dumps(doc))                                # ... the index v1
    with pytest.raises(studies.StudySourceError, match="study.toml says"):
        studies.to_fetched(SS.SPEC_ID, tmp_path / "fetched", index=str(index))


def test_a_workbook_with_several_time_units_is_refused(tmp_path):
    with pytest.raises(studies.StudySourceError, match="one unit for every sheet"):
        fetched(tmp_path, units=("min", "h", "min"))


def test_a_second_fetch_takes_the_cached_bundle(tmp_path):
    out = fetched(tmp_path)
    (tmp_path / "published" / f"{SS.SID}-{SS.VER}.zip").unlink()
    studies.to_fetched(SS.SPEC_ID, tmp_path / "again", index=str(tmp_path / "published" / "index.json"))
    assert sha256_file(tmp_path / "again" / "data.xlsx") == sha256_file(out / "data.xlsx")


def _served(tmp_path, monkeypatch, record_url=None):
    index, bundle = SS.published(tmp_path)
    url = "https://sandbox.zenodo.org/records/100001/files/Synthetic2026-v1.zip"
    doc = json.loads(index.read_text()); doc["studies"][0]["url"] = url
    pages = {"https://sandbox.zenodo.org/api/records/100001": {"files": [{"key": "Synthetic2026-v1.zip",
                                                                          "links": {"self": record_url or url}}]},
             (record_url or url): bundle.read_bytes()}
    asked = []

    def serve(url):
        """Stands in for Zenodo: the record (JSON) and the file, by URL."""
        asked.append(url)
        body = pages[url]
        return io.BytesIO(json.dumps(body).encode() if isinstance(body, dict) else body)
    monkeypatch.setattr(studies, "_open", serve)
    # the index as if read from a URL (a published index, not a local file)
    monkeypatch.setattr(studies, "load_index", lambda index=None, offline=False: (doc, "https://example.test/index.json", False))
    return asked


def test_a_published_bundle_is_taken_from_the_record_the_doi_names(tmp_path, monkeypatch):
    asked = _served(tmp_path, monkeypatch)
    studies.to_fetched(SS.SPEC_ID, tmp_path / "fetched")
    assert asked == ["https://sandbox.zenodo.org/api/records/100001",
                            "https://sandbox.zenodo.org/records/100001/files/Synthetic2026-v1.zip"]
    ref = json.loads((tmp_path / "fetched" / "data_ref.json").read_text())
    assert ref["index_url"] == "https://example.test/index.json" and not ref["local_index"]


def test_a_record_that_serves_another_file_than_the_index_names_is_refused(tmp_path, monkeypatch):
    _served(tmp_path, monkeypatch, record_url="https://elsewhere.example/Synthetic2026-v1.zip")
    with pytest.raises(studies.StudySourceError, match="the index says"):
        studies.to_fetched(SS.SPEC_ID, tmp_path / "fetched")


# ---- the run spec and the build ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("run, match", [({"study_key": "X2020"}, "exactly one data source"),
                                        ({"study": "Synthetic2026"}, "<id>@v<n>")])
def test_a_run_spec_names_one_data_source(run, match):
    s = SS.run_spec(**run)
    with pytest.raises(ValueError, match=match):
        B.check_spec(s)
    with pytest.raises(ValueError, match="exactly one data source"):
        B.check_spec({"run": {"id": "x"}})


def test_prescribed_inputs_are_not_taken_with_a_study_version():
    s = {**SS.run_spec(), "prescribed": {"protein_pool": "conserved"}}
    with pytest.raises(ValueError, match="prescribed"):
        B.check_spec(s)


def test_the_study_key_and_mechanism_of_a_study_version(tmp_path):
    out = fetched(tmp_path)
    assert B.study_key(SS.run_spec()) == SS.SID
    assert B.mechanism_file(SS.run_spec(), tmp_path, out) == out / "study" / SS.SID / "mechanism.toml"
    assert B.mechanism_file({**SS.run_spec(), "model": {"mechanism": "m.toml"}}, tmp_path, out) == tmp_path / "m.toml"
    assert B.network_spec(SS.run_spec()) == {"kind": "bundle"}


def build(tmp_path, s=None, **kw):
    root = SS.copy_registry(tmp_path)
    out = fetched(tmp_path)
    return B.build_study(s or SS.run_spec(), out, root / "work" / "synthetic_v1", root=root, **kw), out, root


def test_build_uses_the_bundle_s_config_mechanism_and_network_and_says_so(tmp_path):
    study, out, _ = build(tmp_path)
    src = out / "study" / SS.SID
    for name in ("data.xlsx", "mechanism.toml", "network/edges.csv", "network/manifest.json", "study.toml"):
        assert sha256_file(study / name) == sha256_file(src / name), name
    assert not any((study / n).exists() for n in ("ids.csv", "ids_input.csv"))   # the bundle's own ids
    config = tomllib.loads((study / "config.toml").read_text())
    assert config["study"]["name"] == "synthetic_v1" and config["networkmodel"]["seed"] == 42
    record = json.loads((study / B.BUILD_RECORD).read_text())
    assert record["study"] == SS.SPEC_ID and record["study_key"] == SS.SID
    assert record["study_source"]["mechanism"] == "the bundle's mechanism.toml"
    assert record["study_source"]["network"] == "the bundle's network/"
    assert record["study_source"]["bundle_sha256"] == json.loads((out / "data_ref.json").read_text())["bundle_sha256"]


DEVIATIONS = [{"key": "networkmodel.lambda_protein", "value": 0.0, "template": 1.0, "reason": "invented: no protein fit"},
              {"key": "networkmodel.n_starts", "value": 7, "template": 4, "reason": "invented"}]


def test_the_study_s_deviations_stay_unless_the_run_spec_states_the_key(tmp_path, no_library_check):
    """The kit's own defaults (lambda_* from the measured layers, n_starts 4) never overwrite a published deviation; a
    key the run spec states does, and the record says which."""
    root = SS.copy_registry(tmp_path)
    index, _ = SS.published(tmp_path, deviations=DEVIATIONS)
    studies.to_fetched(SS.SPEC_ID, tmp_path / "f", index=str(index))
    s = {**SS.run_spec(), "fit": {"seed": 3}}                       # states seed, not n_starts or lambda_protein
    study = B.build_study(s, tmp_path / "f", root / "work" / "synthetic_v1", root=root)
    nm = tomllib.loads((study / "config.toml").read_text())["networkmodel"]
    assert nm["lambda_protein"] == 0.0 and nm["n_starts"] == 7 and nm["seed"] == 3
    used = json.loads((study / B.BUILD_RECORD).read_text())["study_source"]["deviations"]
    assert used == {"kept": ["networkmodel.lambda_protein", "networkmodel.n_starts"], "overridden by the run spec": []}
    bundle = write_bundle(tmp_path / "b.pkt.zip", study, "synthetic_v1")      # and register finds them in place
    spec_path = tmp_path / "spec.toml"; spec_path.write_text(tomlkit.dumps(s))
    register.register(bundle, s, tmp_path / "f", study, spec_path=spec_path, mechanism_path=B.mechanism_file(s, root, tmp_path / "f"),
                      root=root)
    s2 = {**SS.run_spec(id="synthetic_v2"), "fit": {"n_starts": 2}}
    study2 = B.build_study(s2, tmp_path / "f", root / "work" / "synthetic_v2", root=root)
    assert tomllib.loads((study2 / "config.toml").read_text())["networkmodel"]["n_starts"] == 2
    assert json.loads((study2 / B.BUILD_RECORD).read_text())["study_source"]["deviations"]["overridden by the run spec"] == \
        ["networkmodel.n_starts"]


def test_build_takes_the_run_spec_s_mechanism_when_it_names_one(tmp_path):
    root = SS.copy_registry(tmp_path)
    out = fetched(tmp_path)
    mech = root / "mine.toml"
    mech.write_text((out / "study" / SS.SID / "mechanism.toml").read_text() + "\n# the run's own copy\n")
    study = B.build_study({**SS.run_spec(), "model": {"mechanism": "mine.toml"}}, out, root / "work" / "r", root=root)
    assert sha256_file(study / "mechanism.toml") == sha256_file(mech)
    assert json.loads((study / B.BUILD_RECORD).read_text())["study_source"]["mechanism"] == "the run spec's mine.toml"


def test_build_refuses_a_spec_and_a_fetched_folder_of_different_sources(tmp_path):
    root = SS.copy_registry(tmp_path)
    out = fetched(tmp_path)
    chronos = {"run": {"id": "r", "study_key": SS.SID}, "model": {"mechanism": "m.toml"}, "network": {"none": True}}
    with pytest.raises(ValueError, match="names a ChronosPTM study, the fetched folder holds a study version"):
        B.build_study(chronos, out, root / "work" / "r", root=root)


# ---- register -----------------------------------------------------------------------------------------------------------
@pytest.fixture
def no_library_check(monkeypatch):
    from pktmodels.pkt import api as _api
    monkeypatch.setattr(_api(), "check_bundle", lambda b: types.SimpleNamespace(ok=True, errors=[], warnings=[]))


def registered(tmp_path, spec=None, **kw):
    study, out, root = build(tmp_path)
    s = spec or SS.run_spec()
    bundle = write_bundle(tmp_path / "b.pkt.zip", study, "synthetic_v1")
    spec_path = tmp_path / "spec.toml"; spec_path.write_text(tomlkit.dumps(s))
    return register.register(bundle, s, out, study, spec_path=spec_path, mechanism_path=B.mechanism_file(s, root, out),
                             root=root, **kw), root


def test_register_records_the_study_version_on_the_card(tmp_path, no_library_check):
    card_path, root = registered(tmp_path)
    card = json.loads(Path(card_path).read_text())
    assert card["study_key"] == SS.SID and Path(card_path).parent == root / "private" / "models" / SS.SID / "synthetic_v1"
    src = card["study_source"]
    assert src["source"] == "phoskintime-studies" and src["study"] == SS.SPEC_ID and src["doi"] == "10.5072/zenodo.100001"
    assert src["mechanism"] == "the bundle's mechanism.toml" and len(src["bundle_sha256"]) == 64
    assert "phoskintime-studies Synthetic2026@v1" in card["data_source"]["kind"]
    assert "as phoskintime-studies Synthetic2026@v1 publishes them" in card["data_changes"]


def test_register_refuses_a_spec_that_names_another_version(tmp_path, no_library_check):
    with pytest.raises(ValueError, match="study version: the fetched folder holds 'Synthetic2026@v1'"):
        registered(tmp_path, spec=SS.run_spec(study="Synthetic2026@v2"))


def test_a_run_from_a_local_or_sandbox_index_is_not_registered_public(tmp_path, no_library_check):
    with pytest.raises((ValueError, L.LicenceError), match="zenodo.org index|licence"):
        registered(tmp_path, visibility="public")
    with pytest.raises(ValueError, match="published zenodo.org index"):
        register._require_api(SS.SID, {"source": "phoskintime-studies", "local_index": True, "index_host": "zenodo.org", "via": "index"})
    with pytest.raises(ValueError, match="published zenodo.org index"):
        register._require_api(SS.SID, {"source": "phoskintime-studies", "local_index": False,
                                       "index_host": "sandbox.zenodo.org", "via": "index"})
    register._require_api(SS.SID, {"source": "phoskintime-studies", "local_index": False, "index_host": "zenodo.org", "via": "index"})


# ---- the CLI and the licence draft --------------------------------------------------------------------------------------
def test_fetch_needs_a_pack_or_a_study(tmp_path, capsys):
    with pytest.raises(SystemExit):
        cli.main(["fetch", "--out", str(tmp_path / "x")])
    err = capsys.readouterr().err
    assert "--pack" in err and "--study" in err


def test_fetch_study_takes_no_chronosptm_source(tmp_path, capsys):
    with pytest.raises(SystemExit):
        cli.main(["fetch", "--study", SS.SPEC_ID, "--pack", "p", "--out", str(tmp_path / "x")])
    assert "give no --pack" in capsys.readouterr().err


def test_fetch_study_drafts_the_licence_record_and_leaves_the_owner_s_keys_unset(tmp_path, monkeypatch, capsys):
    root = SS.copy_registry(tmp_path)
    monkeypatch.setattr(cli, "ROOT", root)
    index, _ = SS.published(tmp_path, network_terms={"licences": ["CC BY-NC-SA 3.0"], "non_commercial": True,
                                                     "no_redistribution": False})
    assert cli.main(["fetch", "--study", SS.SPEC_ID, "--index", str(index), "--out", str(tmp_path / "f")]) == 0
    draft = root / "licences" / f"{SS.SID}.toml"
    rec = tomllib.loads(draft.read_text())
    assert "numeric_values_ok" not in rec and "redistribute_data" not in rec
    assert rec["license"] == "CC-BY-4.0" and rec["study_version"] == SS.SPEC_ID and rec["network_non_commercial"] is True
    assert "the owner's decision" in draft.read_text()
    with pytest.raises(L.LicenceError):                       # until the owner sets them, the record does not load
        L.load(SS.SID, root)
    assert "drafted" in capsys.readouterr().out
    draft.write_text(draft.read_text() + "# the owner's note\n")
    cli.main(["fetch", "--study", SS.SPEC_ID, "--index", str(index), "--out", str(tmp_path / "g")])
    assert draft.read_text().endswith("# the owner's note\n") and "left as it is" in capsys.readouterr().out


def test_the_chronosptm_fetch_keeps_its_flags():
    """The ChronosPTM path is unchanged: fetch still takes --pack, --api, --records and --emulate (tools/check_inventory.py)."""
    spec = importlib.util.spec_from_file_location("check_inventory", ROOT / "tools" / "check_inventory.py")
    ci = importlib.util.module_from_spec(spec); spec.loader.exec_module(ci)
    flags = {x.split()[-1] for x in ci.cli_surface() if x.startswith("pkt-models fetch --")}
    assert {"--api", "--records", "--pack", "--emulate", "--mapping", "--cache", "--offline", "--out", "--study", "--index"} <= flags


# ---- Study.from_study ---------------------------------------------------------------------------------------------------
def test_study_from_study_is_the_bundle_s_folder(tmp_path):
    from pktmodels import Study
    index, _ = SS.published(tmp_path)
    s = Study.from_study(SS.SPEC_ID, tmp_path / "mine", index=str(index))
    assert s.root == (tmp_path / "mine").resolve()
    assert sha256_file(s.root / "data.xlsx") == sha256_file(tmp_path / "curated" / SS.SID / "data.xlsx")
    assert set(s.data.sheets()) == {"phospho", "protein", "mrna"}
    again = Study.from_study(SS.SPEC_ID, tmp_path / "mine", index=str(index))    # the same version: the folder is kept
    assert again.root == s.root
    other, _ = SS.published(tmp_path / "o", sid="Other2026")
    with pytest.raises(FileExistsError, match="holds"):
        Study.from_study("Other2026@v1", tmp_path / "mine", index=str(other))


# ---- live: a sandbox record (skipped unless `pytest -m live` and PKTMODELS_LIVE_STUDY are given) ------------------
@pytest.mark.live
def test_live_a_sandbox_study_version_is_fetched_and_its_sha256_checked(tmp_path):
    spec, index = os.environ.get("PKTMODELS_LIVE_STUDY"), os.environ.get("PKTMODELS_LIVE_INDEX")
    if not (spec and index):
        pytest.skip("set PKTMODELS_LIVE_STUDY (id@version) and PKTMODELS_LIVE_INDEX (a sandbox index URL)")
    ref = json.loads(studies.to_fetched(spec, tmp_path / "f", index=index).read_text())
    assert ref["index_host"] == "sandbox.zenodo.org" and not ref["local_index"]
    assert sha256_file(next((tmp_path / "cache").rglob("*.zip"))) == ref["bundle_sha256"]
