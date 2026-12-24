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


def test_use_run_config_selects_the_config_a_run_was_made_with(tmp_path):
    """pkt.use_run_config: the workaround for P-21 until a release fixes it."""
    from phoskintime.networkmodel.run import config
    conf = tmp_path / "study" / "config.toml"
    conf.parent.mkdir()
    conf.write_text(Path(pkt.api().default_config()).read_text())
    run = tmp_path / "run"
    run.mkdir()
    assert pkt.use_run_config(run) is None and pkt.use_run_config(None) is None       # no command.txt: nothing
    (run / "command.txt").write_text(f"runner.py --conf {conf} --output-dir {run}\n")
    assert pkt.use_run_config(run) == conf and Path(config.selected().path) == conf


def test_runner_args_follow_the_runner_s_own_parser():
    assert pkt.runner_args({"fit_evaluations_per_parameter": 500, "sensitivity": True,
                            "sensitivity_by_observable": True}) == [
        "--fit-evaluations-per-parameter", "500", "--sensitivity", "--sensitivity-by-observable", "true"]
    assert pkt.runner_args({"sensitivity": False}) == []
    with pytest.raises(ValueError, match="not a PhosKinTime runner option"):
        pkt.runner_args({"fit_evaluation": 5})
    with pytest.raises(ValueError, match="a switch"):
        pkt.runner_args({"sensitivity": "yes"})


class _Sensitivity:
    """`Model.sensitivity` as phoskintime 0.7.6 has it: an exact id, or one ending in `_<site>` (GAPS P-27)."""

    def __init__(self, names):
        self.names = names

    def sensitivity(self, site):
        match = [n for n in self.names if n == site] or [n for n in self.names if n.endswith(f"_{site}")]
        if len(match) != 1:
            raise KeyError(site)
        return match[0]


def test_sensitivity_name_finds_the_reduced_observable():
    m = _Sensitivity(["X_P42229_Y_694__mean", "P_P42229__mean"])
    assert pkt.sensitivity_name(m, "X_P42229_Y_694") == "X_P42229_Y_694__mean"
    assert pkt.sensitivity_name(m, "X_P42229_Y_694__mean") == "X_P42229_Y_694__mean"      # given as it is
    assert pkt.sensitivity_name(m, "X_NOPE") == "X_NOPE" and pkt.sensitivity_name(m, None) is None  # phoskintime's error
    two = _Sensitivity(["X_A__mean", "X_A__max"])
    assert pkt.sensitivity_name(two, "X_A") == "X_A"                                       # never a silent choice
