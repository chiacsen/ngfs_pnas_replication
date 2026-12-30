# NGFS-PNAS

Code for the NGFS-PNAS paper: a global GTAP-InVEST run of the NGFS climate scenarios (recursive-dynamic GTAP-AEZ,
SEALS land-use allocation, ecosystem-service shocks), with ES10/20/30 stress kept in both the full and the clean
arm, and the paper's GDP tables, figures and tables drawn from that run.

**Status: the full global replication is not complete.** The global run of this code has not yet been validated
from scratch end to end, so no `computed` result is accepted. The bundled `supplied` tables hold the historical,
submitted specification, whose clean arm is unstressed; this code computes the revised specification, which keeps the
ES10/20/30 stress in both arms, and the two are not interchangeable.

**Access.** The current code is the `feature/paper-serial-chain-setup` branch of this repository
(<https://github.com/chiacsen/ngfs_pnas_replication/tree/feature/paper-serial-chain-setup>). A branch you can clone is
not a validated release. Of the five libraries pinned in `ngfs_pnas_lock.csv`, `hazelbean_dev` and `seals_dev` are
public at their pinned commits; `gtappy_dev` and `gtap_invest_dev` are private repositories, so their pinned commits
need access from their owners; and the `global_invest_dev` pin is published on its
branch `fix/erosion-damage-coefficient` (not merged, not a release). Every run file, including the figure
and table runs, checks all five at startup, so a public clone alone cannot set up either way to run. The paper's
figures and tables come from this repository's own modules; the general model report is not part of it.

The modelling assumptions, the parameters that change during a run, and the open sensitivity questions are in
[docs/assumptions_and_sensitivity.md](docs/assumptions_and_sensitivity.md). No structural sensitivity case there has
been run.

## Two ways to run

- **Supplied tables** (`run_paper_figures.py`, `run_paper_tables.py`): draws the figures and tables from the tables
  bundled here. No model task runs and no GEMPACK licence is needed (see Figures and tables only). Until the revised
  results are accepted, the bundled tables are the earlier specification's, labelled `supplied`, and are never
  overwritten.
- **Full model** (`run_ngfs_pnas.py`): rebuilds every result from the documented inputs and this repository's
  definitions (see The full run). Rerunning it in an existing project reuses that project's verified intermediate
  outputs, which is checkpoint reuse within the same run, not a third way to run.
  `run_ngfs_pnas_current_policies.py` runs the same model on Current Policies alone, as a shorter demonstration
  that does not produce the paper's results (see One scenario: Current Policies).

`input_template/` holds definitions and configuration (scenarios, ES stress, parameters, outputs, figures, the
machine settings template), not data. Both ways still need the external inputs listed below: the pinned libraries,
and for the full model the `base_data` tree, the licensed GTAP data, GEMPACK and the Wine container. "From scratch"
means the full run rebuilds every model output from those documented external inputs, starting with no existing
project outputs; it does not mean without external data. The run consumes the calibrated and preprocessed files in
`base_data` as supplied and does not rebuild their upstream preprocessing or calibration; they are inputs, not
outputs of an earlier NGFS-PNAS project. `cluster_setup/verify_data_requirements.py` checks supplied files against
the sha256 identities recorded in `cluster_setup/expected_inputs.csv`, so an independently regenerated file passes
only if it matches. That list is partial, and a route to obtain these files is not yet documented.

## Prerequisites and licences

- **Five libraries** at the commits in `ngfs_pnas_lock.csv`. Each is checked at startup, and a wrong commit, a wrong
  tree or tracked edits are refused:

  | Library | Commit | Licence (in its own tree) |
  |---|---|---|
  | hazelbean_dev | `255ec64b26f7d0d1a569ec6a475a563755291c3c` | CC BY-NC-SA 4.0 |
  | seals_dev | `c007e65ee3723d1ea5ef2ce6bf6a05f20adca5c1` | MIT |
  | gtappy_dev | `0555dea50cce3a9fcd499666ed27651185bcdfca` | CC BY-NC-SA 4.0, contributor licence agreement |
  | global_invest_dev | `1aadd8fdda45563a8ff2d3df43c4936b959dda7a` | MIT |
  | gtap_invest_dev | `b5fed7f7a178c8c219819202603ffc262fb5bbec` | CC BY-NC-SA 4.0, contributor licence agreement |

  The pinned libraries check that every year of a separately scheduled policy chain has completed, and read mixed
  endogenous/exogenous solution variables at their recorded positions. Unit tests and a real solution-file comparison
  cover these changes; full global execution at these pins is not yet validated.
- **Python environment:** `cluster_setup/environment.lock.txt`, for every run file, including the figure and table
  runs, which import the pinned stack. Only the drawing functions themselves (`ngfs_pnas_figures.run_paper_figures`,
  `ngfs_pnas_tables.run`), called directly, need no more than NumPy, pandas and matplotlib (`requirements-figures.txt`).
- **Licensed inputs, obtained separately and never committed:** the GTAP-AEZ database and model release
  (`base_data/gtappy/cge_releases/gtapv7-aez-rd/`), GEMPACK with your own licence, and the tested Wine container
  (`docs/setup.md` gives its sha256). The other inputs are in the shared `base_data` tree;
  `cluster_setup/expected_inputs.csv` lists each file with its sha256. The full run checks every listed file before it
  starts and fetches a missing one through ProjectFlow, keeping it only on a sha256 match; retrieval from a public
  source is not yet verified working, and the GTAP release and the seven MAgPIE NetCDFs are always placed by hand
  (`docs/setup.md`, section 2).

  That list is partial and many of its files are already derived or preprocessed: a licensed recipient supplies
  that `base_data` tree read-only rather than rebuilding it from raw sources, and most of its source, access and
  licence fields are still blank. `docs/setup.md` (section 2) groups the inputs and says what remains unverified.
- **This repository:** `LICENSE` (MIT, from `ngfs_pnas`); `NOTICE.md` says what is derived and what is new.

## Setting up on a Linux cluster (Apptainer)

**Platform.** Linux `x86_64` with `apptainer` on `PATH`; run every step on a compute node, not a login node. The
container is Wine only: the Python environment and the five pinned libraries run on the host, and only the GEMPACK
solves run inside `wine.sif` (see What runs where, below). The full steps and their options are in
[docs/setup.md](docs/setup.md), section 3. A one-year solve inside `wine.sif` has matched the reference; a full global
run, and a setup from scratch by someone outside the project, have not yet been done.

**What you supply.**
- `wine.sif` with SHA-256 `a2b160c76195140ebc47482eb33bb104fc4f2b25949b6f820c888996a7892301`, named `wine.sif`. It is not
  available for download: obtaining this exact image, with the corresponding sources of its Debian and Wine packages
  and their copyright notices, awaits an approved recipient-access route. Any other image is refused. Check a
  supplied copy:

  ```bash
  printf '%s  wine.sif\n' a2b160c76195140ebc47482eb33bb104fc4f2b25949b6f820c888996a7892301 | sha256sum -c -
  ```
- Your own GEMPACK licence file `licen.gem`. It is copied owner-only into the Wine prefix and never into this
  repository.
- A `base_data` tree holding the files of `cluster_setup/expected_inputs.csv`. Most of them cannot be downloaded in
  their recorded versions yet: the open base data store (https://data.teemlabs.org) holds few of them with the
  recorded bytes, the default cloud bucket refuses anonymous requests, and the GTAP-AEZ release and the MAgPIE
  NetCDFs come only from their providers.
- Access from their owners to the private `gtappy_dev` and `gtap_invest_dev`, as a read-only `GITHUB_TOKEN`.

```bash
export SCRATCH=/path/to/new_scratch          # must not exist yet; provisioning creates it
export WINE_SIF=/path/to/wine.sif
export BASE_DATA=/path/to/base_data
export NGFS_STACK_ROOT="$SCRATCH/code_tree"
export YOUR_ACCOUNT=your_slurm_account
cd /path/to/ngfs_pnas_replication
python3 -I -B cluster_setup/provision_wine_prefix.py --sif "$WINE_SIF" --licence /path/to/licen.gem --scratch "$SCRATCH"
python3 cluster_setup/verify_data_requirements.py --expected cluster_setup/expected_inputs.csv \
  --root base_data="$BASE_DATA" --root runtime="$(dirname "$WINE_SIF")"
# export GITHUB_TOKEN first (read-only); otherwise setup asks for it and stops if none is given
NGFS_STACK_ROOT="$NGFS_STACK_ROOT" BASE_DATA="$BASE_DATA" SCRATCH="$SCRATCH" GTAP_SC_WINE_SIF="$WINE_SIF" \
  ACCOUNT="$YOUR_ACCOUNT" bash cluster_setup/setup_stack.sh
```

Provisioning builds `$SCRATCH/wineprefix` with your licence. `setup_stack.sh` stages the libraries, the environment
and the compiled extensions, writes `$NGFS_STACK_ROOT/ngfs_env.sh`, and fills the settings of the full run's project,
`<repository parent>/projects/ngfs_pnas`, only. Then, inside a Slurm allocation (`docs/setup.md`, step 5):

```bash
source "$NGFS_STACK_ROOT/ngfs_env.sh"
python run_ngfs_pnas.py
```

Each solve runs as `apptainer exec` on `wine.sif` with `WINEPREFIX=$SCRATCH/wineprefix`, binding the scratch root and
`base_data_dir`. With these settings, the policy chains are submitted from the allocation as separate Slurm jobs
(`docs/setup.md`, step 5, gives their resources and how to keep them in the one job). Results go to
`<project>/intermediate/` (see Where results live).

**Current Policies.** `run_ngfs_pnas_current_policies.py` uses its own project,
`<repository parent>/projects/ngfs_pnas_current_policies`, which setup does not configure. Its first run seeds its
machine settings file and stops. Fill that file and the model keys with the same values the full run's project
holds, by hand as in Machine settings or with `cluster_setup/setup_config.py --project <that project>`
(`docs/setup.md`, step 4), then run it inside an allocation.

**When access is missing, these steps stop and say so:**
- Provisioning refuses an image with another SHA-256.
- `setup_stack.sh` refuses a private library it cannot fetch.
- The run refuses before any task if a listed input is absent or differs:
  - the GTAP release and MAgPIE files are never downloaded and must be placed by hand;
  - any other missing file is looked for in your shared data roots, then in the open base data store, then once
    through ProjectFlow's cloud bucket route, and kept only on a sha256 match.

## Machine settings

The project directory is outside the code: `<repository parent>/projects/ngfs_pnas`. Settings are files, never
arguments or environment variables. The first run seeds `<project>/input/ngfs_pnas_machine_parameters.csv` with blank
values and stops, naming what to fill:

| Key | Meaning |
|---|---|
| `stack_root` | The directory holding the five pinned libraries (layout in `docs/setup.md`). |
| `base_data_dir` | The shared `base_data` tree. Not needed to redraw figures or tables. |
| `gtap_extraction_cache_dir` | Optional. An absolute directory (for example on scratch) for the per-year CSVs extracted from solved GTAP years. Blank keeps them beside each solution file. Use it when the runs tree is read-only or its disk has a file-count quota: inputs are still read in place, and a cached year is reused only if its input files and reader code are unchanged. |
| `input_bucket_name` | Optional. A Google Cloud Storage bucket whose owner gave you read access, from which the full run requests a missing listed input (kept only on a sha256 match). Blank uses the default bucket. Any other bucket needs `data_credentials_path`, and is refused without it. |
| `data_credentials_path` | Optional. The absolute path of a Google Cloud service-account key file (JSON) with read access to that bucket, kept outside this repository; hazelbean passes it to `storage.Client.from_service_account_json`. It must exist and is not opened by these checks. Blank requests the default bucket without credentials. |

The model's own machine keys (cluster host, scratch, Slurm account) are blank in
`<project>/input/ngfs_pnas_parameters.csv`; fill them there, or let `cluster_setup/setup_stack.sh` fill both files.
A settings file whose keys differ from its template is refused. A project seeded before `input_bucket_name` and
`data_credentials_path` were added gets them, blank, from `cluster_setup/setup_config.py --project <project>
--parameters-name ngfs_pnas_machine_parameters.csv`, which keeps the values already set.

## The full run

```bash
python run_ngfs_pnas.py
```

Run it on a compute node inside a cluster allocation, not on a login node: see [setup step 5](docs/setup.md).

It first refuses unpinned library code, a changed locked file and any configuration but the global production one,
then stages the reviewed definitions from `input_template/` into `<project>/input/`. `build_task_tree` in
`run_ngfs_pnas.py` lists every task. In order:

1. **GTAP pass 1, just_cc** (climate shocks only): base data, the 2023 initial solve, the crop-yield and labour
   shocks, every pass's CMFs (`gtap_runs`), the baseline and just_cc solves, and the land cover SEALS reads.
2. **SEALS:** the base-year inputs, MAgPIE coarse change (with an interpolated 2023 state), regional change, the zone
   allocations, and the stitched 300 m maps.
3. **Ecosystem-service shocks:** one task group per service (terrestrial carbon, pollination, fisheries, erosion,
   timber) under `es_shocks`, then `es_shock_export`, which takes each service's measure and applies the ES stress cuts.
   `configure_es_shocks` in the same file sets the paper's ES specification: scenarios, measures, routing, the annual
   afeall conversion, timber bounds, zeroed regions and stress chains.
4. **GTAP ES passes** just_es and just_es_clean: the combined and annual afeall inputs of each, then the solve of
   every chain.
5. **Extraction:** extended-variable CSVs and the ES shocks gathered in `bio_results`.
6. **The paper** (`ngfs_pnas_tasks.py`), from this run only: the seven GDP tables, the SI data, then the figures and
   tables.

**The 2023 land cover SEALS starts from.** `run_ngfs_pnas.py` sets `p.base_year_lcov_source = 'release_database'`,
so the 2023 rows of `LCOV_extended.csv` are the land cover in the GTAP release database (`basedata.har`), as in the
paper's runs, and SEALS takes its first change (2023 to 2030) from them. The economy still starts from the initial
2023 solve, and every later year comes from the annual solves. The library default, `initial_solve`, takes the 2023
rows from the initial solve instead. `LCOV_extended_source.json` beside the table records the source, and a rerun
refuses to reuse a table built from the other one.

The scientific inputs are this repository's reviewed definitions and the shared `base_data`, and every result is
this project's own: none depends on the retired `ngfs_pnas` folder or on an archived project's results, and nothing
falls back to the supplied tables. The pinned libraries, the licensed GTAP data, GEMPACK and the Wine container
remain external requirements, as listed above.

### Names used in the ES settings

`configure_es_shocks` in `run_ngfs_pnas.py` sets these. Each is read by the pinned library named.

- **Solve passes** (the `shock_config` column; `gtappy_utils.scenario_identifier` names each chain). A row's first
  pass keeps the bare scenario name and each later pass gets a suffix, so `current_policies` has three chains:
  `current_policies` (just_cc), `current_policies_just_es` and `current_policies_just_es_clean`.
  - `just_cc`: the climate shocks only (crop yields and labour productivity).
  - `just_es`: the ecosystem-service shocks only, computed from the scenario's own SEALS land-use maps. The climate
    yield and labour shocks are left out (`climate_in_scenario` in `gtap_invest_tasks.py`), so this is not a
    climate-plus-ES run.
  - `just_es_clean`: also ES-only, with the same CMF template (`cmf_template_for_pass`), but the four map-based
    services (carbon, pollination, erosion, timber: `MAP_MEDIATED_ES_SERVICES`) are computed from the no-climate
    terrestrial maps (`noclimate`, or its `-esNN` stress twin; `es_source_scenario`). "Clean" means those maps only:
    fisheries is not map-based and keeps the scenario's own RCP shock, so not every climate influence is removed.
    The ES stress cuts are kept in both ES passes.
- **ES stress specifications** (`input_template/ngfs_pnas_es_stress_specs.csv`, three rows: es10, es20, es30 of
  `current_policies`). In each row `clean_source = noclimate` names the physical scenario whose unreduced maps the
  clean arm reads, and `clean_label` (for example `noclimate-es20`) names the derived ES reference with the same
  stress cut applied to those maps. A clean label is an ES table row, never a solver row or a separate map run
  (`derive_economic_scenarios`), so no extra map solve is needed for it.
- **The measure each service exports** (`p.es_shock_measure_by_service`). The column name alone does not define the
  number: each service computes its own, and the suffixes name the definition its table states, which the
  assemblers check before building shocks (`gtap_invest_functions`).
  - Terrestrial carbon, `shock_pct_v3`: per zone, `100 * (scenario[y] - baseline[2023]) / baseline[2023]`, the
    scenario's own trajectory from 2023. Its `shock_pct` instead compares with the nature-off baseline in the same
    year (`terrestrial_carbon_functions.dynamic_shock_rows`).
  - Timber, `shock_pct_v3` with `aboveground_carbon_summed_v1`: per region, from summed zone biomass,
    `100 * (sum of scenario[y] / sum of baseline[2023] - 1)` (`summed_shock_rows`).
  - Pollination, `shock_pct_v3` with `retained_value_v1`: in dollars, per zone,
    `100 * (scenario_paired[y] - baseline_paired[y]) / baseline_value[2023]`, where each paired value is the
    pollination value retained when that year's map is paired with the 2023 map, and the denominator is the
    unpaired 2023 value (`retained_value.annual_retained_rows`; this table writes the same number in `shock_pct`
    and `shock_pct_v3`). The `aoall` shock GTAP receives is built from the dollar change instead: allocated to the
    five pollinator-dependent sectors by their dependent value and divided by each sector's full baseline crop output
    (`gtap_invest_functions.pollination_retained_output_share`).
  - Erosion, `shock_pct` with `damage_area_8pct_v1`: an 8% productivity loss on severely eroding cropland, weighted
    by its share of valid cropland, `-100 * 0.08 * severe_crop_ha / valid_crop_ha` per zone, measured relative to its
    2023 level (`erosion_damage.productivity_level`).
  - Fisheries, `shock_pct`: from the CWoN table, keyed on the scenario's RCP.
- **`pollination_pairing = 'base_year'`:** each year's map is paired with the 2023 map on their common cropland, as
  above. Retained-value accounting refuses any other pairing (`pollination_tasks.py`; the alternative,
  `'same_year'`, pairs each scenario with the baseline map of the same year).
- **`afeall_feed_mode = 'annual_relative_factor'`:** each GTAP year starts from the previous year's solution, so the
  afeall shock fed in each year is that year's change relative to the previous one,
  `c(t) = 100 * ((1 + g(t)/100) / (1 + g(t-1)/100) - 1)` for a cumulative level `g` (in %) that is zero in 2023
  (`annual_relative_factor_conversion`). Feeding the cumulative level instead would impose it again every year.

## One scenario: Current Policies

```bash
python run_ngfs_pnas_current_policies.py
```

A demonstration for reviewers: the whole pipeline, from the licensed inputs to GDP numbers, with far fewer solves
than the full run. **It does not produce the paper's results.** It builds the full run's task tree, adds one task
(`current_policies_gdp` in `ngfs_pnas_tasks.py`), and sets `p.scenario_rows_kept` to four rows of the production
scenarios file, all global: the 2023 initial solve, the baseline, `current_policies`, and `noclimate` (whose land maps
the clean arm reads). That covers GTAP just_cc, SEALS, all five ES services, the just_es and just_es_clean passes of
`current_policies`, extraction, and three GDP tables with one figure, from the solves this project just made. The
figure and tables share one manifest, written last; a rerun reuses them only when every file matches it exactly.

It leaves out the other seven NGFS scenarios, the ES10/20/30 stress chains (their shocks are exported, not solved)
and the five paper tasks, which need all ten scenarios. The full run solves every one of them, the
stress chains in both arms. `run_project` keeps the rows only after every production check and all configuration
have run on the full rows (`ngfs_pnas_helpers.keep_scenario_rows`). Before any task runs, that check refuses a
changed production choice, a switched-off prerequisite task, a kept row that differs from the production file, a
missing or changed licensed GTAP release file, and (inside a Slurm job) a missing Wine container or GEMPACK licence
file. Its project, `<repository parent>/projects/ngfs_pnas_current_policies`, is separate from the full run's; fill its
machine settings the same way, and run it inside a cluster allocation as in [setup step 5](docs/setup.md). With the
settings `setup_stack.sh` writes, its two policy chains are submitted from the allocation as separate Slurm jobs;
step 5 gives their resources and how to keep them in the one job instead.

**What runs where.** The Python process that starts this file runs every task on the host's Python environment
(`cluster_setup/environment.lock.txt`): SEALS, the ES services, the shock assembly, extraction and the GDP tables.
Only the GEMPACK solves run inside the Apptainer Wine container (`wine.sif`), one `apptainer exec ... wine` call per
solved year (`gtappy_utils._run_sc_in_job`), with the Wine prefix and your licence from `provision_wine_prefix.py`.
The Python stack itself is not containerized.

## Figures and tables only

```bash
python run_paper_figures.py
```

```bash
python run_paper_tables.py
```

These build only the figures or the tables task and run no model task. They need the pinned stack (`stack_root`) and
the Python environment, but no `base_data`, GTAP data or GEMPACK licence. `p.paper_data_source` in each file chooses the tables:

- `'supplied'` (as shipped): `paper_figures/data/` and `paper_tables/authored/`. These hold the **earlier
  specification** that the 20261104 manuscript reports (target label `unstressed_clean_arm`: the clean arm without
  ES stress), checked against the numbers the manuscript states. They are not the stressed clean-arm results of
  this code, and every output is labelled `supplied`.
- `'computed'`: the tables a completed `run_ngfs_pnas.py` wrote in this project.

## Where results live

Everything is under `<project>/intermediate/`, one directory per task, named after the task:

| Directory | Contents | Written by |
|---|---|---|
| `gtap_runs/v12-s26-r50/<scenario>/<year>/` | each chain's CMFs and solution (SL4, UPD, SUM, VOL, WEL, log) | `gtap_runs`, the solve tasks |
| `extract_lcov_for_seals/v12-s26-r50/LCOV_extended.csv` | climate-only land cover by region, with its 2023 source in `LCOV_extended_source.json` | `extract_lcov_for_seals` |
| `stitched_lulc_simplified_scenarios/` | the SEALS maps by scenario and year | `stitched_lulc_simplified_scenarios` |
| `es_shocks/`, `es_shock_export/` | each service's shock CSVs, and the exported set | the service task groups, `es_shock_export` |
| `combined_afeall_<pass>/`, `annual_afeall_inputs_<pass>/` | each pass's afeall shock HARs, as levels and year on year | the assemblers |
| `econ_results/`, `bio_results/` | extracted variables, the shocks fed in | extraction tasks |
| `paper_gdp_tables/` | the seven GDP tables | `paper_gdp_tables` |
| `paper_si_data/`, `paper_s3_6_data/` | the SI figure data | `paper_si_data`, `paper_s3_6_data` |
| `paper_figures/<source>/`, `paper_tables/<source>/` | the paper's figures and tables, `<source>` = `computed` or `supplied`; `computed` tables add SI Tables S6-S8, drawn from the two directories below | `paper_figures`, `paper_tables` |
| `paper_s6_tables/`, `paper_s7_s8_tables/` | SI Tables S6 (2023 sector shares of GDP, from the baseline's SUM file) and S7-S8 (2050 sector output and exports, GDP expenditure components; these need all ten just_es chains) | `paper_s6_tables`, `paper_s7_s8_tables` |

`paper_s3_6_data` and `paper_si_data` in `ngfs_pnas_tasks.py` define their input paths directly, each beside a
comment naming the task that writes it. `configure_computed_sources` (the GDP tables' sources) and the shared source
checks are in `ngfs_pnas_helpers.py`. Each paper task writes `<task>_manifest.json`, a record of the inputs it read
and the outputs it wrote, with sha256. A rerun reuses outputs only when the record matches, and a
directory with outputs but no manifest is refused as incomplete.

## Checks and validation

**Checks that ship with the code:**
- **At startup** (`ngfs_pnas_helpers`), the run refuses library code at other commits or with tracked edits, a locked
  project file or definition that differs from its sha256 in `ngfs_pnas_lock.csv`, and any configuration but the
  global production one.
- **On resume** (`guard_run_definitions`), it refuses outputs computed from other scenario or stress definitions.
- **The paper tasks** read only this project's own complete outputs, and their manifests (above) refuse stale or
  partial results.

**Validation status:**
- **Not yet passed:** the full global run end to end. Its parts are being checked on the cluster one pass at a time
  against the archived maintained run, starting with the baseline chain.
- **The supplied tables** reproduce the submitted manuscript's numbers: the 29 numbers that the main text states for
  Figures 2 to 4 agree with the submitted text at their stated precision. This checks stated values, not whole
  figures. The supplied tables are not evidence that this code's stressed clean-arm results match the submitted
  results.
- Development regression checks are kept outside this repository.

## Files

| File | Role |
|---|---|
| `run_ngfs_pnas.py` | The project: `build_task_tree`, `configure_es_shocks`, `run_project`, `create_project`. |
| `run_ngfs_pnas_current_policies.py` | The one-scenario demonstration: the same tree on four rows, plus `current_policies_gdp`. Not the paper's results. |
| `run_paper_figures.py`, `run_paper_tables.py` | The same project building only the figures or the tables task. |
| `ngfs_pnas_tasks.py` | The paper tasks and where each reads. |
| `ngfs_pnas_gdp_tables.py`, `ngfs_pnas_sector_tables.py`, `ngfs_pnas_si_figures.py`, `ngfs_pnas_figures.py`, `ngfs_pnas_tables.py` | The GDP extraction, Tables S6-S8, the SI data and the renderers. |
| `ngfs_pnas_helpers.py` | Startup checks (placement, settings, pins, locked files, global configuration) and single-stage run selections. |
| `ngfs_pnas_lock.csv` | The five library pins and the sha256 of every locked definition and project module. |
| `input_template/` | Scenario, ES stress, parameter and output definitions, and the machine settings template. |
| `paper_figures/`, `paper_tables/` | The supplied tables and images, with their inventories and provenance. |
| `cluster_setup/`, `docs/setup.md` | Staging the pinned stack, the Wine prefix and the data checks on a cluster. |
| `docs/assumptions_and_sensitivity.md` | Assumptions, effective parameters and proposed (unrun) sensitivity cases. |
