"""pkt.plan_grids: the workaround for phoskintime#118 (GAPS P-24) until a release fixes it."""
from pathlib import Path

import pandas as pd
import pytest
import tomlkit

from pktmodels import pkt

DRIVE = '''
[[inputs]]
id = "kinase_drive"
kind = "expr"
value = "1 + 2 * exp(-0.1 * t)"
grid = [0, 5, 10, 30, 60]
source = "user"
'''


def build(folder):
    (folder / "mechanism.toml").write_text(Path(pkt.api().presets()["distributive"]).read_text() + DRIVE)
    edges = pd.DataFrame({"protein": ["P1", "P1"], "psite": ["Y_10", "S_20"], "kinase": "K1", "alpha": 1.0})
    return pkt.api().build_model(folder / "mechanism.toml", edges, kinase_source="user", draw_from_prior=True,
                                 seed=1, priors=pkt.shipped_file("priors_lognormal.toml"),
                                 parameters={"tf_scale": 1.0}, provenance={"tf_scale": "placeholder"})


@pytest.fixture(autouse=True)
def restore_selected_config(monkeypatch):
    """plan_grids selects a config for the whole process; put phoskintime's selection back after each test."""
    from phoskintime.networkmodel.run import config
    monkeypatch.setattr(config, "_CURRENT", config._CURRENT)


def test_without_it_the_installed_phoskintime_cannot_build(tmp_path, monkeypatch):
    """When this fails, a phoskintime release has fixed #118: remove pkt.plan_grids and its use in the guide."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="needs at least two distinct points"):
        build(tmp_path)


def test_it_changes_only_the_grids_of_phoskintime_s_own_config(tmp_path):
    out = pkt.plan_grids(tmp_path, protein=[0, 5, 10, 30, 60], rna=[0, 30, 60])
    own = tomlkit.parse(Path(pkt.api().default_config()).read_text()).unwrap()
    got = tomlkit.parse(out.read_text()).unwrap()
    assert got["networkmodel"].pop("timepoints") == {"protein": [0.0, 5.0, 10.0, 30.0, 60.0], "rna": [0.0, 30.0, 60.0],
                                                      "phospho_protein": [0.0, 5.0, 10.0, 30.0, 60.0]}
    own["networkmodel"].pop("timepoints")
    assert got == own


def test_a_model_without_data_builds_with_it(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pkt.plan_grids(tmp_path, protein=[0, 5, 10, 30, 60])
    assert len(build(tmp_path).parameters) > 0


def test_a_grid_of_one_time_is_refused(tmp_path):
    with pytest.raises(ValueError, match="at least two distinct times"):
        pkt.plan_grids(tmp_path, protein=[0, 0])
