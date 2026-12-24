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


def bundle_name(run_dir, zip: bool = False) -> str:
    """The file name `api.make_bundle` gives a run's bundle by default (`<run name>.pkt`, `.pkt.zip` with zip)."""
    from phoskintime.common.bundle.build import default_output
    return default_output(run_dir, zip=zip).name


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


def use_run_config(run) -> Path | None:
    """Workaround for phoskintime 0.7.6 (GAPS P-21, phoskintime#118) until a release fixes it; remove it then.

    Reading a finished run again (`Model.equations`, the exports, the lab) rebuilds it from the selected config, and
    with none selected it stops: "networkmodel config not found: config.toml". This selects, in this process, the
    config the run was made with (`networkmodel.analysis.run_config`: the `--conf` of its command.txt), as
    `phoskintime analyze` does for itself. Returns that file, or None when the run names none.
    """
    if run is None:
        return None
    from phoskintime.networkmodel.analysis import run_config
    from phoskintime.networkmodel.run import config
    conf = run_config(run)
    if conf is not None:
        config.use(conf)
    return conf


def runner_args(settings: dict) -> list[str]:
    """Keyword settings as PhosKinTime runner options, checked against the runner's own parser (`runner.build_parser`):
    `fit_evaluations_per_parameter=500` is `--fit-evaluations-per-parameter 500`, `sensitivity=True` the switch
    `--sensitivity`, `sensitivity_by_observable=True` `--sensitivity-by-observable true`. An unknown name is refused."""
    from collections import defaultdict
    from phoskintime.networkmodel.run.runner import build_parser
    actions = build_parser(defaultdict(lambda: None))._option_string_actions
    out = []
    for key, value in settings.items():
        option = "--" + key.replace("_", "-")
        action = actions.get(option)
        if action is None:
            raise ValueError(f"{key}: not a PhosKinTime runner option ({option}); "
                             "python -m phoskintime.networkmodel.run.runner --help lists them")
        if action.nargs == 0:                       # a switch
            if not isinstance(value, bool):
                raise ValueError(f"{key}: a switch ({option}); give True or False, not {value!r}")
            out += [option] if value else []
        else:
            out += [option, ("true" if value else "false") if isinstance(value, bool) else str(value)]
    return out


def sensitivity_name(model, site):
    """Workaround for phoskintime 0.7.6 (GAPS P-27) until a release fixes it; remove it then.

    `Model.sensitivity(site)` matches the observable `site`, or one ending in `_<site>`, but
    sensitivity_indices_by_observable.csv names them `<site>__<reduction>` (`sim.sensitivity.scalar_observables`), so a
    site is never found. This returns `site` when phoskintime finds it; else the one `<site>__<reduction>` it finds,
    for a reduction of `sim.sensitivity.REDUCTIONS`; else `site`, so that phoskintime's own error is raised.
    """
    if site is None:
        return None
    try:
        model.sensitivity(site)
        return site
    except KeyError:
        pass
    from phoskintime.networkmodel.sim.sensitivity import REDUCTIONS
    found = []
    for r in REDUCTIONS:
        try:
            model.sensitivity(f"{site}__{r}")
            found.append(f"{site}__{r}")
        except KeyError:
            pass
    return found[0] if len(found) == 1 else site
