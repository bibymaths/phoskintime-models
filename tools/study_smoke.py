"""CI: `phoskintime study init -> map -> check` on an empty study filled with invented data; any warning fails.

Skips, saying so, when the installed phoskintime has no study folders (0.7.1)."""
import importlib.util, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    from pktmodels import pkt
    if not pkt.has_study():
        print("study smoke test: SKIPPED, the installed phoskintime has no study folders")
        return 0
    spec = importlib.util.spec_from_file_location("study_demo", ROOT / "examples" / "study_demo" / "example.py")
    example = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(example)
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work) / "s"
        lib = pkt.study()
        example.smoke_study(lib, folder)
        report = lib.check(folder)
    problems = report["validation"]["errors"] + report["validation"]["warnings"]
    print("\n".join(["study smoke test:", *(problems or ["no errors, no warnings"])]))
    return 0 if report["ok"] and not problems else 1


if __name__ == "__main__":
    sys.exit(main())
