"""The one place the kit imports phoskintime.

phoskintime 0.7.1 moved its modules into subpackages and kept no aliases for the old paths, so a move changes this
file only. The imports are made when a function is called: importing the library takes seconds.
"""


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



# ---- model records (release.py) ---------------------------------------------------------------------------------------
def version() -> str:
    """The installed phoskintime's version."""
    from importlib.metadata import version as _version
    return _version("phoskintime")


def bundle_sbml(bundle) -> str:
    """The fitted model's SBML text in a run bundle (`networkmodel.sim.load`: provenance/model/model.xml)."""
    from phoskintime.networkmodel import sim
    return sim.load(bundle).sbml


def timecourse(model, times):
    """`api.simulate(model, preset="timecourse", times=...)`'s trajectories: scenario, time, variable, value,
    fold_change. The integration is the library's."""
    return api().simulate(model, preset="timecourse", times=list(times)).trajectories


def write_omex(path, entries) -> "object":
    """A COMBINE archive with phoskintime's writer (`exchange.combine.write_omex`, pymetadata). entries: (file,
    location, master) tuples; exactly one master, the SBML model. Returns `validate_omex`'s report."""
    from phoskintime.networkmodel.exchange import combine
    combine.write_omex(path, [combine.Entry(path=f, location=loc, master=master) for f, loc, master in entries])
    return combine.validate_omex(path)


def webapp_of_model(model_xml, out, end: float) -> "object":
    """The static web app of a model (`sim.panels_bundle.build` with data=False): model curves only, no observed
    points. Returns the folder that holds its index.html."""
    from pathlib import Path
    from phoskintime.networkmodel import sim
    from phoskintime.networkmodel.sim import panels_bundle
    report = panels_bundle.build(None, Path(out), model=sim.load(Path(model_xml)), data=False, end=float(end))
    return Path(report["path"])
