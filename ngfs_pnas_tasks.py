"""The paper's tasks: the seven GDP tables, the SI data and Tables S6-S8, and the paper's figures and tables.

p.paper_data_source says what they read, and the two never mix:
  - 'computed' (run_ngfs_pnas.py): this project's own results, and base_data.
  - 'supplied' (run_paper_figures.py, run_paper_tables.py): the tables bundled in paper_figures/data and
    paper_tables/authored. They are the earlier specification (unstressed clean arm, the 20261104 manuscript), not
    the stressed clean-arm results. No model task runs.

Each task names its input paths, and the task that writes each one, before its run guard. Inside the guard the
checks in ngfs_pnas_helpers ("the paper's sources") refuse anything outside this project or incomplete. The
computations are in ngfs_pnas_gdp_tables.py, ngfs_pnas_sector_tables.py, ngfs_pnas_si_figures.py, ngfs_pnas_figures.py and ngfs_pnas_tables.py.

Manifests. Each task writes <task>_manifest.json beside its outputs: a record of the inputs it read and the outputs it
wrote, with sha256. A rerun reuses the outputs only when the record matches exactly; a directory holding outputs but
no manifest is refused as incomplete; a reader re-checks every output against the manifest before using it.
"""
import os

import ngfs_pnas_gdp_tables
import ngfs_pnas_helpers as helpers


def paper_gdp_tables(p):
    """The seven GDP tables (ngfs_pnas_gdp_tables.paper_gdp_tables), into this task's directory.

    Inputs ('computed'): the baseline and the 20 ES chains under <gtap_runs>/<aggregation>, solved by
    solve_gtap_scenarios and solve_gtap_scenarios_es_passes. Any other caller sets the sources itself.
    """
    if hasattr(p, 'gtap_runs_dir') and hasattr(p, 'aggregation_label'):
        p.paper_results_gtap_runs_root = os.path.join(p.gtap_runs_dir, p.aggregation_label)
    if p.run_this and helpers.paper_data_source(p) == 'computed':
        helpers.configure_computed_sources(p)
    return ngfs_pnas_gdp_tables.paper_gdp_tables(p)


def paper_si_data(p):
    """SI Figures S.3.1, S.3.2, S.3.3 and S.3.5 data, into this task's directory."""
    interm = getattr(p, 'intermediate_dir', os.path.join(p.project_dir, 'intermediate'))
    gtap_root = os.path.join(getattr(p, 'gtap_runs_dir', os.path.join(interm, 'gtap_runs')), getattr(p, 'aggregation_label', 'v12-s26-r50'))
    # Written by combined_afeall_just_cc: the just_cc shock levels.
    p.paper_si_just_cc_levels_dir = os.path.join(interm, 'combined_afeall_just_cc', 'combined_afeall')
    # Written by the baseline solve (solve_gtap_scenarios), else by the first current_policies just_es year
    # (solve_gtap_scenarios_es_passes): the 2023 SUM file.
    sum_y2023_har_paths = (
        os.path.join(gtap_root, 'baseline_ignore_dependencies', '2024', 'baseline_ignore_dependencies-SUM_Y2023.har'),
        os.path.join(gtap_root, 'current_policies_just_es', '2024', 'current_policies_just_es-SUM_Y2023.har'))
    # Written by annual_afeall_inputs_just_es: the year-on-year ES shocks.
    p.paper_si_annual_just_es_dir = os.path.join(interm, 'annual_afeall_inputs_just_es', 'just_es')
    # Staged by create_project. MAgPIE inputs for S.3.5 come from base_data_dir.
    p.paper_si_scenarios_csv_path = os.path.join(p.project_dir, 'input', 'ngfs_pnas_scenarios.csv')
    if not p.run_this:
        return p
    if helpers.paper_data_source(p) != 'computed':
        raise SystemExit('REFUSING: paper_si_data reads this project\'s own outputs, so it runs only for computed data')
    import ngfs_pnas_si_figures
    helpers.configure_si_data_sources(p, p.paper_si_just_cc_levels_dir, gtap_root, sum_y2023_har_paths,
                                      p.paper_si_annual_just_es_dir, p.paper_si_scenarios_csv_path)
    p.paper_si_data_manifest = ngfs_pnas_si_figures.prepare_si_data(
        just_cc_levels_dir=p.paper_si_just_cc_levels_dir,
        sum_y2023_har_path=p.paper_si_sum_y2023_har_path,
        annual_just_es_dir=p.paper_si_annual_just_es_dir,
        scenarios_csv_path=p.paper_si_scenarios_csv_path,
        base_data_dir=p.base_data_dir,
        output_dir=p.cur_dir,
    )
    return p


def paper_s3_6_data(p):
    """SI Figure S.3.6 Panel A tables and Panel B display grid, into this task's directory."""
    interm = getattr(p, 'intermediate_dir', os.path.join(p.project_dir, 'intermediate'))
    # Written by extract_lcov_for_seals: the climate-only (just_cc) land cover by region.
    lcov_dir = getattr(p, 'extract_lcov_for_seals_dir', os.path.join(interm, 'extract_lcov_for_seals'))
    p.paper_s3_6_lcov_path = os.path.join(lcov_dir, getattr(p, 'aggregation_label', 'v12-s26-r50'), 'LCOV_extended.csv')
    # Written by stitched_lulc_simplified_scenarios: lulc_esa_seals7_*_magpie_<scenario>_2050.tif for
    # current_policies and net_zero.
    p.paper_s3_6_map_dir = os.path.join(interm, 'stitched_lulc_simplified_scenarios')
    if not p.run_this:
        return p
    if helpers.paper_data_source(p) != 'computed':
        raise SystemExit('REFUSING: paper_s3_6_data reads this project\'s own outputs, so it runs only for computed data')
    import ngfs_pnas_si_figures
    helpers.configure_s3_6_sources(p, p.paper_s3_6_lcov_path, p.paper_s3_6_map_dir)
    p.paper_s3_6_data_manifest = ngfs_pnas_si_figures.prepare_s3_6_data(
        lcov_path=p.paper_s3_6_lcov_path,
        cp_map_path=p.paper_s3_6_cp_map_path,
        nz_map_path=p.paper_s3_6_nz_map_path,
        output_dir=p.cur_dir,
    )
    return p


def paper_figures(p):
    """The paper's figures from p.paper_data_source, into <this task's directory>/<source>.

    Inputs ('computed'): the paper_gdp_tables, paper_si_data and paper_s3_6_data directories.
    """
    if not p.run_this:
        return p
    import ngfs_pnas_figures
    source = helpers.paper_data_source(p)
    p.paper_figures_manifest = ngfs_pnas_figures.run_paper_figures(
        output_dir=os.path.join(p.cur_dir, source),
        regenerated_gdp_dir=helpers.gdp_tables_dir_for(p),
        provenance=source,
        s3_6_data_dir=helpers.s3_6_data_dir_for(p),
        si_data_dir=helpers.si_data_dir_for(p),
    )
    return p


def paper_tables(p):
    """The paper's tables from p.paper_data_source, into <this task's directory>/<source>.

    Inputs ('computed'): the paper_gdp_tables, paper_s6_tables and paper_s7_s8_tables directories (saved CSVs only).
    """
    if not p.run_this:
        return p
    import ngfs_pnas_tables
    source = helpers.paper_data_source(p)
    s6_dir, s7_s8_dir = helpers.sector_tables_dirs_for(p)
    p.paper_tables_manifest = ngfs_pnas_tables.run(
        output_dir=os.path.join(p.cur_dir, source), regenerated_gdp_dir=helpers.gdp_tables_dir_for(p), provenance=source,
        s6_dir=s6_dir, s7_s8_dir=s7_s8_dir)
    return p


def paper_s6_tables(p):
    """SI Table S6 (sector shares of 2023 GDP) from the baseline's 2023 SUM file, into this task's directory.

    Inputs ('computed'): the baseline under <gtap_runs>/<aggregation>, solved by solve_gtap_scenarios.
    """
    if hasattr(p, 'gtap_runs_dir') and hasattr(p, 'aggregation_label'):
        p.paper_results_gtap_runs_root = os.path.join(p.gtap_runs_dir, p.aggregation_label)
    if not p.run_this:
        return p
    if helpers.paper_data_source(p) != 'computed':
        raise SystemExit('REFUSING: paper_s6_tables reads this project\'s own outputs, so it runs only for computed data')
    import ngfs_pnas_sector_tables
    helpers.configure_computed_sources(p)
    p.paper_results_sector_labels_path = helpers.locked_definition_path('gtapv7_c26_labels.csv')
    p.paper_s6_tables_manifest = ngfs_pnas_sector_tables.s6_tables(p)
    return p


def paper_s7_s8_tables(p):
    """SI Tables S7 (sector output and exports) and S8 (GDP expenditure components) in 2050, into this task's directory.

    Inputs ('computed'): the baseline and the ten just_es chains under <gtap_runs>/<aggregation>, solved by
    solve_gtap_scenarios and solve_gtap_scenarios_es_passes, and the 2023 GTAPDATA file (export weights) in
    base_data. A missing or incomplete chain is refused by name and nothing is written.
    """
    if hasattr(p, 'gtap_runs_dir') and hasattr(p, 'aggregation_label'):
        p.paper_results_gtap_runs_root = os.path.join(p.gtap_runs_dir, p.aggregation_label)
        p.paper_results_basedata_path = os.path.join(p.base_data_dir, helpers.RELEASE_PREFIX, 'data', p.aggregation_label,
                                                     'basedata.har')
    if not p.run_this:
        return p
    if helpers.paper_data_source(p) != 'computed':
        raise SystemExit('REFUSING: paper_s7_s8_tables reads this project\'s own outputs, so it runs only for computed data')
    import ngfs_pnas_sector_tables
    helpers.configure_computed_sources(p)
    p.paper_results_sector_labels_path = helpers.locked_definition_path('gtapv7_c26_labels.csv')
    p.paper_s7_s8_tables_manifest = ngfs_pnas_sector_tables.s7_s8_tables(p)
    return p


def current_policies_gdp(p):
    """Current Policies GDP tables and one figure, into this task's directory. Not the paper's tables.

    Inputs: the baseline and the two current_policies ES chains under <gtap_runs>/<aggregation>, solved by
    solve_gtap_scenarios and solve_gtap_scenarios_es_passes in this project (run_ngfs_pnas_current_policies.py).
    """
    if hasattr(p, 'gtap_runs_dir') and hasattr(p, 'aggregation_label'):
        p.paper_results_gtap_runs_root = os.path.join(p.gtap_runs_dir, p.aggregation_label)
    if p.run_this:
        if helpers.paper_data_source(p) != 'computed':
            raise SystemExit('REFUSING: current_policies_gdp reads this project\'s own solves, so it runs only for computed data')
        helpers.configure_computed_sources(p, scenarios=(ngfs_pnas_gdp_tables.CURRENT_POLICIES,))
    ngfs_pnas_gdp_tables.current_policies_gdp(p)
    return p
