# Worked example (invented)

Everything in `examples/study_demo/` is invented: the protein, the site, the numbers, the network. It shows the files and the steps, not biology.

It needs a phoskintime with `phoskintime.study`, which is not released yet (GAPS). ptmweave 0.2.1 comes with the kit.

```bash
python examples/study_demo/example.py                      # 1. pack, emulated fetch, build, `study check`
GLIBC_TUNABLES=... python -c "from phoskintime import study; study.run(...)"    # 2. the fit: the command step 1 prints
python examples/study_demo/example.py register <the .pkt.zip of the run>        # 3. private registration
```

It writes under `work/example/` (gitignored), which is its own registry, so nothing reaches the real one.

| file | what it is |
|---|---|
| `series.csv` | the curated series, long format |
| `spec.toml` | the run spec: network, assumed drive, fit settings |
| `mechanism.toml` | the mechanism, format `phoskintime-mechanism/2` |
| `example.py` | the steps, through the same functions the CLI uses |

The network has a second kinase with no data and no drive: `build` prints that phoskintime leaves it out, and the run card lists it.

## What was run (2026-12-22, invented data, unreleased phoskintime 0.7.2, `develop` `e77ba1c`)

Build and `study check`; the fit (converged); private registration; `pkt-models verify` on the example registry.

## Old builder against study folder (invented data, 2026-12-22)

Same series, drive and seed; format-1 distributive file on 0.7.1 (`build --legacy`), format-2 on `develop` `08cc6ef`.

| | 0.7.1, `--legacy` | 0.7.2 study |
|---|---|---|
| starting state | `data` | `per_layer` |
| converged starts | 2 accepted | 4 accepted |
| objective (not comparable between versions) | 0.0062 | 0.0124 |
| phospho RMSE, 5 points | 0.052 | 0.079 |

The fitted rates differ by up to about tenfold on these five points. The two versions differ in starting state and priors, so this is not a test that one is right.

## Not run

The fit on the released phoskintime (there is none yet), a fit on a network from real databases (its build and `study check` were run, GAPS W-2), anything public, and any real study.

## Real runs

One study has been fitted by the owner with phoskintime 0.7.1 and registered privately (`private/models/`, not in git). It is a record of that run, not an example. No model is registered publicly.
