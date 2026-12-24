"""The tools `pktmodels.Study` connects, loaded in one place.

phoskintime is imported only through `pkt.py` and ptmweave only through `weave.py`; ptmcurve, KinOpt, TFOpt and
phoskintime-ude only here. Each is imported when a step first needs it, so `import pktmodels` stays light, and a tool
that is not installed (or is a release without the Python class a step calls) fails with a sentence that says which.

`use(name, module)` puts another module in a tool's place for this process; the tests use it to run the facade on
stand-ins until the tools' facade releases are out. `use(name, None)` puts the installed tool back.
"""
from __future__ import annotations

import contextlib
import importlib
import sys

#: tool -> (how to install it, the importer). phoskintime and ptmweave go through their one module.
TOOLS = {
    "phoskintime": "phoskintime >= 0.7.6",
    "ptmweave": "ptmweave >= 0.3.1",
    "ptmcurve": "ptmcurve (pip install ptmcurve: the Python package of the ptmcurve crate)",
    "kinopt": "kinopt >= 0.13.0",
    "tfopt": "tfopt >= 0.3.3",
    "phoskintime_ude": "phoskintime-ude >= 0.1.1",
}
_OVERRIDES: dict = {}


class ToolMissing(RuntimeError):
    """A tool, or the part of it a step calls, is not installed."""


def _import(name: str):
    if name == "phoskintime":
        from pktmodels import pkt
        return pkt.facade()
    if name == "ptmweave":
        from pktmodels import weave
        return weave.module()
    return importlib.import_module(name)


def get(name: str, *attrs: str):
    """The module of a tool, checked to have `attrs` (dotted: "Network.regulators").

    Raises:
        ToolMissing: the tool is not installed, or has no such attribute (the message names the release needed).
    """
    if name not in TOOLS:
        raise KeyError(f"unknown tool {name!r}; one of {sorted(TOOLS)}")
    mod = _OVERRIDES.get(name)
    if mod is None:
        try:
            mod = _import(name)
        except ImportError as err:
            raise ToolMissing(f"{name} is not installed ({err}); install {TOOLS[name]}") from None
    for attr in attrs:
        obj = mod
        for part in attr.split("."):
            obj = getattr(obj, part, None)
            if obj is None:
                raise ToolMissing(f"the installed {name} has no {attr}; install {TOOLS[name]}")
    return mod


def use(name: str, module) -> None:
    """Put `module` in the place of tool `name` for this process (None: the installed tool again)."""
    if name not in TOOLS:
        raise KeyError(f"unknown tool {name!r}; one of {sorted(TOOLS)}")
    if module is None:
        _OVERRIDES.pop(name, None)
    else:
        _OVERRIDES[name] = module


def overridden(name: str) -> bool:
    """True when tool `name` is a stand-in (`use`) in this process."""
    return name in _OVERRIDES


def version(name: str) -> str:
    """The version of a tool as the report records it: its `__version__`, else the installed distribution's."""
    mod = _OVERRIDES.get(name)
    if mod is not None:
        return str(getattr(mod, "__version__", "stand-in"))
    from importlib.metadata import PackageNotFoundError, version as dist_version
    try:
        return dist_version(name.replace("_", "-"))
    except PackageNotFoundError:
        return "not installed"


@contextlib.contextmanager
def workers_without_the_script():
    """While a tool runs in this process, its `spawn` workers do not run the user's script again.

    multiprocessing's `spawn` (TFOpt's multi-start pool, `tfopt.local.opt.workers`) starts each worker by running the
    main script again, so a script without `if __name__ == "__main__":` (examples/my_study.py) would run again, from
    the top, in every worker. With the main module's file and spec hidden, the workers start as they do from a
    notebook: they import only the tool's own modules, which hold the functions they run. Restored afterwards.
    """
    main = sys.modules.get("__main__")
    hidden = {k: getattr(main, k) for k in ("__file__", "__spec__") if getattr(main, k, None) is not None}
    for k in hidden:
        setattr(main, k, None) if k == "__spec__" else delattr(main, k)
    try:
        yield
    finally:
        for k, v in hidden.items():
            setattr(main, k, v)
