"""Simulate this model record's fitted model and compare it with the curves recorded when it was released.

Needs phoskintime only (pinned in uv.lock), not phoskintime-models. From this folder:

    uv run --locked python simulate.py            # simulate, compare, plot
    uv run --locked python simulate.py --check    # simulate and compare only; exit 1 if the curves moved

The last line printed is the comparison as JSON (pkt-models reproduce reads it). The cells (# %%) run one by one in
an IDE. The integration is phoskintime's (api.simulate, preset "timecourse"); nothing here integrates.
"""
# %% load the model and the recorded curves
import json
import sys
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
from phoskintime.networkmodel.run import api

HERE = Path(__file__).resolve().parent
MODEL = HERE / "model" / "model.xml"
expected = pd.read_csv(HERE / "expected" / "timecourse.csv")
tolerance = json.loads((HERE / "expected" / "tolerances.json").read_text())
times = sorted(float(t) for t in expected["time"].unique())

# %% simulate with the tools installed here
now = api.simulate(MODEL, preset="timecourse", times=times).trajectories[["scenario", "time", "variable", "value"]]

# %% compare with the recorded curves
keys = ["scenario", "time", "variable"]
both = expected[keys + ["value"]].merge(now, on=keys, how="outer", suffixes=("_expected", "_now"), indicator=True)
only = both[both["_merge"] != "both"]
paired = both[both["_merge"] == "both"]
close = np.isclose(paired["value_now"], paired["value_expected"], rtol=tolerance["rtol"], atol=tolerance["atol"])
report = {
    "ok": bool(len(only) == 0 and bool(close.all())),
    "rows": int(len(paired)),
    "rows_differing": int((~close).sum()),
    "rows_only_in_one": int(len(only)),
    "max_abs_difference": float(np.max(np.abs(paired["value_now"] - paired["value_expected"]))) if len(paired) else 0.0,
    "rtol": tolerance["rtol"],
    "atol": tolerance["atol"],
    "phoskintime": version("phoskintime"),
    "recorded_with": tolerance.get("recorded_with"),
}

# %% plot the recorded and the new curves
if "--check" not in sys.argv:
    import matplotlib.pyplot as plt

    names = sorted(now["variable"].unique())
    fig, axes = plt.subplots(len(names), 1, figsize=(6, 2.2 * len(names)), squeeze=False)
    for ax, name in zip(axes[:, 0], names):
        rec, new = expected[expected["variable"] == name], now[now["variable"] == name]
        ax.plot(rec["time"], rec["value"], "o", label="recorded")
        ax.plot(new["time"], new["value"], "-", label=f"phoskintime {report['phoskintime']}")
        ax.set_title(name, fontsize=9)
        ax.set_xlabel("time (min)")
    axes[0, 0].legend(fontsize=8)
    fig.tight_layout()
    plt.show()

# %% the result
print(json.dumps(report))
if __name__ == "__main__" and "--check" in sys.argv:
    sys.exit(0 if report["ok"] else 1)
