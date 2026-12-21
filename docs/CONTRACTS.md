# Contracts (the points where the repos must agree)

ChronosPTM side: API 1.1 (chronosptm `da033c8` or later; `/health` reports `api_version`). Its own page on what this kit
reads is `docs/fetch_contract.md` in the chronosptm repository.

| item | ChronosPTM | PhosKinTime (`phoskintime.study`) | rule in this kit |
|---|---|---|---|
| study id | `author_year` folder, `studies.name`, `key` (1.1); records carry `study_id`, `study_key` | run `study_key` | **same string**; one pack folder per measured series; records of another study are refused |
| site | `uniprot_id`, `residue` `"S473"`, `modification_type` | ptmweave's canonical id `UNIPROTACC-RES-POS-PTM` | the join key everywhere, from `ptmweave map`, with `protein`, `gene`, `residue`, `position`, `ptm` beside it; never joined on gene names; unmapped records are counted and listed |
| time | `time_value` + `time_unit`: seconds, minutes, hours or days | columns named by the time, `time_unit` in the `meta` sheet (s, min, h) | the records' unit must be the pack's; days become hours; no positional columns, no default grid |
| value | `log2fc` vs the minimum time; baseline column dropped; `baseline_time` (1.1) | `value_type` in the `meta` sheet | written as served (`log2_fc`), with the baseline observation 0 added at the pack's `baseline_time` |
| missing and imputed | imputed rows flagged `is_imputed` unless the pack says `"impute": false` | a blank cell is no observation | imputed points are left blank and counted; a missing value is never invented |
| duplicates | | one value per site, condition, replicate, time | a second value is refused; none is picked |
| errors | `error`, `error_type`, `n` per value, original scale (1.1) | no column in the study folder | kept in `errors.csv`, counted in `data_ref`, not used by the fit |
| conditions | `conditions` of the study, `condition_id` per record (1.1) | `condition` column and `conditions` sheet | every drive must cover every condition |
| network | none | `ptmweave-network/1` with licences and sha256 in its manifest | the only network format; public registration follows its `non_commercial` and `no_redistribution` flags (LICENSING) |
| licence mode | `CHRONOSPTM_MODE`; `redistribute` per study (1.1) | none | `fetch` records `api_mode`; the pack's `redistribute` must equal the stored one |
| non-PTM readouts | `ptm_targets` required | layers `mrna`, `protein`, `phospho` | total-protein series are not stored in ChronosPTM until it has a non-PTM readout type |
| prescribed inputs | not data | rows of the `protein` sheet and `prescribed = "protein:..."` | declared in the run spec, copied to the run card; never uploaded as data |
| measured drive | a study of its own | a drive row | `[prescribed.drive] kind = "measured"` names its study key and site id; no interpolation; its licence counts as well |
| strict inputs | | unknown keys and columns are errors | the kit refuses unknown keys in the run spec tables it reads |
| provenance | none (G1) | bundle `manifest.study`, `manifest.producer`, `provenance/` | run card ties bundle, records, spec, mechanism, study files and network sha256 |

Reconstruction caveat: log2 of a ratio of medians is not invertible to a *raw* value; the round trip returns the same FC, not the original MFI. The pack's `curation/source_long.csv` keeps the originals.

| item | ChronosPTM | kit | rule |
|---|---|---|---|
| licence | none (proposed: `license`, `redistribute` in study metadata) | run card `licence` block | `licences/<key>.toml`; gates `export-public` and `register --public`; the attribution goes on the card and into `DATA_LICENSE.md` |
