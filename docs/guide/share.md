# Share and reproduce a model

A fitted model is shared as a **model record**: one folder per registered run, published as one Zenodo record, which
anyone can simulate with phoskintime alone. The record never changes. A new fit is a new run, with a new run id, and so
a new record. The commands below need a registered run; the run ids and DOIs are placeholders.

## 1. Make the record

```bash
pkt-models release-model my_run_v1 --out work/records/my_run_v1
pkt-models verify-release my_run_v1 --record work/records/my_run_v1
```

`release-model` reads only what the registry keeps: the run card, the run spec, the mechanism and the bundle. It writes:

| file | what it is |
|---|---|
| `MODEL.toml` | what the record is: run, study, network, tools, level; checked against `schema/phoskintime-model-1.schema.json` |
| `model/model.xml`, `model/model.omex` | the fitted SBML, from the bundle; a COMBINE archive of it |
| `simulate.py`, `expected/` | simulates the model and compares it with the curves recorded at release, within `expected/tolerances.json` |
| `pyproject.toml`, `uv.lock` | phoskintime and every package it needs, at the versions the record was made with |
| `webapp/` | the model in the browser: model curves only |
| `RUN_CARD.json`, `run_spec.toml`, the mechanism | how the run was set up, with every hash |
| `README.md`, `CITATION.cff`, `FILES.sha256` | what it is, how to cite it, the hash of every file |

**With data or without.** The record holds the study's data (the run bundle with its licence, and the PEtab problem in
the archive) only when the run was registered public, the study's licence record still lets the data be
redistributed, and the bundle holds no edges of a network whose terms keep them in. Otherwise it holds no data: no
bundle, no measurements, no observed points. `MODEL.toml` says which level, and why. Fitted curves are not the
measured values, but they are derived from them: no record is published unless the licence record allows the values
(`redistribute_data` or `numeric_values_ok`, the owner's decision).

**The network goes by reference.** The record names the network's sources, licences and hashes, never its edges. The
SBML holds the reactions the fit used, so simulating needs no network.

Unfitted runs, and runs that stopped without converging, get no record.

## 2. Publish it

```bash
pkt-models zenodo draft my_run_v1 --sandbox --community my-test-community     # a test record
pkt-models zenodo publish my_run_v1 --sandbox
pkt-models zenodo draft my_run_v1 --community my-community                    # a draft on zenodo.org
pkt-models zenodo sync my_run_v1                                              # after the owner published it
```

The token comes from `$ZENODO_SANDBOX_TOKEN` or `$ZENODO_TOKEN`; it is sent to its own host only and never written
down. On zenodo.org the kit makes drafts only: you check the draft on its page and publish it there, then `sync`
records the DOI in `models/releases.json`. A test record goes to a sandbox community of its own. The community of
phoskintime-studies waits until the studies' index skips model records (`--studies-index-skips-models`).

## 3. Reproduce it

```bash
pkt-models reproduce 10.5281/zenodo.123456 --simulate               # a new venv from the record's uv.lock
pkt-models reproduce 10.5281/zenodo.123456 --simulate --fresh-cache # ... with an empty uv cache
pkt-models reproduce my_run_v1 --refit                              # fetch the study, build it again, print the fit
pkt-models reproduce my_run_v1 --compare runs/my_run_v1-refit/my_run_v1-refit.pkt.zip
```

`--simulate` downloads the record, checks its sha256 against the one its description names, makes the environment
from its `uv.lock`, runs `simulate.py --check` and says PASS or FAIL. In the record folder, without this kit:

```bash
uv run --locked python simulate.py --check
```

`--refit` never fits: it prepares the study folder and prints the command, and you run the fit. `--compare` gives the
size of the difference between the refit and the record. A refit differs by the optimiser's noise.

## 4. Watch it drift

```bash
pkt-models drift --json drift.json
```

`drift` simulates every published record with the latest phoskintime and everything it needs, against the curves
recorded with the pinned versions. A weekly workflow opens one issue per record that moved. Drift says the tools now
compute something else for the same model; it does not say which result is right. The record itself does not change.

A record that reproduces has not been validated by that: it computes what it computed before. What the model can and
cannot tell you is on [the next page](limits.md).
