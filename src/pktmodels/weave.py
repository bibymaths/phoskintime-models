"""ptmweave: canonical ids and networks. The only module that imports it."""
from __future__ import annotations


class WeaveError(RuntimeError):
    pass


def mapper(mapping=None, cache=None, offline=False):
    """A function for fetch.to_study: DataFrame(uniprot, residue, position, ptm) -> ptmweave.map's table.

    mapping: a mapping table of your own (ptmweave's `--mapping`); else the UniProt files in ptmweave's cache."""
    from ptmweave.idmap import map_entities
    return lambda table: map_entities(table, mapping=mapping, cache=cache, offline=offline)


def version() -> str:
    try:
        from importlib.metadata import version as v
        return v("ptmweave")
    except Exception:       # noqa: BLE001 - only recorded
        return "unknown"


def build_network(entities_csv, out, *, sources: list[str], min_evidence: str, expand: str | None = None,
                  mapping=None, cache=None, offline=False) -> None:
    """`ptmweave build <entities> -o <out> --sources ... --min-evidence ...` (the sources must have been fetched)."""
    from ptmweave.cli import main
    argv = ["build", str(entities_csv), "-o", str(out), "--sources", ",".join(sources), "--min-evidence", str(min_evidence)]
    if expand:
        argv += ["--expand", str(expand)]
    argv += [x for flag, v in (("--mapping", mapping), ("--cache", cache)) if v for x in (flag, str(v))]
    argv += ["--offline"] if offline else []
    if code := main(argv):
        raise WeaveError(f"ptmweave build failed (exit {code}): ptmweave {' '.join(argv)}")
