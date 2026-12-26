# Decisions

What was decided while the kit learned to take studies from phoskintime-studies and to publish models as Zenodo
records, with the date and the reason. **Made** means decided while building, and the owner may change it. **Owner**
means it waits for the owner and nothing depends on it yet. None of this is legal advice.

## 2026-12-26: Phase 0, the inventory

**Made.** `docs/inventory.md` lists what the kit offers at 0.2.0 (`fffc58a`): the command line, the Python API, the run
spec, the run card with the index and `data_ref.json`, and the files the kit writes. `tools/check_inventory.py` compares
it with the code; `tests/test_inventory.py` runs it with the tests. Reason: the brief says that nothing the kit does today
may be lost, and a list that a test reads is the only way to show that. Behaviour behind the surface (the refusals, the
licence gate, the public-safety and release checks) stays held by the existing tests. Additions are listed with
`--write`. A removal fails unless the block "Agreed removals" names it with the date and where the owner agreed.

## 2026-12-26: Phase 1, a study version as the data of a run

**Made.**

- **A version is named exactly** (`Russier2025@v1`). The studies repository's `tools/fetch.py` also takes a bare id for
  the latest version. The kit refuses that: a run names the data it was fitted to, and "the latest" changes.
- **The resolution is copied, not imported** (`src/pktmodels/studies.py`), from the studies' `tools/fetch.py`:
  - the index format and host are checked (`zenodo.org` or `sandbox.zenodo.org`);
  - the DOI's record must serve the file the index names, from the index's host;
  - only https is read;
  - the sha256 and md5 must be the index's, or nothing is kept.

  Two things are added:
  - unpacking refuses any entry outside `<id>/`, an absolute or `..` path, or a link, before anything is written;
  - `study.toml` must name the id, version and format the index gives.
- **The default index** is `https://raw.githubusercontent.com/bibymaths/phoskintime-studies/main/index.json`. It can be
  changed with `--index` or `$PKTMODELS_STUDY_INDEX`. *No index has been published yet, so this URL is where the kit will
  look, not a file that exists. The owner should confirm it once the studies repository publishes its index.*
- **The cache** is `$PKTMODELS_CACHE`, else `~/.cache/pktmodels`, with `studies/<host>/<id>/<version>/<file>` and
  `index.<host>.json` under it.
- **Ids are the workbook's own.** A phospho row takes its `ptm_id`. A protein or mRNA row takes its accession, which is how
  phoskintime reads a study folder without an id table. The kit checks that the rows phoskintime would send to
  `ptmweave map` (`phoskintime.study.folder.entities`) are the ones it lists; otherwise the fetch is refused. No
  value, unit, value type or site name is changed. `data.xlsx` in the fetched folder is the bundle's file, byte for
  byte.
- **`[prescribed]` and `--drive` are refused with `[run] study`** for now. Reason: a study version's data are used as
  published. Prescribed inputs live in the run spec (rule 4), and mixing them into a published workbook needs its own
  design. Ask for it if a study needs it.
- **`build` copies the bundle's study folder whole**, then writes the run's settings (`[fit]`, `[config.<table>]`) over
  the bundle's `config.toml`. The bundle's own files (`study.toml`, `README.md`, `curate.py`, `FILES.tsv`,
  `rows_provenance.csv`, `left_out.csv`) stay in the study folder, so the run's bundle records their hashes. The bundle's
  `mechanism.toml` and `network/` are used unless the run spec gives `[model] mechanism` or `[network]`.
  `pkt_build.json`, and from it the run card's `study_source`, say which was used.
- **A published deviation stays** (`study.toml [[deviations]]`, already applied in the bundle's `config.toml`), unless
  the run spec states that key itself in `[fit]` or `[config.<table>]`. The kit's own defaults never overwrite one:
  `lambda_*` from the measured layers, seed 42, 4 starts. Reason: Tsirvouli2026 publishes `lambda_protein = 0`,
  because its protein sheet is empty, and a default must not undo a choice the study recorded with a reason. The
  record lists the deviations kept and those the run spec overrode, and `register` checks the folder by the same rule.
- **The run card has a new top-level `study_source`:** source, version, DOI, bundle sha256, index, and which config,
  mechanism and network were used. A ChronosPTM run's card has it too, holding the source and study key. It is an
  addition: no field was removed or renamed, and `card_version` stays 4. `data_changes` (card and `DATA_LICENSE.md`)
  now depends on the source. A study version's text says that the values are the published ones and points to the
  bundle's `[[derived]]` and `left_out.csv`.
- **Public registration** of a run from a study version needs a study read through the published zenodo.org index: not a
  local index, not the sandbox. The licence gate applies as before.
- **The licence record** `licences/<id>.toml` is drafted by `fetch --study` from the bundle's `study.toml` and the
  network manifest, and only when no record exists. `numeric_values_ok` and `redistribute_data` are left out, with a
  comment saying they are the owner's decision. Until both are set the record does not load (`licence.load` refuses).
  A private registration then records the licence as "unknown", as it does for any study without a record, and nothing
  is registered public.
- **`pytest -m live`** runs the tests that talk to a real server. They are deselected by default, so CI and `pytest`
  never touch the network.

## 2026-12-26: the owner's answers for Phases 2 to 4

**Owner** (in the session, 2026-12-26: "confirm record per run, studies community, network by reference, keep
unfitted rule").

1. **One Zenodo record per registered run.** It replaces a repository per model, and `docs/MODEL_REPOS.md` is rewritten
   to match. Each record holds one `phoskintime-model/1` folder and is immutable, as the registered run is.
2. **The model records go to the studies' community.** *Condition found while building:* phoskintime-studies'
   `tools/index.py build` lists every record of its community and stops the whole build on any record that does not hold
   exactly one `<Id>-v<n>.zip` study bundle ("record N: ValueError: 0 bundle files"). A model record in that community
   therefore stops the studies' index from being built. The kit does not change that repository. Until its index
   skips records that are not study versions (proposal: `docs/GAPS.md` P-29), `pkt-models zenodo draft` takes the
   community from `--community` or `$PKTMODELS_ZENODO_COMMUNITY` and has no default. It refuses the studies'
   community on zenodo.org unless `--studies-index-skips-models` says the index has been fixed. A test record on the
   sandbox goes to a sandbox community of its own, as the studies' own test records do (their `docs/publishing.md`).
3. **A network with Kinase Library edges (CC BY-NC-SA 3.0), and any `non_commercial` or `no_redistribution` network,
   goes by reference.** The record holds the network's manifest, the files' sha256 and the command that builds it
   again, never its edges. The record's own licence stays open. `simulate.py` uses the SBML, which holds the fitted
   model, so simulating needs no network.
4. **Unfitted runs get no record.** The rule and the code stay: `release-model` refuses an unfitted run (one that
   `register --unfitted` placed under `unfitted/`).

## 2026-12-26: Phase 2, the model record

**Made.**

- **`pkt-models release-model <run id> --out DIR`** writes the record, format `phoskintime-model/1`
  (`schema/phoskintime-model-1.schema.json`), from what the registry keeps: the card, the run spec, the mechanism and the
  bundle. The run folder of the fit is not kept, so the record does not need it.
- **The two levels:**
  - *With data:* the run is registered public, its licence record as it stands now lets the data be redistributed, and
    the bundle does not hold the edges of a non-commercial or no-redistribution network. The record then holds the
    bundle, `DATA_LICENSE.md`, and the bundle's PEtab problem in the COMBINE archive.
  - *Without data:* everything else. There is no bundle, no PEtab and no observed points; `level_reason` says why.

  Reason: the card says what was allowed at registration, but the owner may withdraw the data since. The licence record
  is read again at release.
- **`model/model.xml` is the bundle's SBML** (`provenance/model/model.xml`), byte for byte.
- **`model/model.omex` is written with phoskintime's COMBINE writer** (`exchange.combine.write_omex`, then
  `validate_omex`). It holds the SBML and the README, plus the PEtab problem at the data level. phoskintime's full
  standards export (SED-ML, equations, SBGN, CellML) needs the fit's run folder, which the registry does not keep, so
  it is not in the record. If wanted, the kit can take the run folder as an option later.
- **`webapp/` shows model curves only** (`panels_bundle.build`, `data=False`). Observed points would need the run
  folder, and they are data, so they are never attached.
- **`expected/` holds the timecourse at the run's times** (the bundle's trajectories table), simulated by phoskintime
  (`api.simulate`, preset `timecourse`). It is compared with `rtol = 1e-5` and `atol = 1e-8` (`numpy.isclose`), and
  every row of one table must be in the other. A change of 1 % in one value fails (tested).
- **The record's environment** is a `pyproject.toml` that needs phoskintime only, at the kit's version, plus a
  `uv.lock` pinned to the kit's own lock: made offline from uv's cache when the cache holds the packages, otherwise from
  the index (CI's cache did not hold phoskintime, and 31 tests failed there; fixed 2026-12-26). Every version is pinned
  either way, so the record runs what the release ran.
- **The record's own files are CC-BY-4.0:** model, curves and scripts are model output, not data. At the data level the
  data are under `DATA_LICENSE.md`. *The owner may choose another licence for the record files.*
- **The register of records** is `models/releases.json`, and `private/models/releases.json` for private runs. One entry
  per run and host holds the card's sha256, the record's `FILES.sha256` sha256, the uploaded zip's sha256, md5 and size,
  and the Zenodo id, DOI and state. Reason: a registered run is immutable, so its card cannot hold the record's DOI.
  `pkt-models verify` checks every entry against the registered card. `pkt-models verify-release` compares entry,
  record and card both ways, and checks that a record without data holds none.
- **Unconverged runs** (registered with `--allow-unconverged`) get no record, as unfitted runs get none.
- **Publishing a record** (`zenodo draft`, Phase 3) needs:
  - the licence record to load, and either `redistribute_data` or `numeric_values_ok` (`licence.may_publish_values`),
    because fitted curves are derived from the data;
  - for a non-commercial network, `accepts_non_commercial_network = true`, because the SBML holds the kinase-site
    reactions built from those edges.

  Both keys are the owner's, already in use. Not legal advice.

## 2026-12-26: Phase 3, records on Zenodo

**Made.**

- **`pkt-models zenodo draft | publish | sync`** (`src/pktmodels/zenodo.py`) copies phoskintime-studies'
  `tools/zenodo.py`, without importing it:
  - the token comes from `$ZENODO_TOKEN` or `$ZENODO_SANDBOX_TOKEN` and goes only in a Bearer header;
  - it is sent only to `https://<its host>/`: any other scheme, host, port or user part is refused before anything is
    sent, and a bucket link on another host is refused too (tested);
  - a redirect is never followed while the token is in use (`NoRedirect`, tested on the client's own opener);
  - the token is never printed or written (tested on the output, the registry and the record).
- **What is uploaded:** one file per record, `<run id>-model-v1.zip`, a deterministic zip of the record folder made the
  way phoskintime-studies makes its bundles. The name never matches the studies' `<Id>-v<n>.zip`. Its sha256 is in the
  record's description (`sha256 <code>…</code>`), as in the studies' records.
- **The metadata:**
  - `upload_type` dataset, licence `cc-by-4.0` (checked at `/api/licenses/` first), the keyword `phoskintime-model`
    (the hook P-29 proposes);
  - the related identifiers of MODEL.toml: the study version (isDerivedFrom), the paper (references) and this kit
    (isCompiledBy);
  - a reserved DOI. A sandbox title starts with "TEST RECORD (sandbox)".
- **Before any request, the publishing gate of Phase 2 applies on both hosts:** the licence record, `may_publish_values`,
  and the network's terms through `register.check_network_licence` (the record always holds the network by
  reference). An invented or emulated run goes to the sandbox only.
- **The community** follows the owner's answer 2. Its ID comes from `--community` or `$PKTMODELS_ZENODO_COMMUNITY`, with
  no default; `--no-community` names none.
  - The kit knows the studies' communities from the data of registered runs and from the cached studies index, and
    asks no server.
  - On zenodo.org it refuses a community it knows is the studies', and a community it cannot place, unless
    `--studies-index-skips-models` is given.
  - On the sandbox it refuses the studies' sandbox community.
- **The register:**
  - zenodo.org entries go in `releases.json` (in git);
  - sandbox entries go in `releases.sandbox.json`, which is not in git, as phoskintime-studies keeps
    `zenodo/sandbox.zenodo.org.json` out of git;
  - a published record is never drafted again: a new fit is a new run.
- **`publish` works on the sandbox only**, as the brief requires. On zenodo.org the owner publishes on the draft's
  page, then runs `pkt-models zenodo sync <run id>` and commits `models/releases.json`.
- **A published record is downloaded without a token** (`download_record`). The client:
  - follows only https redirects;
  - checks Zenodo's md5 and the sha256 the description names;
  - unpacks only entries under one `<run id>/` (no `..`, absolute paths, backslashes or links).

**Not run:** the real sandbox, because no `$ZENODO_SANDBOX_TOKEN` is set in this session. `tests/test_zenodo_live.py`
is the gate test (draft, publish, download by DOI with the same sha256, reproduce from empty caches). The owner runs
it. It was tested against an in-memory Zenodo only (`tests/test_zenodo.py`).

## 2026-12-26: Phase 4, reproduce and drift

**Made.**

- **`pkt-models reproduce <DOI | run id> --simulate`** runs the record's own `simulate.py --check` (phoskintime's
  `api.simulate`) and reports pass or fail, with times. The environment is a new venv made by `uv sync --locked` from
  the record's `uv.lock`; `--fresh-cache` adds an empty uv cache. A DOI is downloaded and checked on its own
  (`verify_record(registry=False)`); a run id uses `work/records/<run id>`, or a record made now from the registry.
  `--here` uses the kit's own interpreter, and is meant for tests. These runs are simulations, not fits, so they are
  allowed in an automated session. A record that reproduces has not been validated by that.
- **`--refit`:**
  - for a phoskintime-studies run it fetches the study version and builds the record's run spec again, with
    `study check`;
  - for a ChronosPTM run it gives the fetch and build commands, since the pack and the API are the owner's;
  - in both cases it prints the fit command and runs no fit.
- **`--compare BUNDLE`** compares a refit's bundle with the record: the SBML parameters and the timecourse at the
  record's times. It reports the size of the difference, not a verdict.
- **`pkt-models drift`:**
  - takes every published record in `models/releases.json` (or the sandbox's, with `--sandbox`), plus any `--record`
    folders;
  - simulates each one in a single new venv holding the latest phoskintime and everything it needs;
  - a record "moved" when its `simulate.py --check` fails there.
- **`.github/workflows/drift.yml`** runs on Mondays and on demand, with `contents: read` and `issues: write`. It opens
  one issue per record that moved, labelled `drift` (`tools/drift_issues.py`), never a second one for the same title.
  Reason: a record does not change, so drift is a finding about the tools, to be looked at, not fixed in the record.
- **Times, measured here on an invented run's record:**
  - `--simulate --here`: about 6 s;
  - a venv from uv.lock, offline from uv's cache: 12.7 s;
  - a venv from uv.lock with an empty uv cache (everything from PyPI; the Python interpreter itself not downloaded
    again): 16.3 s in total, of which 5.6 s for the environment and 7.7 s to simulate;
  - drift against the latest releases (phoskintime 0.8.0, the pinned version): 3.0 s for the environment and 7.7 s
    per record. It moved nothing.

**Not run:**
- reproducing the sandbox record by its DOI, which needs the sandbox record first (Phase 3);
- the drift workflow on GitHub (nothing is pushed);
- `--refit` against the published studies index (no study version is published yet). It was tested against a local
  index.

## 2026-12-26: Phase 5, the first real studies, prepared and not fitted

**Made.**

- **`runs/russier2025_v1.toml` and `runs/pinto2023_v1.toml`** name the versions `Russier2025@v1` and `Pinto2023@v1`.
  They use each version's data, `config.toml`, `mechanism.toml` and `network/` as published, and state only `seed = 42`
  and `n_starts = 20`, which is what the studies' own `config.toml` says. Reason: the kit writes its own default
  (`n_starts` 4) over a setting the study did not publish as a deviation, so a spec that wants the study's settings has
  to state them. Everything else is the study's.
- **Neither version is published yet.** Both are at stage "study check" in phoskintime-studies (`7ee0d3f`), and no
  index exists, so neither spec can be fetched as the flow intends.

**The dry run, labelled as one.**
- **How the bundles were made:** each study's committed files were zipped in the studies' own format, read with
  `git ls-files` and `git show HEAD:...`. Nothing was written to phoskintime-studies, whose working tree stayed clean.
- **How they were fetched:** through a local index on the sandbox host, with the DOI "none (dry run: not published)"
  and a cache in the session's scratch folder, so that they cannot pass for the published index or remain in the real
  cache.
- **Built with:** the kit's `studies.to_fetched` and `build.build_study`, including `study check`. No licence record
  was drafted: `fetch --study` drafts it when the owner fetches the published version.

| | Pinto2023 | Russier2025 |
|---|---|---|
| bundle | 17 files, 0.2 MB | 18 files, 4.1 MB |
| zip and fetch | 1.1 s | 34.1 s |
| build and `study check` | 17.1 s, passed | 185.3 s, passed |
| deviation | `networkmodel.tf_sign_source` kept | `networkmodel.tf_sign_source` kept |
| check warnings | edges without α (kinase 32, TF 78), TF α rows not summing to 1 (19 of 51), 12 targets without mRNA, 175 start values moved into their bounds | edges without α (kinase 9414, TF 1231), α rows not summing to 1 (kinase 3133 of 3819, TF 245 of 446), 7739 start values moved into their bounds |

The warnings are the studies' own: their `phoskintime_check.txt` reports the same counts. They are listed, not fixed:
- α comes from KinOpt and TFOpt, and the studies include no such run (`kinopt_alpha_source = "workbook"`, policy 1.0);
- the start values are moved by the library.

**Not run:**
- **the fits:** an automated session never fits real data. Russier2025's check alone uses 42398 protein, 15900 RNA and
  122208 phospho rows, with 20 starts;
- **the fetch from the published index:** none exists.

The owner's commands, once a version is published, are in the session's report and below.

```bash
pkt-models fetch --study Pinto2023@v1 --out private/fetched/Pinto2023          # drafts licences/Pinto2023.toml
pkt-models build runs/pinto2023_v1.toml private/fetched/Pinto2023 --out work/pinto2023_v1
phoskintime study run work/pinto2023_v1 --output-dir work/runs/pinto2023_v1    # the fit: the owner's
pkt-models register runs/pinto2023_v1.toml work/runs/pinto2023_v1/<bundle>.pkt.zip private/fetched/Pinto2023 work/pinto2023_v1
```

The same four commands apply to Russier2025.

## 2026-12-26: Phase 6, the documents

**Made.**
- `docs/MODEL_REPOS.md` is rewritten as *Model records*, following the owner's answer 1. The file name stays, so links
  keep working; its title in the nav changes.
- `docs/guide/share.md` is a new guide page ("Share and reproduce"). Its commands are checked by `tests/test_guide.py`,
  which now reads the help of a nested command (`zenodo draft`).
- `docs/FLOW.md` gains step 4b (a study version), the `[run] study` key, step 9 (release) and step 10 (reproduce and
  drift).
- `docs/CONTRACTS.md` gains the phoskintime-studies contract and the model record's rules.
- The guide's "Get the data" step has a tab for phoskintime-studies.
- `docs/python.md` covers `Study.from_study` and the record functions.
- CLAUDE.md lists the new commands.
- FLOW and CONTRACTS now name phoskintime 0.8.0, the version the kit pins, where they still said 0.7.2.
- `jsonschema` is a declared dependency now. `release.py` imports it, and it used to arrive only through phoskintime and
  ptmweave. The lock gained the edge; no package or version changed.

## The questions the owner answered

Asked at the Phase 1 gate; answered above (2026-12-26).

1. **One Zenodo record per registered run, in place of a repository per model** (`docs/MODEL_REPOS.md`, a plan that was
   never built). Each record is immutable, as a registered run is. It has a DOI, holds one `phoskintime-model/1` folder
   (`RUN_CARD.json`, `MODEL.toml`, SBML, a COMBINE archive, `simulate.py`, `expected/` curves, `README.md`,
   `CITATION.cff`, and `uv.lock` so the tools can be installed again), and needs no repository to be kept up. The brief
   asks for this. *Confirm it, and MODEL_REPOS.md will be rewritten to match.*
2. **Which Zenodo community** the model records go to: the studies' community, or a new one for the models.
3. **Kinase Library edges (CC BY-NC-SA 3.0)** in a model's network. There are two ways:
   - (a) The record is licensed CC BY-NC-SA, which is compatible: the share-alike and non-commercial terms then cover
     the whole record.
   - (b) The network goes by reference: the record holds the network's manifest, hashes and build command, not its
     edges. This is what the kit already does for a `no_redistribution` network (GAPS P-16). The record keeps its
     open licence, and `simulate.py` rebuilds the network with ptmweave.

   Recommendation: (b). The models stay open, and the Kinase Library's terms are not carried into records that hold
   none of its data.
4. **Unfitted models** (`register --unfitted`). Today they are kept under `unfitted/`, never listed as models, and would
   get no record. Two options:
   - (a) Keep the rule: no record for an unfitted run.
   - (b) Allow a record marked `fitted = false` that holds the model definition only: the mechanism, the network, the
     start values and SBML. It has no `expected/` curves, because nothing was fitted, and it is never listed with the
     fitted models.

   Recommendation: (a) until a study needs (b). An unfitted record is easily cited as a model of the data, which it is
   not. *The rule and the code stay as they are until the owner decides.*
