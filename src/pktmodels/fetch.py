"""ChronosPTM records -> the data of a PhosKinTime study folder (phoskintime.study). Every conversion is here and tested;
the rules are in docs/CONTRACTS.md.

Written per fetch: `data.xlsx` (sheet `phospho`, one row per site and condition, one column per time, named by the time;
sheet `meta` declaring time_unit and value_type; sheet `conditions` when the records name conditions) and `long.csv`, the
same observations as the long table ptmcurve reads."""
from __future__ import annotations
import re
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
from .util import sha256_json

RES = re.compile(r"^([A-Z])(\d+)$")
# ChronosPTM's time units (API 1.1) -> (the study folder's unit, factor). A study folder knows s, min and h: days become hours.
STUDY_TIME = {"seconds": ("s", 1.0), "minutes": ("min", 1.0), "hours": ("h", 1.0), "days": ("h", 24.0)}
MINUTES_PER_UNIT = {"s": 1 / 60, "min": 1.0, "h": 60.0}
VALUE_TYPE = "log2_fc"      # what ChronosPTM serves: log2 of the value over the value at the baseline time
CONDITION_COLUMNS = {"condition_id": "condition", "stimulus": "stimulus", "perturbation": "perturbation", "dose": "dose",
                     "description": "description"}       # ChronosPTM condition field -> study conditions sheet column
ID_COLUMNS = ["protein", "gene", "residue", "position", "ptm", "ptm_id"]
SOURCE_REAL = "chronosptm"
SOURCE_EMULATED = "emulated-chronosptm-etl"
EMULATION_NOTE = "Records emulated by pktmodels.chronos.emulate_etl; NOT served by ChronosPTM"


def is_emulated(data_ref: dict) -> bool:
    """Also recognises data_ref files written before the `emulated` field existed (they only say so in `via`)."""
    return bool(data_ref.get("emulated")) or any(str(data_ref.get(k) or "").startswith("emulated") for k in ("source", "via"))


def time_label(t: float) -> str:
    """A time as a column name: 0, 0.25, 4, 960."""
    return f"{round(float(t), 6):g}"


def _all_or_none(records: list[dict], field: str) -> bool:
    named = {r.get(field) is not None for r in records}
    if named == {True, False}:
        raise ValueError(f"some records name a {field.removesuffix('_id')} and others do not")
    return named == {True}


def _site_ids(records: list[dict], mapper) -> dict[tuple, dict]:
    """{(uniprot, residue, ptm): mapper row}. The ids come from ptmweave.map; nothing is guessed from gene names."""
    keys = sorted({(str(r.get("uniprot_id") or ""), str(r["residue"]), str(r["modification_type"])) for r in records})
    ask = []
    for acc, res, ptm in keys:
        m = RES.match(res)
        ask.append({"uniprot": acc, "residue": m.group(1) if m else res, "position": m.group(2) if m else "", "ptm": ptm})
    got = mapper(pd.DataFrame(ask))
    if len(got) != len(keys):
        raise ValueError(f"the id mapping returned {len(got)} rows for {len(keys)} sites")
    return dict(zip(keys, got.to_dict("records")))


def to_study(records: list[dict], baseline_time: float, *, mapper, time_unit="hours", emulated=False):
    """Returns (observations, data_ref). `observations` is a long table: ptm_id, protein, gene, residue, position, ptm,
    condition, replicate, time (in data_ref['study_time_unit']) and value (log2 fold change).

    - baseline_time and time_unit are the pack's. Every record must have that unit and, where given, that baseline_time.
    - ids are canonical ptmweave ids from `mapper` (a DataFrame uniprot, residue, position, ptm -> ptmweave.map's result).
      Records of a site that does not map are left out, counted and listed in data_ref; none is guessed.
    - ChronosPTM drops the baseline column, so a baseline observation (log2 fold change 0) is added per series.
    - imputed points are left out: PhosKinTime fits observations. They are counted.
    - a second value for one site, condition, replicate and time is refused.
    - emulated=True (records from chronos.emulate_etl) is written to data_ref: such records are not ChronosPTM output."""
    if not records:
        raise ValueError("no records")
    if time_unit not in STUDY_TIME:
        raise ValueError(f"time_unit {time_unit!r} of the pack: one of {list(STUDY_TIME)}")
    units = {r["time_unit"] for r in records}
    if units != {time_unit}:
        raise ValueError(f"time_unit {sorted(map(str, units))} in the records, {time_unit!r} in the pack")
    if bad := sorted({r["baseline_time"] for r in records if r.get("baseline_time") is not None} - {float(baseline_time)}):
        raise ValueError(f"baseline_time {bad} in the records, {baseline_time} in the pack")
    conditions, replicates = _all_or_none(records, "condition_id"), _all_or_none(records, "replicate")
    unit, factor = STUDY_TIME[time_unit]
    ids = _site_ids(records, mapper)
    rows, unmapped, n_imputed = [], {}, 0
    for r in records:
        found = ids[(str(r.get("uniprot_id") or ""), str(r["residue"]), str(r["modification_type"]))]
        if found["status"] != "ok":
            unmapped.setdefault((str(r.get("uniprot_id") or ""), str(r["gene_name"]), str(r["residue"])),
                                [f"{found['status']}: {found['reason']}", 0])[1] += 1
            continue
        if r["is_imputed"]:
            n_imputed += 1
            continue
        ptm_id = str(found["id"])
        protein, residue, position, ptm = ptm_id.split("-")
        rows.append({"ptm_id": ptm_id, "protein": protein, "gene": str(r["gene_name"]), "residue": residue,
                     "position": int(position), "ptm": ptm, "condition": str(r["condition_id"]) if conditions else "",
                     "replicate": str(r["replicate"]) if replicates else "",
                     "time": round(float(r["time_value"]) * factor, 6), "value": float(r["log2fc"]),
                     "sigma": np.nan if r.get("sigma") is None else float(r["sigma"])})
    n_unmapped = sum(v[1] for v in unmapped.values())
    if not rows:
        raise ValueError(f"no observation left: {n_unmapped} of sites that do not map, {n_imputed} imputed")
    obs = pd.DataFrame(rows)
    series = ["ptm_id", "condition", "replicate"]
    if (dup := obs.duplicated([*series, "time"], keep=False)).any():
        first = obs.loc[dup].iloc[0]
        raise ValueError(f"{int(dup.sum())} records share a site, condition, replicate and time (e.g. {first.ptm_id} at "
                         f"{first.time:g} {unit}); one value is expected, none is picked")
    t0 = round(float(baseline_time) * factor, 6)
    if (obs.time == t0).any():
        raise ValueError("the records already have a value at the baseline time, which ChronosPTM drops; refusing to add one")
    base = obs.drop_duplicates(series).assign(time=t0, value=0.0)
    sd = series_sd(obs, series)
    obs = pd.concat([base, obs], ignore_index=True).sort_values([*series, "time"], ignore_index=True)
    if sd is not None:
        obs = obs.merge(sd.rename("sd").reset_index(), on=series, how="left")
    obs = obs.drop(columns="sigma")
    times = sorted(obs.time.unique())
    have = obs.groupby(series).time.nunique()
    with_error = [r for r in records if r.get("error") is not None]
    data_ref = {"source": SOURCE_EMULATED if emulated else SOURCE_REAL, "emulated": bool(emulated),
                "records_sha256": sha256_json(sorted(records, key=lambda r: (str(r.get("condition_id")), r["protein_ptm"], r["time_value"]))),
                "n_records": len(records), "n_sites": int(obs.ptm_id.nunique()),
                "n_imputed_left_out": n_imputed, "n_unmapped_records": n_unmapped,
                "unmapped": [{"uniprot": a, "gene": g, "residue": s, "reason": why, "records": n}
                             for (a, g, s), (why, n) in sorted(unmapped.items())],
                "n_blank_cells": int(len(have) * len(times) - have.sum()),
                "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "time_unit": time_unit, "study_time_unit": unit, "baseline_time": float(baseline_time),
                "value_type": VALUE_TYPE, "times": times,
                "conditions": sorted(obs.condition.unique()) if conditions else [],
                "replicates": sorted(obs.replicate.unique()) if replicates else [],
                "errors": {"n_values": len(with_error), "error_type": sorted({r.get("error_type") for r in with_error}),
                           "n_given": sum(r.get("n") is not None for r in records),
                           "used_in_fit": False,        # original scale: kept in errors.csv
                           "sd": None if sd is None else SD_NOTE}}
    if emulated:
        data_ref["note"] = EMULATION_NOTE
    return obs, data_ref


SD_NOTE = ("one per series: root mean square of ChronosPTM's sigma (SD of the log2 value) over its time points; used only "
           "with noise = \"data\"")


def series_sd(obs: pd.DataFrame, series: list[str]) -> pd.Series | None:
    """The study sheet holds one sd per row, not one per time. None unless every observation has a positive sigma: no error
    is filled in for a series that lacks one."""
    if not (obs.sigma > 0).all():
        return None
    return obs.groupby(series).sigma.apply(lambda s: float(np.sqrt(np.mean(s**2))))


def sheet(obs: pd.DataFrame) -> pd.DataFrame:
    """The `phospho` sheet of data.xlsx: id columns, then one column per time named by its value. A missing value is blank."""
    keys = [*ID_COLUMNS, *(c for c in ("condition", "replicate") if obs[c].ne("").any()), *(c for c in ("sd",) if c in obs)]
    wide = obs.pivot(index=keys, columns="time", values="value").sort_index(axis=1)
    wide.columns = [time_label(t) for t in wide.columns]
    return wide.reset_index()


def long_table(obs: pd.DataFrame) -> pd.DataFrame:
    """ptmcurve's long table: site_id, condition, replicate, time, value. Imputed points are absent (missing), the baseline
    observation is kept. Time unit and value type are given to `ptmcurve smooth` on its command line."""
    out = obs.rename(columns={"ptm_id": "site_id"})[["site_id", "condition", "replicate", "time", "value"]].copy()
    out["condition"] = out.condition.replace("", "default")
    out["replicate"] = out.replicate.replace("", "1")
    return out


def write_fetched(out, obs: pd.DataFrame, data_ref: dict, conditions: pd.DataFrame | None = None) -> Path:
    """data.xlsx and long.csv of a fetch."""
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    meta = pd.DataFrame([{"sheet": "phospho", "time_unit": data_ref["study_time_unit"], "value_type": data_ref["value_type"],
                          "baseline": ""}])
    with pd.ExcelWriter(out / "data.xlsx") as xw:
        sheet(obs).to_excel(xw, sheet_name="phospho", index=False)
        meta.to_excel(xw, sheet_name="meta", index=False)
        if conditions is not None:
            conditions.to_excel(xw, sheet_name="conditions", index=False)
    long_table(obs).to_csv(out / "long.csv", index=False)
    return out / "data.xlsx"


def read_sheets(path) -> dict[str, pd.DataFrame]:
    """Every sheet of a data.xlsx."""
    return {name: df for name, df in pd.read_excel(path, sheet_name=None).items()}


def errors_table(records: list[dict], time_unit="hours") -> pd.DataFrame | None:
    """Error and count per value as ChronosPTM serves them (original units, not fold change); None if none is given.

    Kept beside the fit inputs; the study folder has no column for them."""
    factor = STUDY_TIME[time_unit][1] * MINUTES_PER_UNIT[STUDY_TIME[time_unit][0]]
    rows = [{"uniprot": r.get("uniprot_id"), "gene": r["gene_name"], "residue": r["residue"],
             **({"condition": r["condition_id"]} if r.get("condition_id") is not None else {}),
             "time_min": round(float(r["time_value"]) * factor, 6),
             "error": r.get("error"), "error_type": r.get("error_type"), "n": r.get("n")}
            for r in records if r.get("error") is not None or r.get("n") is not None]
    return pd.DataFrame(rows).sort_values([c for c in ("uniprot", "residue", "condition", "time_min") if c in rows[0]],
                                          ignore_index=True) if rows else None


def conditions_table(study_conditions: list[dict]) -> pd.DataFrame | None:
    """ChronosPTM's study conditions as the study folder's conditions sheet; None without conditions."""
    if not study_conditions:
        return None
    return pd.DataFrame([{CONDITION_COLUMNS[k]: c.get(k) for k in CONDITION_COLUMNS} for c in study_conditions])
