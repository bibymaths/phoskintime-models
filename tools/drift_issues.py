"""Open one issue (label `drift`) per model record that moved, from the rows of `pkt-models drift --json FILE`.

    python tools/drift_issues.py drift.json            # print what would be opened
    python tools/drift_issues.py drift.json --open     # open them with `gh issue create` (the drift workflow does)

A record that already has an open drift issue with the same title gets none. Needs `gh` and $GH_TOKEN for --open."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pktmodels.reproduce import issue_text  # noqa: E402

LABEL = "drift"


def plan(rows: list[dict], open_titles: set[str]) -> list[tuple[str, str]]:
    out = []
    for row in rows:
        if row.get("moved"):
            title, body = issue_text(row)
            if title not in open_titles:
                out.append((title, body))
    return out


def open_drift_titles() -> set[str]:
    r = subprocess.run(["gh", "issue", "list", "--label", LABEL, "--state", "open", "--limit", "500", "--json", "title"],
                       capture_output=True, text=True, check=True)
    return {i["title"] for i in json.loads(r.stdout)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("rows"); ap.add_argument("--open", action="store_true")
    a = ap.parse_args(argv)
    rows = json.loads(Path(a.rows).read_text())
    if a.open:                                   # gh issue create --label fails on a label the repository lacks
        subprocess.run(["gh", "label", "create", LABEL, "--force", "--color", "d4c5f9",
                        "--description", "a published model record moved with the latest tools"], check=True)
    todo = plan(rows, open_drift_titles() if a.open else set())
    for title, body in todo:
        if a.open:
            subprocess.run(["gh", "issue", "create", "--title", title, "--body", body, "--label", LABEL], check=True)
        print(f"{'opened' if a.open else 'would open'}: {title}")
    print(f"{sum(bool(r.get('moved')) for r in rows)} of {len(rows)} records moved; {len(todo)} new issue(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
