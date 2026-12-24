#!/usr/bin/env python3
"""CI: run examples/my_study.py top to bottom, as written, in a new folder with the invented raw files.

By default every tool is a stand-in of tests/standins.py (same shapes, nothing computed is a fit): quick, for every
push. phoskintime's study folders, id mapping (`ptmweave map`, offline with the invented mapping table) and model
families are always the released ones.

    python tools/run_my_study.py [FOLDER] [--gallery] [--real]      # default: a temporary folder

--gallery: then examples/gallery.py in the same folder (its slow lines left out, as in CI).
--real: the released tools (phoskintime, KinOpt and TFOpt fit, ptmcurve smooths, phoskintime-ude trains, on the
        invented data); a stand-in only for standins.NOT_RELEASED_HERE: ptmweave's build, which downloads its
        sources. The last line, study.explore(), is not served: it serves until Ctrl+C.
"""
import os, runpy, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def prepare(work: Path, real: bool) -> Path:
    """The example's folder (the raw files, my_study.py, gallery.py), the environment, the stand-ins, and, on the
    released tools, a `study.explore()` that does not serve. Changes into `work`. Also used by build_run_page.py."""
    work.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "examples" / "raw", work / "raw", dirs_exist_ok=True)
    for name in ("my_study.py", "gallery.py"):
        shutil.copy(ROOT / "examples" / name, work / name)
    os.environ.setdefault("MPLBACKEND", "Agg")
    os.environ["PKTMODELS_MAPPING"] = str(work / "raw" / "mapping.csv")
    os.environ["PKTMODELS_RUN_DIR"] = str(work)            # what the script saves: work/.run/pktmodels/<run id>/
    os.environ.setdefault("PKTMODELS_SHOW", "0")           # unattended: nothing shown unless asked for
    sys.path.insert(0, str(ROOT / "tests"))
    import standins
    standins.install(standins.NOT_RELEASED_HERE if real else None)
    if real:
        # study.explore() serves PhosKinTime's app until Ctrl+C (networkmodel.app.server.serve), so it cannot run
        # unattended: here it only checks that the app is there, and says so.
        import pktmodels.facade as facade

        def explore(self, **options):
            from phoskintime.networkmodel.app import server
            assert callable(server.serve)
            print("explore: not served here (it serves until Ctrl+C); phoskintime's app is installed", flush=True)
            return 0
        facade.Study.explore = explore
    os.chdir(work)
    return work


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    gallery, real = "--gallery" in argv, "--real" in argv
    argv = [a for a in argv if a not in ("--gallery", "--real")]
    work = prepare(Path(argv[0]) if argv else Path(tempfile.mkdtemp(prefix="my_study-")), real)
    import standins
    print(f"my_study: running in {work} on " + (f"the released tools (stand-ins: {', '.join(standins.NOT_RELEASED_HERE)})"
          if real else "stand-ins (not fits)"), flush=True)
    runpy.run_path(str(work / "my_study.py"), run_name="__main__")
    saved = work / ".run" / "pktmodels" / "latest"
    for need in ("studies/il2/data.xlsx", "studies/il2/ids.csv", "studies/il2/network/manifest.json",
                 saved / "il2.html", saved / "il2_equations.md", saved / "il2/report.html"):
        if not (work / need).is_file():
            print(f"my_study: {need} was not written", file=sys.stderr)
            return 1
    print("my_study: ran top to bottom", flush=True)
    if gallery:
        os.environ.pop("PKTMODELS_SLOW", None)
        runpy.run_path(str(work / "gallery.py"), run_name="__main__")
        print("gallery: ran top to bottom (slow lines left out)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
