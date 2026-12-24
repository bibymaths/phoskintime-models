"""The one place the kit imports phoskintime.

phoskintime 0.7.1 moved its modules into subpackages and kept no aliases for the old paths, so a move changes this
file only. The imports are made when a function is called: importing the library takes seconds.
"""
from pathlib import Path


def api():
    """`phoskintime.networkmodel.run.api` (validate_inputs, problem, run, read_results, simulate, make_bundle, check_bundle)."""
    from phoskintime.networkmodel.run import api as _api
    return _api


def config_text(template: str, settings: dict) -> str:
    """phoskintime 0.7.1's config template with ``key = value`` lines replaced; only `legacy` uses it."""
    from phoskintime.networkmodel.run.example import config_text as _config_text
    return _config_text(template, settings)


def shipped_file(name: str):
    """Path of a file the library ships, such as a priors file (`config_loader.shipped_file`)."""
    from phoskintime.config_loader import shipped_file as _shipped_file
    return _shipped_file(name)


def study():
    """`phoskintime.study` (init, load, check, run). phoskintime 0.7.1 has none: the release that adds it is needed."""
    try:
        from phoskintime import study as _study
    except ImportError:
        raise RuntimeError("the installed phoskintime has no `phoskintime.study` (0.7.1 has none); install the release "
                           "that has study folders") from None
    return _study


def study_mapping():
    """`phoskintime.study.mapping`: how `study map` names entities and which statuses it accepts."""
    from phoskintime.study import mapping
    return mapping


def study_ids():
    """`phoskintime.study.ids`: the canonical ids and PTM names."""
    from phoskintime.study import ids
    return ids


def has_study() -> bool:
    try:
        study()
    except RuntimeError:
        return False
    return True


def kinase_drive():
    """The library's kinase-drive class (`model.kinase_drive.KinaseDrive`), for the drive-shape tests."""
    from phoskintime.networkmodel.model.kinase_drive import KinaseDrive
    return KinaseDrive


def facade():
    """The `phoskintime` package, for `phoskintime.Model` and `phoskintime.compare` (the facade; `pktmodels.tools`
    checks that the installed release has them)."""
    import phoskintime
    return phoskintime


def study_convert():
    """`phoskintime.study.convert`: the value types and time units a study folder declares, and their spellings."""
    from phoskintime.study import convert
    return convert


def sbml_id(name: str) -> str:
    """A name as PhosKinTime writes it in SBML ids (`networkmodel.sim.model.sbml_id`): observables, lab variables."""
    from phoskintime.networkmodel.sim.model import sbml_id as _sbml_id
    return _sbml_id(name)


def plan_grids(folder, protein, rna=None, phospho=None) -> Path:
    """Workaround for phoskintime 0.7.6 (issue #118, GAPS P-24) until a release fixes it; remove it then.

    A model without data (`api.build_model(..., draw_from_prior=True)`) takes its rate bounds from the observation grids
    of the selected config, and phoskintime's own config.toml has none, so the build stops. This writes that same
    config.toml to `folder/config.toml` with only `[networkmodel.timepoints]` set to the planned sampling (minutes;
    `rna` and `phospho` default to the protein grid) and selects it in this process (`run.config.use`). Nothing else
    of the config changes, and no data are read.

    Returns:
        Path: the written config.toml.
    """
    import tomlkit
    from phoskintime.networkmodel.run import api, config

    def grid(times):
        times = [float(t) for t in times]
        if len(set(times)) < 2:
            raise ValueError(f"a planned grid needs at least two distinct times (minutes), got {times}")
        return times

    doc = tomlkit.parse(Path(api.default_config()).read_text(encoding="utf-8"))
    tp = doc["networkmodel"]["timepoints"]
    tp["protein"] = grid(protein)
    tp["rna"] = grid(protein if rna is None else rna)
    tp["phospho_protein"] = grid(protein if phospho is None else phospho)
    out = Path(folder) / "config.toml"
    out.write_text(tomlkit.dumps(doc), encoding="utf-8")
    config.use(out)
    return out
