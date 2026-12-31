# Notice

**Derived material.** From `ngfs_pnas` at commit 727af0a3ef12e5431fedd32226bc7cdeb24c50f8, which is MIT
licensed, copyright (c) 2026 Justin Johnson:
- copied unchanged from its `input_template/` into `input_template/`: the `ngfs_pnas_*` scenarios, ES stress,
  parameters and outputs files, `cmf/policy_noclimate.cmf` and `raw_dependencies/*.csv` (its figures, sections and
  figure-descriptions files fed only the general model report and are not included);
- adapted: `run_ngfs_pnas.py`, from its `run_ngfs_pnas.py`. `build_task_tree` registers each library task explicitly
  (the same tasks, order, parents and flags as the `gtap_invest` blocks the original called, except the general model
  report block, which is left out so the paper needs no visualization library) and adds the paper tasks;
  `ngfs_service_runs` is imported as `ngfs_pnas_helpers`; `create_project` reads the project directory and this
  machine's settings from `ngfs_pnas_helpers` instead of the environment, and refuses unpinned library code,
  changed project files and non-global configurations before anything is built, and passes the optional
  `gtap_extraction_cache_dir`, `input_bucket_name` and `data_credentials_path` machine settings to the libraries;
  `run_project` sets `base_year_lcov_source` to `release_database`, the 2023 land cover SEALS starts from; the missing
  `base_data_dir`
  message omits the retired command-line flag; the pollination zone-sector parameter checks
  (`configure_pollination_zone_sector_values`, and `parameter_flag`, formerly `_parameter_flag`) moved unchanged to the first part of
  `ngfs_pnas_helpers.py`; comments are shortened. Every other function body is unchanged;
- adapted: the second part of `ngfs_pnas_helpers.py`, from `ngfs_service_runs.py`, function bodies unchanged; its
  model report stage (`build_report_tree`, `require_report_inputs` and their helpers) is left out;
- derived from its `cluster_setup/` and adapted to this package: the files in `cluster_setup/`
  (`environment.lock.txt` carried verbatim; `expected_inputs.csv` carried verbatim except one row), as `docs/setup.md` states.

`LICENSE` is ngfs_pnas's licence, carried unchanged. The package no longer depends on an ngfs_pnas checkout.

**New in this package:** `run_paper_figures.py`, `run_paper_tables.py`, `ngfs_pnas_tasks.py`, the startup and paper-source
checks in the first part of `ngfs_pnas_helpers.py`, `ngfs_pnas_lock.csv`, the GDP extraction (`ngfs_pnas_gdp_tables.py`), the
figure redraw (`ngfs_pnas_figures.py`, `ngfs_pnas_si_figures.py`, `paper_figures/`), the table reproduction
(`ngfs_pnas_tables.py`, `paper_tables/`), `docs/setup.md` and this documentation. The figure and table files are
described in `paper_figures/README.md` and `paper_tables/README.md`. This work is contributed by Chiara Colesanti
Senni. It is offered
under the same MIT licence as the material it derives from. No other licensing decision is made here.

**Model attribution is unchanged.** The model code, and its copyright and licences, belong to the
owners of each dependency listed below, as stated in their own repositories.

**Dependencies are not included.** Each is used at the commit in `ngfs_pnas_lock.csv` and keeps its own licence:

| Repository | Licence (in its own tree) |
|---|---|
| seals_dev | MIT |
| global_invest_dev | MIT |
| hazelbean_dev | Creative Commons Attribution-NonCommercial-ShareAlike 4.0 |
| gtappy_dev | Creative Commons Attribution-NonCommercial-ShareAlike 4.0, with a contributor licence agreement |
| gtap_invest_dev (GTAP-InVEST) | Creative Commons Attribution-NonCommercial-ShareAlike 4.0, with a contributor licence agreement |

The GTAP database, GEMPACK and the PIK MAgPIE projections are licensed separately by their providers,
and this package does not redistribute them.
