# Model records

How one registered model is published so that anyone can simulate it without ChronosPTM, phoskintime-studies or this
kit: **one Zenodo record per registered run** (the owner's decision of 2026-12-26, in [decisions](decisions.md); it
replaces the earlier plan of a repository per model). How to make one is in the guide:
[share and reproduce](guide/share.md). This page is the design. It is not legal advice.

## State

Built and tested with invented runs:
- `release-model` and `verify-release`;
- `zenodo draft`, `publish` and `sync`, against an in-memory Zenodo;
- `reproduce` and `drift`, including a new venv from a record's `uv.lock` with an empty uv cache.

Not done yet:
- **No record has been published,** not even on the sandbox. That needs a token (`tests/test_zenodo_live.py`).
- **No real study has been fitted,** so there is no real record.

## The record

Format `phoskintime-model/1`; `MODEL.toml` follows `schema/phoskintime-model-1.schema.json`.

```
<run id>/
  MODEL.toml           what the record is: run, study, network, tools, level and why, authors, related identifiers
  RUN_CARD.json        the registered card, byte for byte: hashes of bundle, run spec, mechanism, records or study version
  run_spec.toml, <mechanism>.toml
  model/model.xml      the fitted SBML (the bundle's provenance/model/model.xml)
  model/model.omex     COMBINE archive: the SBML and the README; the bundle's PEtab problem only with data
  bundle/<run>.pkt.zip only with data
  DATA_LICENSE.md      only with data
  simulate.py          `# %%` cells: simulate, compare with expected/, plot; `--check` prints a JSON report
  expected/            timecourse.csv at the run's times, tolerances.json (rtol 1e-5, atol 1e-8)
  pyproject.toml, uv.lock   phoskintime pinned as the kit runs it, every package pinned to the kit's lock
  webapp/              the static simulator: model curves only, never observed points
  README.md, CITATION.cff, FILES.sha256
```

On Zenodo the record is one file, `<run id>-model-v1.zip`, a deterministic zip of that folder. Its sha256 is in the
record's description, its keyword is `phoskintime-model`, and its licence is CC-BY-4.0 for the record's own files.

## Two levels, set by the licence

| | with data | without data |
|---|---|---|
| when | registered public, the licence record (read again at release) lets the data be redistributed, and the bundle holds no edges of a restricted network | everything else |
| bundle with its inputs | yes, under `DATA_LICENSE.md` | no |
| COMBINE archive | SBML, README, the PEtab problem with its measurements | SBML and README |
| web app | model curves | model curves |
| what a user can do | simulate, refit, compare with the data | simulate the fitted model; the data stay with the paper |

Both levels are model output derived from the data. Nothing is published unless the licence record allows the values
(`redistribute_data` or `numeric_values_ok`). A `non_commercial` network also needs `accepts_non_commercial_network`,
because the SBML holds the kinase-site reactions built from its edges. These keys are the owner's decisions. A model
fitted under an assumed drive, whose identifiability has not been assessed, looks more final in a public record than
it is, so its README says what was assumed.

## How the parts depend on each other

The dependencies run one way only:

- **Using the model** needs phoskintime alone (`uv run --locked python simulate.py`), or a browser for `webapp/`.
- **Reproducing the fit** needs this kit and the study: the card names the phoskintime-studies version with its DOI
  and sha256, or the ChronosPTM study key and the records' sha256. `pkt-models reproduce <DOI> --refit` prepares it.
- **The link is checked both ways.** `models/releases.json` records each record's host, DOI, state, the card's sha256,
  the sha256 of `FILES.sha256`, and the sha256 of the uploaded zip.
  - `pkt-models verify` checks every entry against the registered card.
  - `pkt-models verify-release <run id> --record DIR --archive ZIP` compares register, record and card.
  - A downloaded record is checked on its own: its files, its schema, its card, and that a record without data holds
    none.

Test records of sandbox.zenodo.org are registered in `models/releases.sandbox.json`, which is not in git.

## Publishing

- **The kit never publishes on zenodo.org.** `zenodo draft` makes the draft, and the owner publishes it on its page.
  `zenodo sync` then records the DOI.
- **On sandbox.zenodo.org, test records may be published** (`zenodo publish --sandbox`).
- **The community** is given each time (`--community`, or `$PKTMODELS_ZENODO_COMMUNITY`, or `--no-community`). The
  owner chose the studies' community, but the studies' index cannot hold model records yet ([GAPS](GAPS.md) P-29). So
  the kit refuses that community on zenodo.org until `--studies-index-skips-models` says the index has been fixed.

## Drift

A record does not change, but the tools do. `pkt-models drift` simulates every published record with the latest
phoskintime and everything it needs, and compares the result with the curves recorded at release. The weekly workflow
`.github/workflows/drift.yml` opens one issue per record that moved (label `drift`). Drift says the tools now compute
something else; it does not say which result is right.

## What is still missing

| repository | what |
|---|---|
| phoskintime-models | the first real record: a study fitted by the owner, registered, released, drafted, published by the owner |
| phoskintime-studies | P-29: its index should skip records that are not study versions, so model records can share its community |
| phoskintime | the full standards export (SED-ML, equations) from a bundle without its run folder; today it needs the run folder, which the registry does not keep |
| phoskintime-vis | optional: open a bundle from a URL, so that a record with data can link "view this run" |
