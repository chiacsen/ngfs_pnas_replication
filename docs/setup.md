# Setup and External Data Requirements

This document describes how to stage the five pinned shared libraries, environment, and external
data the NGFS-PNAS project needs, without relying on the old `ngfs_pnas` checkout.

**Attribution.** The files in `cluster_setup/` are derived from `ngfs_pnas` at commit
`727af0a3ef12e5431fedd32226bc7cdeb24c50f8` (MIT licence, copyright (c) 2026 Justin Johnson) and
adapted to this self-contained package. `environment.lock.txt` and `expected_inputs.csv`
are carried verbatim from `727af0a`.

**Status:** see [Status in the README](../README.md); the full global replication is not yet verified end to end.
- Several locked commits in `cluster_setup/REPOSITORIES.lock` and `ngfs_pnas_lock.csv` exist only
  as local candidates and have not yet been published to public GitHub remotes. A fresh remote clone
  cannot retrieve unpublished commits yet.
- Full clone-to-results reproduction has not been verified.
- Safety of deleting the old `ngfs_pnas` project directory is not claimed until independent
  absence checks confirm all runtime and test paths succeed without it.

---

## 1. Required Directory Layout

| Variable | Purpose | Notes |
|---|---|---|
| `NGFS_STACK_ROOT` (setup only) | Tree holding the five pinned shared libraries | Must use the exact `stack_path` layout below; recorded as `stack_root` in the project's settings file |
| `BASE_DATA` (setup only) | Shared geospatial, crop, land, and GTAP data tree | External to Git; read-only; recorded as `base_data_dir` |
| project directory | `<repository parent>/projects/ngfs_pnas` (`input/`, `intermediate/`, `output/`) | Fixed by `ngfs_pnas_helpers.project_dir_for`, not a setting; never put symlinks in `input/` |

These variables are read by `setup_stack.sh` only. The run files read `stack_root` and `base_data_dir` from
`<project>/input/ngfs_pnas_machine_parameters.csv`, which setup fills.
| `SCRATCH` | Fast scratch root for `wineprefix/` and temporary files | One word (no spaces, `,`, `:`, or `%`) |
| `GTAP_SC_WINE_SIF` | Path to tested Apptainer Wine container (`wine.sif`) | Required on Linux/MSI for GEMPACK solves |

Expected five-library layout under `NGFS_STACK_ROOT` (matching `cluster_setup/REPOSITORIES.lock` and
`ngfs_pnas_lock.csv`):

```text
<NGFS_STACK_ROOT>/
  hazelbean/hazelbean_dev/          # 255ec64b26f7d0d1a569ec6a475a563755291c3c (public, CC BY-NC-SA 4.0)
  seals/seals_dev/                  # c007e65ee3723d1ea5ef2ce6bf6a05f20adca5c1 (public, MIT; repo jandrewjohnson/seals)
  gtappy/gtappy_dev/                # 0555dea50cce3a9fcd499666ed27651185bcdfca (private, CC BY-NC-SA 4.0 with contributor licence agreement)
  global_invest/global_invest_dev/  # 1aadd8fdda45563a8ff2d3df43c4936b959dda7a (public, MIT)
  gtap_invest/gtap_invest_dev/      # b5fed7f7a178c8c219819202603ffc262fb5bbec (private, CC BY-NC-SA 4.0 with contributor licence agreement)
```

---

## 2. External Data, Licensed Assets, and Remaining Dependencies

This repository contains no source data, binaries, licences, or credentials.

### Licensed and restricted external assets (obtain separately)
1. **GTAP database and model release** (`BASE_DATA/gtappy/cge_releases/gtapv7-aez-rd/`),
   including the compiled GTAP model executable `mod/gtapv7-aez-rd.exe`, licensed separately by its
   provider. `gtapv7-aez-rd` names the model rather than the database release. The held aggregation
   `data/v12-s26-r50` records release `v12`, reference year 2023, dated February 2026 in its `DREL`
   set (which does not establish the executable build date), and `cluster_setup/expected_inputs.csv`
   fixes the exact bytes. The results here are tied to those files: another GTAP release or
   aggregation has different base flows and produces a different model. Access rights to these exact
   files come from the data provider. Public archives ([GTAP Data Base Archives](https://gtap.agecon.purdue.edu/databases/archives.asp))
   provide unrestricted releases at least two versions old, which are different data, and the
   [GTAP 12 Data Base Terms and Conditions](https://gtap.agecon.purdue.edu/databases/documents/GTAP12DataBase_TermsConditions.pdf)
   restrict redistribution of large aggregations (no distribution permission for these files is
   established here).
2. **GEMPACK** and your own GEMPACK licence (`licen.gem`), licensed separately by its provider.
   Never commit or share `licen.gem`. Installing GEMPACK does not by itself grant a licence, nor
   does it grant rights to the GTAP data in item 1: users must supply an appropriate GEMPACK licence
   for large models, and whether a given licence type covers this model has not been checked here.
   Running the supplied precompiled executable needs no Fortran compiler (see the
   [GEMPACK manual](https://www.copsmodels.com/gpmanual.htm), sections 1.6.5 to 1.6.6).
3. **Tested Wine container** (`wine.sif`, SHA-256
   `a2b160c76195140ebc47482eb33bb104fc4f2b25949b6f820c888996a7892301`, 814,735,360 bytes, `wine-11.0`).
   Its recorded build recipe is only `bootstrap: docker` / `from: tobix/wine:stable`, so the build added no
   project files or commands. Its labels record an Apptainer 1.5.0 build on
   14 August 2026 of the upstream `webcomics/wine-docker` image (revision
   `e478c98575292cfd0f6655a9fb2ace8757236e5f`, base `sha256:cb052df8a0ec3e697f6a9631de391bf67cc1749a9c536b59b1e4167d6bf71150`).
   The `stable` tag moves and a rebuild is not byte-identical, so building your own from that tag gives a
   different SHA-256, which `provision_wine_prefix.py` and `setup_stack.sh` refuse: you need a copy of this
   exact file. It is not available for download: obtaining it awaits an approved recipient-access route. It is
   held with an inventory of its 551 Debian packages, all 337 copyright notices, the upstream sources of its 239
   source packages, and `SHA256SUMS.txt` for every asset (README, "What you supply", shows the check of a supplied
   copy). Assembling those sources and notices is not a legal clearance, and it does not prove that they
   rebuild this exact binary.
4. **PIK MAgPIE NGFS land-use projections**, delivered for project use under provider terms.
5. **May 2024 EarthStat crop harvested-area and climate-yield delivery** (`BASE_DATA/crops/earthstat/`),
   obtained as a project delivery with no public download route recorded.
6. **Shared `base_data` tree**: `cluster_setup/expected_inputs.csv` records 385 files with SHA-256
   hashes. This manifest is **partial**: sources are recorded for 24 files (23 crop harvested-area
   rasters and `wine.sif`), and the `license` column is blank for all rows (blank means unknown,
   not unrestricted).

### Handing the inputs to a licensed user

The full-model run starts from no existing project outputs, not from no external data. A licensed recipient
supplies, read-only, the `base_data` tree that `cluster_setup/expected_inputs.csv` describes (exact paths and SHA-256
there), plus `wine.sif`, and checks it with `verify_data_requirements.py` (section 3). They do not need to rebuild
the provider datasets or calibration inputs from raw sources. The files group as follows (row counts from the
manifest; no dataset bytes are changed here):

| Inputs (path under `BASE_DATA`) | Rows | Read by | Obtained as |
|---|---:|---|---|
| `wine.sif` (root `runtime`) | 1 | GEMPACK solves under Wine | the tested image, item 3 above |
| `gtappy/cge_releases/gtapv7-aez-rd/` | 15 | GTAP solves, `land_share_table`, labour shocks | the licensed GTAP-AEZ release, item 1 above |
| `crops/earthstat/` (harvested areas and climate yields) | 161 | `crop_yield_from_cc` | the May 2024 project delivery, item 5 above |
| `crops/cropgrids/` (CROPGRIDS-to-GTAP crop crosswalk) | 1 | `pollination_zone_sector_values` | the `base_data` tree (not established as part of the May 2024 delivery) |
| `global_invest/pollination/` | 161 | `pollination_zone_sector_values`, `pollination_shock` | the `base_data` tree |
| `iams/` (MAgPIE NGFS projections, GSAT trajectories) | 9 | SEALS coarse change, the afeall conversion | the provider delivery, item 4 above |
| `seals/`, `lulc/esa/`, `pyramids/` | 22 | SEALS (base land use, regressors, trained coefficients, cell areas) | the `base_data` tree |
| `global_invest/erosion/`, `soil/` | 5 | `erosion_sdr` | the `base_data` tree |
| `global_invest/terrestrial_carbon/` | 4 | terrestrial carbon, timber | the `base_data` tree |
| `cartographic/ee/`, `gtap_invest/region_boundaries/` | 6 | region and AEZ zoning | the `base_data` tree |

**How the full run obtains them.** Before its parameters load, `run_project` checks every `base_data` row of
`cluster_setup/expected_inputs.csv` (itself locked in `ngfs_pnas_lock.csv`) by exact path, letter case and SHA-256.
- A file present with the recorded bytes is used as it is, with no network access. A file with other bytes stops the
  run and is never overwritten.
- A missing file is obtained in this order, and kept only if its letter case and SHA-256 match the manifest:
  1. your configured shared data roots, read locally;
  2. the open base data store at https://data.teemlabs.org, when its latest release catalogues the file with the
     recorded SHA-256 (a different catalogued version is refused, never substituted);
  3. for a file the store cannot give exactly, or whose store download fails, ProjectFlow's `p.get_path` cloud bucket
     route (the default bucket without credentials, or the `input_bucket_name` bucket with the service-account key
     file at `data_credentials_path` when an owner has given you access), tried until it fails once in a run.

  Store downloads start only when every other missing file is in hand. Otherwise the run stops before them, with
  counts by cause and the first ten files named with their SHA-256 and where to place them.
- The 15 GTAP release files and the seven MAgPIE projection NetCDFs (`iams/cell.land_*.nc`) are never requested:
  place them by hand from your licensed or provider delivery.

Most files cannot be downloaded in their recorded versions yet. On 30 December 2026 the store's latest release
(2026.12.03.4) held 1 of the 362 files this route may request with the recorded bytes; 20 were catalogued with other
bytes and 341 were not catalogued at their paths (which does not show they exist nowhere). Anonymous requests to the
default bucket have been refused. So for now place each missing file by hand at its manifest path under `BASE_DATA`
and check the tree with `verify_data_requirements.py` (section 3). A private reviewer link for the MAgPIE NetCDFs is proposed but awaits the
provider's permission and has not been created; if it is, it is supplied with the review materials, not here.

What this does not yet establish:
- The manifest is partial. A task may resolve a file at run time that is not among these 385. A successful run
  alone does not establish the complete list: a clean-project run, with the inputs it resolves at run time reconciled
  against this manifest, must confirm any additional requirements, and clone-readiness is not claimed before then.
- Blank source, version, access and licence fields mean the record is incomplete here. They say nothing either way
  about usage rights, and this document draws no redistribution conclusion.
- That no retired project's outputs are read rests on the earlier bounded independence test and source review,
  not on a complete inventory of runtime inputs.

The supplied-table runs need none of `BASE_DATA`, the GTAP data or a GEMPACK licence, but they do import the pinned
stack, so they need the five libraries and the Python environment. `requirements-figures.txt` alone covers only the
drawing functions called directly (`ngfs_pnas_figures.run_paper_figures`, `ngfs_pnas_tables.run`).

---

## 3. Setup Steps (MSI / Linux x86-64)

`cluster_setup/environment.lock.txt` carries `linux-64` build strings and installs only on Linux
x86-64. Steps 1 and 2 require only a standard-library Python 3.6+ interpreter (`NGFS_BOOTSTRAP_PYTHON`,
default `python3`).

1. **Provision the Wine prefix** (on a node with `apptainer` on `PATH`, into a brand-new `SCRATCH`):
   ```bash
   python3 -I -B cluster_setup/provision_wine_prefix.py \
     --sif /path/to/wine.sif \
     --licence /path/to/licen.gem \
     --scratch "$SCRATCH"
   ```
   This verifies the `wine.sif` SHA-256, builds `$SCRATCH/wineprefix`, and copies your licence
   owner-only (`0600`) to `$SCRATCH/wineprefix/drive_c/GP/licen.gem`. The licence is the only GEMPACK
   file the prefix needs: the solve runs the precompiled model executable from your own
   `BASE_DATA/gtappy/cge_releases/gtapv7-aez-rd/mod/`. `setup_stack.sh` later refuses an image whose
   SHA-256 differs.

2. **Verify the partial external input manifest** (no model imports required):
   ```bash
   python3 cluster_setup/verify_data_requirements.py \
     --expected cluster_setup/expected_inputs.csv \
     --root base_data="$BASE_DATA" \
     --root runtime="$(dirname "$WINE_SIF")"
   ```
   Optionally record a metadata-only fingerprint of `BASE_DATA`:
   ```bash
   python3 cluster_setup/verify_data_requirements.py --fingerprint --base-data "$BASE_DATA"
   ```

3. **Stage the five shared libraries, environment, and Cython extensions:**
   ```bash
   NGFS_STACK_ROOT="$SCRATCH/code_tree" \
   BASE_DATA="$BASE_DATA" \
   GTAP_SC_WINE_SIF="$WINE_SIF" \
   ACCOUNT="$YOUR_ACCOUNT" \
   bash cluster_setup/setup_stack.sh
   ```
   - `setup_stack.sh` requires Linux `x86_64` (`environment.lock.txt` pins `linux-64` builds) and
     refuses other platforms before downloading or mutating anything. `bash cluster_setup/setup_stack.sh --check-lock-only`
     remains portable across platforms.
   - Pre-existing repositories under `NGFS_STACK_ROOT` are never switched in place: if a
     pre-existing checkout is dirty or its `HEAD` differs from `REPOSITORIES.lock`, `setup_stack.sh`
     refuses immediately. Use an owner-approved deployment already at the pinned commits rather
     than creating a second developer clone or worktree.
   - For private repositories (`gtappy_dev`, `gtap_invest_dev`), export a
     read-only `GITHUB_TOKEN` (used via a temporary `0600` credential store and deleted on exit).
   - `hazelbean_dev` and `seals_dev` ship `.pyx` sources and require a C compiler; `setup_stack.sh`
     runs `python setup.py build_ext --inplace` in both repositories and verifies that both compiled
     extensions import from inside `NGFS_STACK_ROOT`.
   - `setup_stack.sh` writes `$NGFS_STACK_ROOT/ngfs_env.sh` (the environment only), configures the
     project (`<project>/input/ngfs_pnas_parameters.csv` and `ngfs_pnas_machine_parameters.csv` from
     `input_template/`), and writes `$NGFS_STACK_ROOT/STAGED_OK`. It refuses a `PROJECT` other than the
     run file's own. It never submits Slurm jobs. Then run the model as step 5 describes.

4. **Configure machine keys directly** (optional, before or without `setup_stack.sh`):
   ```bash
   python3 cluster_setup/setup_config.py --project "<repository parent>/projects/ngfs_pnas" \
     --set sc_ssh_host=agate --set sc_scratch="$SCRATCH" \
     --set sc_slurm_account="$YOUR_ACCOUNT" --set sc_slurm_partition=agsmall \
     --set sc_env_dir="$ENV_DIR" --set sc_proj_data="$ENV_DIR/share/proj" \
     --set sc_base_data_dir="$BASE_DATA"
   ```

5. **Run the full model inside a cluster allocation, not on a login node.** SEALS, the ES service
   models and the raster steps run in the Python process that starts `run_ngfs_pnas.py`, so that
   process must run on a compute node. Inside a Slurm allocation (`SLURM_JOB_ID` set), the GTAP solves
   also run in that job (`gtappy_utils.solve_gtap_cmf`). Source the staged environment and call the
   unchanged run file, for example:
   ```bash
   : "${NGFS_JOB_ACCOUNT:?}" "${NGFS_JOB_PARTITION:?}" "${NGFS_JOB_CPUS:?}" "${NGFS_JOB_MEM:?}" \
     "${NGFS_JOB_TIME:?}" "${NGFS_REPO:?}" "${NGFS_STACK_ROOT:?}"
   export NGFS_REPO NGFS_STACK_ROOT
   sbatch --export=ALL --account="$NGFS_JOB_ACCOUNT" --partition="$NGFS_JOB_PARTITION" --nodes=1 \
     --ntasks=1 --cpus-per-task="$NGFS_JOB_CPUS" --mem="$NGFS_JOB_MEM" --time="$NGFS_JOB_TIME" <<'EOF'
   #!/usr/bin/env bash
   set -e
   source "$NGFS_STACK_ROOT/ngfs_env.sh"
   cd "$NGFS_REPO"
   exec python run_ngfs_pnas.py
   EOF
   ```
   Every value is yours to supply, and nothing is submitted if one is unset. The job script runs under
   Bash, because `ngfs_env.sh` installs the micromamba Bash hook, and it reads both paths from the
   exported environment when the job starts, so paths with spaces or quotes need no escaping.
   Resources are site-specific: no full global run has completed through this package, so no measured
   memory or walltime is available, and stage allocations used so far are requests, not measured use.
   - **Chain jobs.** When the allocation has `sbatch` on `PATH` and the project's `sc_env_dir` (or
     `GTAP_SC_ENV_DIR`) names the environment, the policy chains are submitted as separate Slurm jobs
     from inside the allocation (`gtap_invest_tasks.can_fan_out_chains`), using the `sc_slurm_*`
     settings in `<project>/input/ngfs_pnas_parameters.csv`. `setup_stack.sh` writes `sc_env_dir`, so
     this is the default, for the full run (nine policy chains in the climate pass) and for Current Policies
     (two, `current_policies` and `noclimate`; the ES passes apply the same test to the same rows). Each chain job
     requests `sc_slurm_account` and `sc_slurm_partition`, and `sc_slurm_mem`, `sc_slurm_cpus` and
     `sc_slurm_time`, which setup leaves blank, so the pinned gtappy defaults apply: 16G, 4 CPUs,
     24:00:00, and a whole node each (`--exclusive`, unless `sc_slurm_exclusive` is `no`).
     `sc_max_concurrent_chains` (setup writes 1) caps how many run at once. These are requests, not
     measured needs.
   - **Chains inside the job instead.** `sc_env_dir` must be blank and `GTAP_SC_ENV_DIR` unset. After
     setup, run `python3 cluster_setup/setup_config.py --project <project> --set sc_env_dir= --set sc_proj_data=`,
     or blank them by hand in `<project>/input/ngfs_pnas_parameters.csv`. Rerunning `setup_stack.sh`
     writes them again.
   - **Exercised so far:** only the in-job path, with the project's `sc_env_dir` blank and
     `GTAP_SC_ENV_DIR` unset, in the Current Policies climate-pass solves. The default multi-chain
     execution with separate chain jobs has not been validated.

---

## 4. Local Setup Notes (macOS / Non-Linux Workstations)

- **Figures and tables only** (no model stack, no GTAP/GEMPACK, no Linux lock required): install
  `requirements-figures.txt` (Python 3.13, NumPy, pandas, matplotlib) and call the drawing functions
  (`ngfs_pnas_figures.run_paper_figures`, `ngfs_pnas_tables.run`) directly. The variants
  `run_paper_figures.py` and `run_paper_tables.py` use the pinned environment, but run no model task and need no
  `base_data` or GEMPACK.
- **Model stack on macOS / non-Linux:** `cluster_setup/environment.lock.txt` cannot be resolved
  directly on macOS because it pins `linux-64` builds. Create a local conda-forge Python 3.13
  environment with matching geospatial/scientific packages, stage the five repositories under
  `NGFS_STACK_ROOT` in the layout above, and compile the Cython extensions in
  `hazelbean/hazelbean_dev` and `seals/seals_dev` with `python setup.py build_ext --inplace`.
  GEMPACK/Wine cluster solves require Linux x86-64 with Apptainer.
- **Solving on Windows with your own GEMPACK:** the pinned `gtappy` includes code paths for running
  the executable directly on Windows (`local_windows`, when `gempack_dir` is set) or on a Windows
  machine over ssh (`vm_windows`). Neither route is exercised by this replication's tests or
  recorded runs, the environment lock does not install on Windows, and current replication
  validation uses the Linux/Wine cluster route above. Treat any Windows setup as unvalidated.

---

## 5. What Is Included vs Excluded in `cluster_setup/`

Included (`cluster_setup/DISTRIBUTION.txt`):
- `REPOSITORIES.lock` (five pinned shared libraries only; no `ngfs_pnas` row)
- `environment.lock.txt` (verbatim from `ngfs_pnas` `727af0a`)
- `expected_inputs.csv` (385-file partial manifest from `ngfs_pnas` `727af0a`, verbatim except one row: `seals/static_regressors/travel_time_to_market_mins.tif` records the current bytes after a header-only NoData tag repair on 2026-11-19; the pinned SEALS allocation reads this raster's raw full-resolution pixel values and does not use its NoData tag, statistics or overviews; the row's `identity_basis` gives the superseded hash. A full comparison of all 8,398,080,000 values and of the geometry of the original and current files found them identical (MSI job 11747308))
- `verify_data_requirements.py` (standalone manifest verification and `base_data` fingerprinting)
- `provision_wine_prefix.py` (Wine prefix and GEMPACK licence provisioning)
- `setup_config.py` (package-owned `input_template/ngfs_pnas_parameters.csv` configuration helper)
- `write_code_manifest.py` (`STAGED_OK` manifest generator for staged repositories and `.so` files)
- `setup_stack.sh` (five-library clone, environment, Cython build, config, and manifest staging)

Intentionally excluded:
- Old `ngfs_pnas` cluster stage wrappers (`stages/run_ngfs_pnas_*.py`) and Slurm launcher templates
  (`launchers/*.sbatch`, `render_launchers.py`, `validate_task_tree.py`, `validate_run.py`). Those
  belonged to the old multi-leg `ngfs_pnas` operational runner; project orchestration is maintained
  in this package.

---

## 6. Remaining Unverified Portions

1. **Public remote clonability:** Unpublished candidate commits in `REPOSITORIES.lock` and
   `ngfs_pnas_lock.csv` cannot be cloned from GitHub until published.
2. **End-to-end clone-to-results reproduction:** No fresh clone-to-results global run has completed
   through this package.
3. **Old `ngfs_pnas` deletion safety:** Not established until independent absence checks verify the
   package without the old `ngfs_pnas` checkout present.
4. **Input completeness and licences:** `expected_inputs.csv` is partial (385 files) and carries no
   licence entries; runtime inputs resolved inside tasks are not exhaustively inventoried.
5. **Wine prefix execution:** `provision_wine_prefix.py` checks structure only; network independence
   of the build, GEMPACK licence validity, and numerical equivalence of solves require a solve check.
   One cluster test of this script has been recorded. It built a fresh prefix from the tested image and
   passed the structural checks. One annual solve then ran with that prefix. All 37 numeric headers of its
   updated database (662,801 values) equal the recorded result exactly, including raw land cover (`LCOV`,
   6,300 cells) and harvested area (`AREA`, 7,200 cells), without the Python land-cover repair. Two
   character headers (`XXCD`, `XXHS`) differ, so the files are not byte-identical, and the solution file
   was not compared variable by variable. The source image was unchanged, and the solver left no running
   process. GEMPACK printed licence warnings during that run. This covers one year. It does not show that
   the paper's results are reproduced, and it does not establish network independence or licence validity.
6. **Wine container delivery:** no approved recipient-access route for `wine.sif` exists yet, so an outside
   recipient cannot obtain the tested image.
