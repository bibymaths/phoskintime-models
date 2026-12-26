"""Every test: saves go to its own tmp folder (`PKTMODELS_RUN_DIR`), and nothing is shown (`PKTMODELS_SHOW=0`). The
tests of showing set `PKTMODELS_SHOW`, and delete `CI`, themselves."""
import pytest


@pytest.fixture(autouse=True)
def _run_dir_and_no_showing(monkeypatch, tmp_path):
    monkeypatch.setenv("PKTMODELS_RUN_DIR", str(tmp_path))
    monkeypatch.setenv("PKTMODELS_SHOW", "0")


INVENTED_TIMES = [0.0, 15.0, 60.0, 180.0]


@pytest.fixture(scope="session")
def invented_sbml(tmp_path_factory) -> str:
    """The SBML of an invented model, built by phoskintime without data (`api.build_model`, parameters drawn from the
    prior, seed 1): study_demo's mechanism with an invented exponential drive and one invented edge. Not a fit."""
    import pandas as pd
    from pktmodels.pkt import api
    from tests import studykit as S
    work = tmp_path_factory.mktemp("invented_model")
    mech = (S.MECH.read_text() + '\n[[inputs]]\nid = "kinase_drive"\nkind = "expr"\nvalue = "exp(-0.02 * t)"\n'
            'grid = [0, 15, 60, 180]\ndoc = "invented"\n')
    (work / "mechanism.toml").write_text(mech)
    edges = pd.DataFrame([{"protein": "P42229", "psite": "Y_694", "kinase": "K00001", "alpha": 1.0}])
    api().build_model(work / "mechanism.toml", edges, parameters={"tf_scale": 1.0}, provenance={"tf_scale": "placeholder"},
                      draw_from_prior=True, seed=1, time_points={k: INVENTED_TIMES for k in ("protein", "rna", "phospho")},
                      out=work / "model")
    return (work / "model" / "model.xml").read_text()
