# Inventory

What the kit offers at phoskintime-models 0.2.0 (commit `fffc58a`), so that new work keeps all of it.
`tools/check_inventory.py` reads the same surface from the code and compares it with the blocks on this page: an item
that is here and not in the code (removed or renamed) fails, unless the block "Agreed removals" lists it with the
date and where the owner agreed in writing; an item in the code and not here fails too, so this page stays complete.
`python tools/check_inventory.py --write` rewrites the blocks from the code and refuses to drop an item that is not
agreed. CI runs the check with the tests (`tests/test_inventory.py`).

The blocks are exact: the command line, the Python API (parameter names and defaults; types are left out), the run
spec, the run card with the index and `data_ref.json`, and the files the kit writes. Behaviour behind them (the
refusals of `fetch`, `build` and `register`, the licence gate, the public-safety and release checks) is held by the
tests: 34 test files at `fffc58a` (38 Python files in `tests/`), the guide (`docs/guide/`, run by `tests/test_guide.py`) and the guide's notebook.

## Command line

`pkt-models <command>`: each command, its positional arguments (`<name>`, `?` when optional) and its flags.
What each one does is in [the flow](FLOW.md).

```inventory:cli
pkt-models pack
pkt-models pack <long_csv>
pkt-models pack <out_root>
pkt-models pack <key>
pkt-models pack <figure>
pkt-models pack <panel>
pkt-models pack <series_label>
pkt-models pack --uniprot
pkt-models pack --gene
pkt-models pack --ptm
pkt-models pack --doi
pkt-models pack --disease-doid
pkt-models pack --license
pkt-models pack --value-type
pkt-models fetch
pkt-models fetch --api
pkt-models fetch --records
pkt-models fetch --pack
pkt-models fetch --study
pkt-models fetch --index
pkt-models fetch --out
pkt-models fetch --emulate
pkt-models fetch --mapping
pkt-models fetch --cache
pkt-models fetch --offline
pkt-models build
pkt-models build <spec>
pkt-models build <fetched>
pkt-models build --out
pkt-models build --drive
pkt-models build --mapping
pkt-models build --cache
pkt-models build --offline
pkt-models build --allow-network-mismatch
pkt-models build --legacy
pkt-models register
pkt-models register <spec>
pkt-models register <bundle>
pkt-models register <fetched>
pkt-models register <study_dir>
pkt-models register --drive
pkt-models register --allow-synthetic
pkt-models register --allow-network-mismatch
pkt-models register --allow-unconverged
pkt-models register --unfitted
pkt-models register --public
pkt-models export-public
pkt-models export-public <long_csv>
pkt-models export-public <study_key>
pkt-models export-public --out
pkt-models index
pkt-models verify
pkt-models release-model
pkt-models release-model <run_id>
pkt-models release-model --out
pkt-models verify-release
pkt-models verify-release <run_id>
pkt-models verify-release --record
pkt-models verify-release --archive
pkt-models zenodo
pkt-models zenodo draft
pkt-models zenodo draft <run_id>
pkt-models zenodo draft --record
pkt-models zenodo draft --sandbox
pkt-models zenodo draft --community
pkt-models zenodo draft --no-community
pkt-models zenodo draft --studies-index-skips-models
pkt-models zenodo publish
pkt-models zenodo publish <run_id>
pkt-models zenodo publish --sandbox
pkt-models zenodo sync
pkt-models zenodo sync <run_id>
pkt-models zenodo sync --sandbox
pkt-models reproduce
pkt-models reproduce <ref>
pkt-models reproduce --simulate
pkt-models reproduce --refit
pkt-models reproduce --compare
pkt-models reproduce --here
pkt-models reproduce --offline
pkt-models reproduce --fresh-cache
pkt-models reproduce --index
pkt-models reproduce --out
pkt-models drift
pkt-models drift --record
pkt-models drift --sandbox
pkt-models drift --here
pkt-models drift --json
pkt-models drift --out
pkt-models page
pkt-models page <run>?
pkt-models page --port
```

## Python: `pktmodels.Study` and its steps

`Study(folder, title=None, *, mapping=None, offline=False, show=False)`; its steps are attributes (`study.data`,
`.curves`, `.network`, `.kinases`, `.tfs`, `.model`, `.gaps`, and `.model.lab`); `study.rivals(...)` returns
`Rivals`. Every result is a `View`. A method is listed with its parameters; a property or attribute by name. The step
classes take `table`, `plot`, `save`, `show` and `summary` from `ViewMixin` and `help` from `Registered`.

```inventory:api
pktmodels.Study
pktmodels.View
Study.bundle(self, out=None, **options)
Study.explore(self, **options)
Study.export(self, folder, figures='pdf')
Study.from_study(cls, spec, folder=None, *, index=None, offline=False, title=None, mapping=None, show=False)
Study.help(self, print_it=True)
Study.ids(self, again=False)
Study.report(self, file)
Study.resolve(self, name, kind=None)
Study.rivals(self, *families)
Study.summary(self, print_it=True)
Study.view(self, name, *, owner=None, **parts)
Study.curves  (attribute)
Study.data  (attribute)
Study.gaps  (attribute)
Study.kinases  (attribute)
Study.mapping  (attribute)
Study.model  (attribute)
Study.names  (attribute)
Study.network  (attribute)
Study.offline  (attribute)
Study.root  (attribute)
Study.run  (attribute)
Study.shower  (attribute)
Study.shown  (attribute)
Study.steps  (attribute)
Study.tfs  (attribute)
Study.title  (attribute)
Data.add(self, layer, file, unit=None, values=None, design=None, *, baseline=None)
Data.coverage(self)
Data.from_chronosptm(self, key, *, api=None, records=None, pack=None)
Data.help(self, print_it=True)
Data.meta(self)
Data.part  (attribute)
Data.path  (property)
Data.plot(self, *args, **options)
Data.save(self, path, *args, **options)
Data.sheets(self)
Data.show(self, *args, **options)
Data.summary(self, print_it=True)
Data.table(self, top=None, **options)
Data.study  (attribute)
Curves.bundle  (property)
Curves.changing(self, q=0.05)
Curves.contrasts  (property)
Curves.fit(self, again=False, **options)
Curves.help(self, print_it=True)
Curves.layer  (attribute)
Curves.observations  (property)
Curves.out  (property)
Curves.part  (attribute)
Curves.plot(self, *args, **options)
Curves.save(self, path, *args, **options)
Curves.series  (property)
Curves.show(self, *args, **options)
Curves.summary(self, print_it=True)
Curves.table(self, top=None, **options)
Curves.velocity  (property)
Curves.study  (attribute)
Network.around(self, name, depth=1)
Network.build(self, predicted=False, again=False, **options)
Network.entities(self)
Network.folder  (property)
Network.help(self, print_it=True)
Network.net  (property)
Network.nodes  (property)
Network.part  (attribute)
Network.plot(self, *args, **options)
Network.regulators(self, name)
Network.save(self, path, *args, **options)
Network.show(self, *args, **options)
Network.summary(self, print_it=True)
Network.table(self, top=None, **options)
Network.study  (attribute)
Kinases.activity  (property)
Kinases.bundle  (property)
Kinases.cls  (attribute)
Kinases.contributions  (property)
Kinases.fit(self, again=False, **settings)
Kinases.fragile  (property)
Kinases.help(self, print_it=True)
Kinases.knockouts  (property)
Kinases.obj  (property)
Kinases.part  (attribute)
Kinases.plot(self, *args, **options)
Kinases.results  (attribute)
Kinases.results_dir  (property)
Kinases.save(self, path, *args, **options)
Kinases.show(self, *args, **options)
Kinases.step  (attribute)
Kinases.summary(self, print_it=True)
Kinases.table(self, top=None, **options)
Kinases.tables(self)
Kinases.tool  (attribute)
TFs.bundle  (property)
TFs.cls  (attribute)
TFs.contributions  (property)
TFs.diagram  (property)
TFs.fit(self, again=False, **settings)
TFs.help(self, print_it=True)
TFs.knockouts  (property)
TFs.load  (property)
TFs.obj  (property)
TFs.part  (attribute)
TFs.plot(self, *args, **options)
TFs.results  (attribute)
TFs.results_dir  (property)
TFs.save(self, path, *args, **options)
TFs.show(self, *args, **options)
TFs.step  (attribute)
TFs.summary(self, print_it=True)
TFs.table(self, top=None, **options)
TFs.tables(self)
TFs.tool  (attribute)
Model.bundle(self, out=None, **options)
Model.equations  (property)
Model.explain(self)
Model.explore(self, **options)
Model.export(self, folder)
Model.fit(self, likelihood=None, posterior=None, priors=None, again=False, **settings)
Model.help(self, print_it=True)
Model.lab  (property)
Model.m  (property)
Model.parameters  (property)
Model.part  (attribute)
Model.plot(self, *args, **options)
Model.run_dir  (property)
Model.save(self, path, *args, **options)
Model.sensitivity  (property)
Model.show(self, *args, **options)
Model.steady_state  (property)
Model.summary(self, print_it=True)
Model.table(self, top=None, **options)
Model.tables(self)
Model.trajectories  (property)
Model.folder  (attribute)
Model.label  (attribute)
Model.settings  (attribute)
Model.study  (attribute)
Lab.cut(self, kinase, site)
Lab.dose_response(self, target)
Lab.help(self, print_it=True)
Lab.inhibit(self, target, fraction)
Lab.knockdown(self, target, fraction)
Lab.knockout(self, target)
Lab.next_experiment(self, **options)
Lab.part  (attribute)
Lab.pulse(self, target, off, tau)
Lab.model  (attribute)
Lab.study  (attribute)
Rivals.fit(self, again=False, **settings)
Rivals.help(self, print_it=True)
Rivals.overview(self)
Rivals.plot(self, site)
Rivals.table(self, top=None)
Rivals.folder  (attribute)
Rivals.models  (attribute)
Rivals.study  (attribute)
Gaps.fit(self, again=False, reactions='*', **options)
Gaps.folder  (property)
Gaps.help(self, print_it=True)
Gaps.part  (attribute)
Gaps.plot(self, *args, **options)
Gaps.save(self, path, *args, **options)
Gaps.show(self, *args, **options)
Gaps.summary(self, print_it=True)
Gaps.table(self, top=None, **options)
Gaps.result  (attribute)
Gaps.study  (attribute)
Gaps.ude  (attribute)
View.plot(self, *args, **options)
View.save(self, path, *args, dpi=1200, **options)
View.show(self, *args, **options)
View.summary(self, print_it=True)
View.table(self, top=None, **options)
View.text(self)
View.name  (attribute)
```

## Run spec (`runs/<id>.toml`)

Every table and key that `build` reads; any other is refused. `[config.<table>]` passes any PhosKinTime config key
through, except the `[networkmodel]` keys the study folder sets itself.

```inventory:spec
[config]
[fit]
[model]
[network]
[prescribed]
[run]
[tools]
[run] gene
[run] id
[run] kinase
[run] study
[run] study_key
[model] mechanism
[prescribed] drive
[prescribed] protein_pool
[prescribed.drive] condition
[prescribed.drive] grid_min
[prescribed.drive] k_per_min
[prescribed.drive] kind
[prescribed.drive] node
[prescribed.drive] note
[prescribed.drive] ptm_id
[prescribed.drive] study_key
[network] build
[network] expand
[network] min_evidence
[network] none
[network] path
[network] sources
[network] storage
[fit] observation_model
[fit] initial_condition_policy
[fit] seed
[fit] n_starts
[fit] exports
[tools] kinopt
[tools] tfopt
[tools] kinopt_run_dir
[fit] exports = 'standards'
[fit] exports = 'webapp'
[config.<table>] any phoskintime key, except [config.networkmodel] collectri
[config.<table>] any phoskintime key, except [config.networkmodel] conditions
[config.<table>] any phoskintime key, except [config.networkmodel] dataset_manifest
[config.<table>] any phoskintime key, except [config.networkmodel] kinase_net
[config.<table>] any phoskintime key, except [config.networkmodel] mechanism
[config.<table>] any phoskintime key, except [config.networkmodel] ms
[config.<table>] any phoskintime key, except [config.networkmodel] noise_sd_file
[config.<table>] any phoskintime key, except [config.networkmodel] output_dir
[config.<table>] any phoskintime key, except [config.networkmodel] rna
[config.<table>] any phoskintime key, except [config.networkmodel] tf_net
[config.<table>] any phoskintime key, except [config.networkmodel] time_unit
[config.<table>] any phoskintime key, except [config.networkmodel] timepoints
```

## Run card, index and `data_ref.json`

`RUN_CARD.json` (card version 4) as `register` writes it, top level and one level down; the register's index
(`models/index.json`, `private/models/index.json`, format `phoskintime-models-index/1`); and `data_ref.json`, which
`fetch` writes and the card copies as `data_ref`.

```inventory:card
RUN_CARD.json WARNING
RUN_CARD.json bundle
RUN_CARD.json bundle.bundle_id
RUN_CARD.json bundle.bundle_schema
RUN_CARD.json bundle.file
RUN_CARD.json bundle.model
RUN_CARD.json bundle.sha256
RUN_CARD.json bundle.warnings
RUN_CARD.json bundle_check
RUN_CARD.json bundle_check.ok
RUN_CARD.json bundle_check.warnings
RUN_CARD.json card_version
RUN_CARD.json data_changes
RUN_CARD.json data_licence
RUN_CARD.json data_licence.file
RUN_CARD.json data_licence.sha256
RUN_CARD.json data_ref
RUN_CARD.json data_source
RUN_CARD.json data_source.emulated
RUN_CARD.json data_source.kind
RUN_CARD.json data_source.source
RUN_CARD.json drive_assumption
RUN_CARD.json drive_assumption.drives
RUN_CARD.json drive_assumption.statement
RUN_CARD.json drive_data
RUN_CARD.json drive_data.data_ref
RUN_CARD.json drive_data.data_source
RUN_CARD.json drive_data.licence
RUN_CARD.json drive_data.study_key
RUN_CARD.json fit_status
RUN_CARD.json fit_status.accepted_starts
RUN_CARD.json fit_status.budget_exhausted_starts
RUN_CARD.json fit_status.starts
RUN_CARD.json fit_status.status
RUN_CARD.json fit_status.unconverged
RUN_CARD.json kind
RUN_CARD.json labels
RUN_CARD.json labels.declared_drive_sites
RUN_CARD.json labels.edges_left_out_of_the_network
RUN_CARD.json labels.kinase_drive_input
RUN_CARD.json labels.kinases_without_data
RUN_CARD.json labels.kinopt_tfopt_networks
RUN_CARD.json labels.latent_tfs
RUN_CARD.json labels.parameters_not_fitted
RUN_CARD.json labels.sites_without_kinase_edge
RUN_CARD.json labels.start_values_clamped
RUN_CARD.json labels.tf_drive_sites
RUN_CARD.json labels.tfs_without_data
RUN_CARD.json labels.unobserved_tfs
RUN_CARD.json labels.value_provenance
RUN_CARD.json labels.zero_influence
RUN_CARD.json licence
RUN_CARD.json licence.attribution
RUN_CARD.json licence.doi
RUN_CARD.json licence.license
RUN_CARD.json licence.numeric_values_ok
RUN_CARD.json licence.redistribute_data
RUN_CARD.json mechanism
RUN_CARD.json mechanism.delays
RUN_CARD.json mechanism.file
RUN_CARD.json mechanism.sha256
RUN_CARD.json network
RUN_CARD.json open_with
RUN_CARD.json open_with.phoskintime_app
RUN_CARD.json open_with.phoskintime_vis
RUN_CARD.json prescribed_inputs
RUN_CARD.json producer
RUN_CARD.json registered_utc
RUN_CARD.json removed_parameters
RUN_CARD.json run_id
RUN_CARD.json run_record
RUN_CARD.json run_spec_sha256
RUN_CARD.json starting_fraction
RUN_CARD.json starting_fraction.fitted_mrna_start
RUN_CARD.json starting_fraction.initial_state
RUN_CARD.json starting_fraction.statement
RUN_CARD.json study_files_sha256
RUN_CARD.json study_key
RUN_CARD.json study_source
RUN_CARD.json study_source.bundle_sha256
RUN_CARD.json study_source.concept_doi
RUN_CARD.json study_source.config
RUN_CARD.json study_source.deviations
RUN_CARD.json study_source.doi
RUN_CARD.json study_source.index_host
RUN_CARD.json study_source.index_url
RUN_CARD.json study_source.mechanism
RUN_CARD.json study_source.network
RUN_CARD.json study_source.source
RUN_CARD.json study_source.study
RUN_CARD.json study_source.study_key
RUN_CARD.json visibility
data_ref.json (study version) author_year
data_ref.json (study version) bundle_format
data_ref.json (study version) bundle_licence
data_ref.json (study version) bundle_md5
data_ref.json (study version) bundle_sha256
data_ref.json (study version) concept_doi
data_ref.json (study version) conditions
data_ref.json (study version) data_origin
data_ref.json (study version) deviations
data_ref.json (study version) doi
data_ref.json (study version) emulated
data_ref.json (study version) file
data_ref.json (study version) id
data_ref.json (study version) index_community
data_ref.json (study version) index_generated
data_ref.json (study version) index_host
data_ref.json (study version) index_url
data_ref.json (study version) layers
data_ref.json (study version) local_index
data_ref.json (study version) n_sites
data_ref.json (study version) n_unmapped_records
data_ref.json (study version) network_sha256
data_ref.json (study version) paper_doi
data_ref.json (study version) paper_licence
data_ref.json (study version) published
data_ref.json (study version) record
data_ref.json (study version) replicates
data_ref.json (study version) retrieved_utc
data_ref.json (study version) source
data_ref.json (study version) stage
data_ref.json (study version) study
data_ref.json (study version) study_folder
data_ref.json (study version) study_time_unit
data_ref.json (study version) time_unit
data_ref.json (study version) times
data_ref.json (study version) tools
data_ref.json (study version) unmapped_by_status
data_ref.json (study version) value_type
data_ref.json (study version) value_types
data_ref.json (study version) version
data_ref.json (study version) via
data_ref.json api_mode
data_ref.json api_url
data_ref.json api_version
data_ref.json author_year
data_ref.json baseline_time
data_ref.json conditions
data_ref.json data_origin
data_ref.json doi
data_ref.json emulated
data_ref.json errors
data_ref.json errors.error_type
data_ref.json errors.n_given
data_ref.json errors.n_values
data_ref.json errors.sd
data_ref.json errors.used_in_fit
data_ref.json impute
data_ref.json layers
data_ref.json n_baseline_added
data_ref.json n_blank_cells
data_ref.json n_imputed_left_out
data_ref.json n_records
data_ref.json n_sites
data_ref.json n_unmapped_records
data_ref.json ptmweave_version
data_ref.json records_sha256
data_ref.json replicates
data_ref.json retrieved_utc
data_ref.json source
data_ref.json study_id
data_ref.json study_name
data_ref.json study_time_unit
data_ref.json time_unit
data_ref.json times
data_ref.json unmapped
data_ref.json unmapped_by_status
data_ref.json value_type
data_ref.json via
index.json format
index.json runs
index.json runs[].bundle
index.json runs[].bundle_sha256
index.json runs[].doi
index.json runs[].license
index.json runs[].path
index.json runs[].phoskintime_version
index.json runs[].run_id
index.json runs[].study_key
index.json runs[].synthetic
index.json runs[].visibility
```

## Files the kit writes

Each name as the code names it, then what writes it and where. The check looks for the name in `src/` and `tools/`.

```inventory:files
data.csv  pack: <out_root>/<key>/data.csv, the ChronosPTM study pack
metadata.json  pack: <out_root>/<key>/metadata.json
source_long.csv  pack: curation/source_long.csv, the curated originals
data.xlsx  fetch: the study data (sheets per layer, meta, conditions); build: the study folder's copy; Study.data.add
ids_input.csv  fetch and Study.ids: the id table given to ptmweave map
ids.csv  fetch and Study.ids: the canonical ids
long.csv  fetch: the observations as ptmcurve's long table
errors.csv  fetch: errors per value, when the records have them
data_ref.json  fetch and Study.data.from_chronosptm: the records' hash, source and what was left out
config.toml  build: the study folder's config (from the run spec); legacy build: the 0.7.1 project
mechanism.toml  build: the study folder's mechanism; Study.rivals: one per rival family
priors_lognormal.toml  build: the priors of linear_fc_mse
priors_likelihood.toml  build: the priors of log_fc_gaussian; Study.model.fit
network_entities.csv  build: the entities given to ptmweave build
network_reference.json  build: a network stored by reference (manifest, hashes, build command)
pkt_build.json  build: what was built from what
README.md  build: the study folder's README
ms.csv  build --legacy: the 0.7.1 project's data
kinase_net.csv  build --legacy
tf_net.csv  build --legacy
RUN_CARD.json  register: <place>/<study_key>/<run_id>/RUN_CARD.json
run_spec.toml  register: the run spec as registered
DATA_LICENSE.md  register --public and export-public
index.json  register and index: models/index.json, private/models/index.json
{study_key}_values.csv  export-public: the numeric values
latest.txt  Study: .run/pktmodels/latest.txt, the newest run folder
steps.json  Study: <study>/.pktmodels/steps.json, what each finished step read and wrote
results.json  the results page: .run/pktmodels/<run id>/page/results.json
index.html  the results page
{nn}.png  the results page: a figure shown
{nn}.csv  the results page: a table shown
{nn}.html  the results page: a table shown
{nn}.df.pickle  the results page: a table's values, for saving later
{nn}.fig.pickle  the results page: a figure, for saving later
current.png  show (ide): the figure shown last
report.html  Study.report: the study's report
entities.csv  Study.network.build: the entities given to ptmweave
{self.layer}_long.csv  Study.curves.fit: the long table given to ptmcurve
{stem}.csv  Study.export: tables/<name>.csv
mapping.csv  weave: a mapping table written for ptmweave
index.{host}.json  fetch --study: the studies index, cached per host
study.toml  fetch --study: the study version's record, checked against the index; build: copied with the bundle
.part-  fetch --study: a download in progress, kept only when its sha256 is the index's
MODEL.toml  release-model: what the model record is (schema/phoskintime-model-1.schema.json)
FILES.sha256  release-model: the sha256 of every file of the record
simulate.py  release-model: the record's script (templates/simulate.py), phoskintime only
timecourse.csv  release-model: expected/, the curves recorded at release
tolerances.json  release-model: expected/, how the curves are compared
model.omex  release-model: the COMBINE archive of the record
CITATION.cff  release-model: how to cite the record
uv.lock  release-model: the record's environment, pinned to the kit's lock
releases.json  zenodo draft: models/releases.json, private/models/releases.json, the register of records
releases.sandbox.json  zenodo draft --sandbox: the register of test records (not in git)
<run id>-model-v1.zip  zenodo draft: the record as one deterministic zip, the file of the Zenodo record
work/records/<run id>  zenodo draft: the record folder, when --record is not given
reproduce-<run id>.json  reproduce --simulate: the report (work/reproduce/)
drift.json  drift: one row per record (work/drift/, and --json)
```

## Agreed removals

None. A line here reads `<item exactly as listed above> | <date> | <where the owner agreed in writing>`.

```inventory:agreed
```
