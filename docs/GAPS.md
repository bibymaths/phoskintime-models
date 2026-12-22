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

Re-run on 2026-12-22 on invented data (and, for the network, real public ids) with phoskintime `develop` `08cc6ef` (version
0.7.2, not released) and ptmweave 0.2.1. Check again on the release before the pin moves. "Run" = run here; "read" = read in
its code or docs only.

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
| P-9 | A bundle records absolute paths. | **Still open for study runs.** With `portable_paths = true`, seven files of the bundle still name the study or run folder (`provenance/command.txt`, `config_resolved.yaml`, `console.log`, `metadata.json`, `study/config.toml`, `study/study.json`, `petab/v1/phoskintime_reference.json`). `register --public` refuses a bundle that names a home folder; fit a public run from outside one. | run |
| P-10 | A finished run writes every export by default. | **Still open**: the study template has no `exports` line. The kit writes `exports = "none"`, and then none were written. | run (none), read (default) |

### New findings

| id | finding | effect | proposal |
|---|---|---|---|
| P-11 | A study folder could not take KinOpt or TFOpt workbooks. | **Fixed** in phoskintime (`[study] kinopt`, `tfopt`, `kinopt_run_dir`). The kit does not offer them yet, and no check of the network hash of such a bundle was found. | read |
| P-12 | **Still open** (run). `phoskintime mechanism convert` fails on a format-1 mechanism without synthesis (`models/stat5_pulse.toml`): it adds a `synth` assignment that reads `{A}`, an undeclared group. | The kit's mechanism cannot be converted; specs that name it cannot be built with the new release. | Add `synth` only when the file declares a synthesis reaction. |
| P-13 | A study run records the mechanism's absolute path (`metadata.json` `study.config_set`), and the study template's README names the folder's absolute path. The bundle carries the folder. | Part of P-9. The kit overwrites the README. | Record paths relative to the study folder. |
| P-14 | `docs/ecosystem/CONTRACTS.md` was missing. | **Fixed**: the file is there, and the kit was checked against it. | read |
| P-15 | `study check` warns on every study without KinOpt and TFOpt workbooks, and once more for each kinase without data, calling it a "constant drive" although its edges are dropped. | A CI job that fails on any warning fails on every study without the workbooks. The kit's smoke study brings invented ones (`tools/study_smoke.py`). | No warning when no KinOpt or TFOpt input is declared; say "dropped". |
| P-16 | **A network stored by reference still has its edges in the bundle**: `provenance/inputs/00_kinase_net.csv`, `01_tf_net.csv`, and the lists of dropped edges in `provenance/metadata.json`. `docs/ecosystem/CONTRACTS.md` section 7 says the edge copies are left out. | A `no_redistribution` network cannot be published: `register --public` refuses, naming the files. | Leave the engine's edge inputs out of the bundle, and record dropped edges as counts or kinase ids. Say whether the fitted model's wiring (SBML, weight matrices) may be published. |
| P-17 | A study bundle with a network by reference was written with `bundle_schema` 1.3; CONTRACTS section 7 says study bundles are 1.6. | None in the kit, which accepts 1.2 to 1.6. | Write the documented version, or document the rule. |
| P-18 | `noise = "data"` asks an sd of every protein row, prescribed ones included (run). | A study with a prescribed drive or pool cannot use it; the kit invents no sd, so `build` fails with phoskintime's message. | Do not require an sd for prescribed or zero-weight rows. |
| P-19 | `study run --rebuild-network` hashes the whole `manifest.json`, which holds the time of the build (`created`). A rebuild of a real OmniPath network from the same cache gave identical tables and was refused (run). | A study with a network by reference cannot be rebuilt from its bundle. | Compare the tables and the manifest without `created`. |
| P-20 | The study's xlsx takes one `sd` per row, so per-time errors cannot be given in it (read). | `fetch` writes one pooled sd per series. | A per-time sd in the sheet, or a long-form sheet. |

## ptmweave 0.2.1

The kit pins the released 0.2.1 for `map` and `build`. Checked on 2026-12-22: `map` offline with an invented mapping table
(tests); `build --sources omnipath --min-evidence curated --expand upstream:1` against the public downloads of that day, for
one real site id with invented values, then the kit's `build` and `study check`.

| id | finding | effect |
|---|---|---|
| W-2 | The OmniPath network of that build is flagged `no_redistribution` (some terms do not allow it or are unknown). | phoskintime then requires it to be stored by reference, which `build` does. Publishing still waits for P-16. |
| W-3 | A network with upstream regulators holds many kinases (21 in that build). | phoskintime leaves out the ones with neither protein data nor a declared drive (18 with one drive declared); `build` prints them and the run card lists them. |
| W-4 | KinOpt and TFOpt bundles record no network, and their workbooks cannot. | The kit refuses every KinOpt/TFOpt input unless `--allow-network-mismatch` is given. It would accept a bundle whose `manifest.json` has `network.edges_sha256` equal to the sha256 of the study's `network/edges.*`: that field is this kit's proposal. |

The `kinase_library` source needs ptmlink, which is not on PyPI. It is in no example, and was not run.

## This kit

- A bundle records the hashes of its study folder but no study key. `register` compares the run id with the bundle, the study
  key with the fetched folder, the bundle's hashes with the study folder, and the folder's data and settings with what the run
  spec and the fetched folder give. It does not rebuild the network from the spec's sources.
- `fetch --records FILE` cannot tell whether the file came from ChronosPTM. The run card then says "records file stated to be
  ChronosPTM output".
- Bundle schema 1.7 and `data_drive_fallback = "latent"` are not on `develop` yet. The card would label a latent TF; neither was tested against phoskintime.
- The run specs in `runs/` were written for 0.7.1: they have no `[network]` and name a format-1 mechanism. `build` refuses
  them. Their registered runs are unchanged. A new run of such a study needs a new spec and a format-2 mechanism written by
  the owner (P-12).
