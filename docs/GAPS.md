# Gaps

Proposals only: this kit never changes the other repositories. Numbers in examples are invented.

## chronosptm

The audited list is `KNOWN_ISSUES.md` in the chronosptm repository (ids C-01 to C-21). API 1.1 (its commit `da033c8`)
answers the kit's requests: a public mode that serves values only where `redistribute` is true (C-21), the baseline time
and time unit stored and returned (C-09, C-11), `"impute": false` (C-10), errors and counts per value, conditions
(C-13 in part), and `study_id`, `study_key` in every record with `/visualize?key=`. Effect on this kit, and what stays open:

| kit rule | ChronosPTM |
|---|---|
| refuse imputed rows; `pack` writes `"impute": false` | C-10 fixed in 1.1; a study stored before 1.1 was imputed (`impute: true`) |
| the pack's `baseline_time` and `time_unit` must equal ChronosPTM's | C-09, C-11 fixed in 1.1 |
| provenance and licence compared with the pack's `metadata.json` before any record is read | C-12: units of the readout, data origin and uncertainty still only in the stored metadata |
| non-PTM series stay out of chronosptm | C-13: conditions added in 1.1; total protein still has no place |
| errors kept beside the data (`errors.csv`), not used by the fit | the baseline's own error is not stored (its values are not) |
| a study with conditions is built; the run spec gives a drive per condition where it differs | none |

Run by this kit: the fetch against a fake API 1.1 server (`tests/test_fetch_api.py`, `tests/test_chronos_v11.py`), and,
against a chronosptm checkout at `da033c8` with invented data on SQLite, its real `ingest.py`, ETL, `/health`, `/studies`
and `/visualize` (`tests/test_chronos_live.py`, `tests/test_etl_parity.py`; optional, skipped in CI). Not run by this kit:
PostgreSQL, docker, the 1.1 migration, public mode on a real server, the frontend.

## phoskintime: P-1 to P-10 against the next release

Re-run on 2026-12-22 on invented data with phoskintime `develop` `c4f89ef` **plus uncommitted changes** (version 0.7.2, not
released). Check each again on the release before the pin moves. "Run" = run here; "read" = read in its code or docs only.

| id | finding on 0.7.1 | status | how checked |
|---|---|---|---|
| P-1 | With `initial_condition_policy = "data"` the phosphorylated fraction at t = 0 is `max_pho_frac` (0.3), so a one-site model fold change cannot exceed about 3.3. | **Still open** for the kit's layout. The new default `per_layer` splits the protein by the phospho data at t = 0 when both are there, and the start was again P0 0.7, Y_10 0.3. `max_pho_frac` can be set through `[config.networkmodel]`; `[fit] initial_condition_policy = "model_defaults"` still works. Either start is an assumption. | run |
| P-2 | The kinase drive has no time grid of its own. | **Changed.** A mechanism can declare `[[inputs]] kinase_drive` with its own grid. There is one such input per mechanism and it does not differ per condition, so the kit keeps writing drives into the protein sheet (`grid_min` stays). `build` refuses a spec drive together with a mechanism drive input. | read |
| P-3 | A blank value in the drive became 1 while validation said ok. | **Fixed.** `study check` fails with `kinase_value_missing`. Test: `test_a_blank_drive_value_fails_study_check`. | run |
| P-4 | The drive is a PCHIP curve through its knots. | **Changed.** `[[inputs]] kind = "expr"` gives the exact expression, with the limits of P-2. The kit's scenario tests still bound the PCHIP within 0.01. | read |
| P-5 | The runner started in the package's folder, so relative paths were not found. | **Fixed** for study runs: a relative study folder and output folder ran. The kit no longer asks for an absolute `--out`. | run |
| P-6 | `producer.git_commit` was the HEAD of the surrounding repository. | **Fixed**: null, with a `code_fingerprint`. | run |
| P-7 | `cannot allocate memory in static TLS block`. | **Still open.** The printed fit command sets `GLIBC_TUNABLES`. | run |
| P-8 | A script piped through stdin fails. | **Still open**: `study check` then returns `ok = False` with "Connection reset by peer". | run |
| P-9 | A bundle records absolute paths. | **Still open for study runs.** With `portable_paths = true`, `provenance/study/config.toml` and `provenance/study/study.json` in the bundle still name the study and run folders. `register --public` refuses such a bundle; a public run must be fitted from a folder outside any home folder. | run |
| P-10 | A finished run writes every export by default. | **Still open**: the study template has no `exports` line. The kit writes `exports = "none"`, and then none were written. | run (none), read (default) |

### New findings

| id | finding | effect | proposal |
|---|---|---|---|
| P-11 | A study folder cannot take KinOpt or TFOpt workbooks: it sets `kinopt` and `tfopt` to "" and only `kinopt_run_dir` can be set. | The kit cannot offer them as inputs named in the run spec, and refuses them in `[config.networkmodel]`. | `[study] kinopt = "..."`, `tfopt = "..."`, relative to the folder, copied into the bundle. |
| P-12 | `phoskintime mechanism convert` fails on a format-1 mechanism without synthesis (`models/stat5_pulse.toml`): it adds a `synth` assignment that reads `{A}`, an undeclared group. | The kit's mechanism cannot be converted; specs that name it cannot be built with the new release. | Add `synth` only when the file declares a synthesis reaction. |
| P-13 | A study run records the mechanism's absolute path (`metadata.json` `study.config_set`), and the study template's README names the folder's absolute path. The bundle carries the folder. | Part of P-9. The kit overwrites the README. | Record paths relative to the study folder. |
| P-14 | `docs/ecosystem/CONTRACTS.md` was not found (GitHub, or the working copy). | The kit follows the contract text it was given, `common/bundle/contract/` and `docs/Documentation/study.md`. | Add the file, or name the right one. |
| P-15 | `study check` warns three times on every study without KinOpt and TFOpt workbooks (two "result file not found: ''", one `edge_without_alpha`). | A CI job that fails on any warning fails on every such study. The kit's test allows these three only. | No warning when the study declares no KinOpt or TFOpt input. |

## ptmweave 0.2.1

The kit pins the released 0.2.1 for `map` and `build`. Checked on 2026-12-22: `map` offline with an invented mapping table
(tests); `build --sources omnipath --min-evidence curated --expand upstream:1` against the public downloads of that day, for
one real site id with invented values, then the kit's `build` and `study check`.

| id | finding | effect |
|---|---|---|
| W-2 | The OmniPath network of that build is flagged `no_redistribution` (some terms do not allow it or are unknown). | `register --public` refuses such a study unless its licence record says `accepts_no_redistribution_network = true`: the owner's decision. |
| W-3 | A network with upstream regulators holds many kinases (21 in that build), and phoskintime refuses a kinase with neither protein data nor a declared input. | Each needs a drive in the run spec or protein data; `fetch` reads PTM sites only. The kit assumes no drive on its own. |

The `kinase_library` source needs ptmlink, which is not on PyPI. It is in no example, and was not run.

## This kit

- A bundle records the hashes of its study folder but no study key. `register` compares the run id with the bundle, the study
  key with the fetched folder, the bundle's hashes with the study folder, and the folder's data and settings with what the run
  spec and the fetched folder give. It does not rebuild the network from the spec's sources.
- `fetch --records FILE` cannot tell whether the file came from ChronosPTM. The run card then says "records file stated to be
  ChronosPTM output".
- KinOpt and TFOpt inputs are not offered (P-11).
- The run specs in `runs/` were written for 0.7.1: they have no `[network]` and name a format-1 mechanism. `build` refuses
  them. Their registered runs are unchanged. A new run of such a study needs a new spec and a format-2 mechanism written by
  the owner (P-12).
