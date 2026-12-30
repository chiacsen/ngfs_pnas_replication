"""The NGFS-PNAS pipeline: its task tree, run_project, and create_project.

    python run_ngfs_pnas.py

The project lives outside the code (ngfs_pnas_helpers.project_dir_for). The first run seeds
<project>/input/ngfs_pnas_machine_parameters.csv with blank values and stops, naming the two settings to fill
(stack_root, base_data_dir). The shared libraries are imported only after ngfs_pnas_helpers.require_pinned_stack has
put the pinned stack first, so a caller that imports this module calls it first. Provenance: NOTICE.md.
"""

import os

import ngfs_pnas_helpers
if __name__ == '__main__':
    ngfs_pnas_helpers.require_pinned_stack(required=('stack_root', 'base_data_dir'))

import hazelbean as hb
import gtappy.gtappy_initialize_project as gtappy_initialize_project
import gtappy.gtappy_tasks as gtappy_tasks
import gtap_invest.gtap_invest_utils as gtap_invest_utils
import gtap_invest.gtap_invest_tasks as gtap_invest_tasks
import gtap_invest.gtap_invest_initialize_project as gtap_invest_initialize_project
import seals.seals_initialize_project as seals_initialize_project
import seals.seals_tasks as seals_tasks
import seals.seals_generate_base_data as seals_generate_base_data
import seals.seals_process_coarse_timeseries as seals_process_coarse_timeseries
import seals.seals_main as seals_main
import global_invest.terrestrial_carbon.terrestrial_carbon_initialize as terrestrial_carbon_initialize
import global_invest.pollination.pollination_initialize as pollination_initialize
import global_invest.fisheries.fisheries_initialize as fisheries_initialize
import global_invest.erosion.erosion_initialize as erosion_initialize
import global_invest.timber_provision.timber_provision_initialize as timber_provision_initialize

import ngfs_pnas_tasks


def build_task_tree(p):
    """The full pipeline, in run order. A caller that runs part of it builds this same tree and switches tasks off
    (p.tasks_to_skip, p.task_selection), so every task keeps its directory and parents."""
    # Directories one stage reads and another creates (gtap_runs, econ_results/extended_vars, ...).
    gtap_invest_initialize_project.publish_shared_paths(p)

    # GTAP pass 1, just_cc (climate shocks only): base data, the 2023 initial solve, the climate shocks, every CMF,
    # the solves, and the land cover SEALS downscales.
    p.base_data_as_csv_task = p.add_task(gtappy_tasks.base_data_as_csv)
    p.initial_gtap_runs_task = p.add_task(gtappy_tasks.initial_gtap_runs)
    p.solve_gtap_initial_task = p.add_task(gtap_invest_tasks.solve_gtap_initial, creates_dir=False)
    p.crop_yield_from_cc_task = p.add_task(gtap_invest_tasks.crop_yield_from_cc)
    p.land_share_table_task = p.add_task(gtap_invest_tasks.land_share_table)
    p.combined_afeall_just_cc_task = p.add_task(gtap_invest_tasks.combined_afeall_just_cc)
    p.annual_afeall_inputs_just_cc_task = p.add_task(gtap_invest_tasks.annual_afeall_inputs_just_cc)
    # gtap_runs writes the CMFs of every pass before any annual input exists, so each pass's annual afeall
    # directory is named now, where the tree is built.
    gtap_invest_initialize_project.publish_annual_afeall_dir(p, 'just_cc')
    p.gtap_runs_task = p.add_task(gtappy_tasks.gtap_runs)
    p.solve_gtap_scenarios_task = p.add_task(gtap_invest_tasks.solve_gtap_scenarios, creates_dir=False)
    p.extract_lcov_for_seals_task = p.add_task(gtap_invest_tasks.extract_lcov_for_seals)
    p.gtap_econ_run_luc_vector_task = p.add_task(gtap_invest_tasks.gtap_econ_run_luc_vector)

    # SEALS: downscale the just_cc land cover to 300 m maps.
    p.project_aoi_task = p.add_task(seals_tasks.project_aoi)
    p.fine_processed_inputs_task = p.add_task(seals_generate_base_data.fine_processed_inputs)
    p.generated_kernels_task = p.add_task(seals_generate_base_data.generated_kernels, parent=p.fine_processed_inputs_task, creates_dir=False)
    p.lulc_clip_task = p.add_task(seals_generate_base_data.lulc_clip, parent=p.fine_processed_inputs_task, creates_dir=False)
    p.lulc_simplifications_task = p.add_task(seals_generate_base_data.lulc_simplifications, parent=p.fine_processed_inputs_task, creates_dir=False)
    p.lulc_binaries_task = p.add_task(seals_generate_base_data.lulc_binaries, parent=p.fine_processed_inputs_task, creates_dir=False)
    p.lulc_convolutions_task = p.add_task(seals_generate_base_data.lulc_convolutions, parent=p.fine_processed_inputs_task, creates_dir=False)
    p.coarse_change_task = p.add_task(seals_process_coarse_timeseries.coarse_change)
    p.extraction_task = p.add_task(seals_process_coarse_timeseries.coarse_extraction, parent=p.coarse_change_task)
    p.coarse_simplified_task = p.add_task(seals_process_coarse_timeseries.coarse_simplified_proportion, parent=p.coarse_change_task)
    # MAgPIE has no 2023 state: interpolate it from 2020 and 2025, inside the proportions' directory.
    p.coarse_base_year_interpolated_task = p.add_task(gtap_invest_tasks.coarse_base_year_interpolated, parent=p.coarse_change_task, creates_dir=False)
    p.coarse_simplified_ha_task = p.add_task(seals_process_coarse_timeseries.coarse_simplified_ha, parent=p.coarse_change_task)
    p.coarse_simplified_ha_difference_from_previous_year_task = p.add_task(seals_process_coarse_timeseries.coarse_simplified_ha_difference_from_previous_year, parent=p.coarse_change_task)
    p.regional_change_task = p.add_task(seals_process_coarse_timeseries.regional_change)
    p.allocations_task = p.add_iterator(seals_main.allocations)
    p.allocation_zones_task = p.add_iterator(seals_main.allocation_zones, run_in_parallel=p.run_in_parallel, parent=p.allocations_task)
    p.allocation_task = p.add_task(seals_main.allocation, parent=p.allocation_zones_task)
    p.stitched_lulc_simplified_scenarios_task = p.add_task(seals_main.stitched_lulc_simplified_scenarios)

    # Ecosystem-service shocks: one task group per service under es_shocks. Each global_invest builder adds its
    # service's tasks, choosing the static or the dynamic chain from p.dynamic_es; label_es_seam stamps the service
    # on them, so include_es can switch a whole service off (apply_task_selection).
    p.es_shocks_task = p.add_task(gtap_invest_tasks.es_shocks)
    terrestrial_carbon_initialize.add_terrestrial_carbon_tasks(p, parent=p.es_shocks_task)
    gtap_invest_initialize_project.label_es_seam(p, 'terrestrial_carbon')
    pollination_initialize.add_pollination_tasks(p, parent=p.es_shocks_task)
    gtap_invest_initialize_project.label_es_seam(p, 'pollination')
    fisheries_initialize.add_fisheries_tasks(p, parent=p.es_shocks_task)
    gtap_invest_initialize_project.label_es_seam(p, 'fisheries')
    erosion_initialize.add_erosion_tasks(p, parent=p.es_shocks_task)
    gtap_invest_initialize_project.label_es_seam(p, 'erosion')
    timber_provision_initialize.add_timber_provision_shock_tasks(p, parent=p.es_shocks_task)
    gtap_invest_initialize_project.label_es_seam(p, 'timber_provision')
    # After the whole subtree: one measure per service, the stress cuts, one export directory.
    p.es_shock_export_task = p.add_task(gtap_invest_tasks.es_shock_export)

    # GTAP ES passes, as the scenarios CSV's shock_config names them (this paper: just_es, just_es_clean). Each pass
    # gets its combined afeall and annual inputs; then one task solves every chain of every pass.
    passes = gtap_invest_tasks.configured_es_passes(p)
    if not passes:
        raise NameError('the scenarios CSV shock_config column names no ES pass (cc_es, just_es or just_es_clean); '
                        'there is nothing for the ES passes to build')
    if 'cc_es' in passes:
        p.combined_afeall_cc_es_task = p.add_task(gtap_invest_tasks.combined_afeall_cc_es)
        p.annual_afeall_inputs_cc_es_task = p.add_task(gtap_invest_tasks.annual_afeall_inputs_cc_es)
        gtap_invest_initialize_project.publish_annual_afeall_dir(p, 'cc_es')
    if 'just_es' in passes:
        p.combined_afeall_just_es_task = p.add_task(gtap_invest_tasks.combined_afeall_just_es)
        p.annual_afeall_inputs_just_es_task = p.add_task(gtap_invest_tasks.annual_afeall_inputs_just_es)
        gtap_invest_initialize_project.publish_annual_afeall_dir(p, 'just_es')
    if 'just_es_clean' in passes:
        p.combined_afeall_just_es_clean_task = p.add_task(gtap_invest_tasks.combined_afeall_just_es_clean)
        p.annual_afeall_inputs_just_es_clean_task = p.add_task(gtap_invest_tasks.annual_afeall_inputs_just_es_clean)
        gtap_invest_initialize_project.publish_annual_afeall_dir(p, 'just_es_clean')
    p.solve_gtap_scenarios_es_passes_task = p.add_task(gtap_invest_tasks.solve_gtap_scenarios_es_passes, creates_dir=False)

    # Extraction: solutions to extended-variable CSVs; bio_results gathers the ES shocks that were fed in.
    p.econ_results_task = p.add_task(gtappy_tasks.econ_results)
    p.raw_csvs_task = p.add_task(gtappy_tasks.raw_csvs, parent=p.econ_results_task)
    p.metadata_task = p.add_task(gtappy_tasks.metadata, parent=p.econ_results_task)
    p.variables_metadata_by_dims_task = p.add_task(gtappy_tasks.variables_metadata_by_dims, parent=p.econ_results_task)
    p.variables_by_dims_task = p.add_task(gtappy_tasks.variables_by_dims, parent=p.econ_results_task)
    p.vars_task = p.add_task(gtappy_tasks.vars, parent=p.econ_results_task)
    p.extended_vars_task = p.add_task(gtappy_tasks.extended_vars, parent=p.econ_results_task)
    p.bio_results_task = p.add_task(gtap_invest_tasks.bio_results)

    # The paper (ngfs_pnas_tasks), from this project's own results: GDP tables, SI data, figures, tables, S6-S8.
    p.paper_gdp_tables_task = p.add_task(ngfs_pnas_tasks.paper_gdp_tables)
    p.paper_si_data_task = p.add_task(ngfs_pnas_tasks.paper_si_data)
    p.paper_s3_6_data_task = p.add_task(ngfs_pnas_tasks.paper_s3_6_data)
    p.paper_figures_task = p.add_task(ngfs_pnas_tasks.paper_figures)
    p.paper_tables_task = p.add_task(ngfs_pnas_tasks.paper_tables)
    p.paper_s6_tables_task = p.add_task(ngfs_pnas_tasks.paper_s6_tables)
    p.paper_s7_s8_tables_task = p.add_task(ngfs_pnas_tasks.paper_s7_s8_tables)


def configure_es_shocks(p):
    """The paper's ecosystem-service specification, set on p before the tree is built.

    The global_invest service tasks and the gtap_invest assemblers are generic; this sets what is specific to NGFS-PNAS:
    which scenarios are shocked and against which baseline, which measure each service reports, how each shock
    enters GTAP, the annual afeall conversion, the timber bounds and zeroed regions, and the ES stress chains. It
    runs before build_task_tree because each service picks its static or dynamic chain from these values.
    """
    # Scenarios and baseline. The _initial row is the 2023 starting solve, not a scenario to shock.
    p.es_shock_scenarios = [s for s in p.scenarios_df['scenario_label']
                            if s != 'baseline_ignore_dependencies_initial']
    p.es_shock_base_scenario = str(p.scenarios_df['baseline_reference_label'].dropna().iloc[0])
    p.es_shock_base_year = int(p.key_base_year)
    p.es_shock_end_year = int(p.es_end_year)

    # Labels in the frozen dependency tables (static path only). The nature-off baseline is spelled two ways there;
    # a label that resolves to nothing would become a zero shock. Fisheries reads a CWoN table and takes no map.
    _es_scenario_map = {
        'baseline_ignore_dependencies': ['baseline_ignore_dependencies', 'baseline_ignore_damages'],
    }
    p.terrestrial_carbon_scenario_map = _es_scenario_map
    p.pollination_scenario_map = _es_scenario_map
    p.erosion_scenario_map = _es_scenario_map

    # The measure each service exports: the change against the scenario's own 2023 base year. A service absent here
    # is not exported at all.
    p.es_shock_measure_by_service = {
        'terrestrial_carbon': 'shock_pct_v3',
        'pollination': 'shock_pct_v3',
        'erosion': 'shock_pct',             # physical 8% area damage relative to 2023
        'fisheries': 'shock_pct',           # keyed on the RCP, with no base-year alternative
        'timber_provision': 'shock_pct_v3',
    }
    p.erosion_method = 'damage_area'
    # The erosion damage coefficient: the reference 0.08 unless a variant's caller sets p.erosion_damage_alpha before
    # run_project. Its accounting label comes from the library, so the export refuses tables made with another one.
    from global_invest.erosion.erosion_damage_pipeline import DEFAULT_ALPHA, damage_accounting
    alpha = float(getattr(p, 'erosion_damage_alpha', DEFAULT_ALPHA))
    if not 0 <= alpha <= 1:
        raise ValueError('erosion_damage_alpha must be a fraction in [0, 1], got %r' % alpha)
    p.erosion_damage_alpha = alpha
    p.es_shock_accounting_by_service = {'erosion': damage_accounting(alpha),
                                        'pollination': 'retained_value_v1',
                                        'timber_provision': 'aboveground_carbon_summed_v1'}
    p.pollination_value_accounting = 'retained_value_v1'
    p.pollination_pairing = 'base_year'
    p.timber_provision_resource_measure = 'aboveground_carbon'
    p.timber_provision_biomass_carbon_density_path = os.path.join(
        p.base_data_dir, 'global_invest', 'terrestrial_carbon',
        'spawn_aboveground_biomass_carbon_2010_projected.tif')

    # afeall is fed as year-on-year factors: each year chains from the previous .UPD, so feeding the cumulative level
    # every year would re-impose it.
    p.afeall_feed_mode = 'annual_relative_factor'
    # Timber cumulative bounds and the regions whose ES shocks are zeroed, from the project parameters.
    bounds = getattr(p, 'timber_cumulative_bounds', None)
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
        raise ValueError('Set timber_cumulative_bounds to [lower, upper] in the project parameters')
    p.es_cumulative_bounds_by_header = {'TMBR': tuple(float(value) for value in bounds)}
    p.allow_singular_shock_exclusions = False
    regions = getattr(p, 'es_shock_zero_regions', None)
    if not isinstance(regions, (list, tuple)):
        raise ValueError('Set es_shock_zero_regions to a list in the project parameters')
    p.shock_zero_regions_by_pass = {solve_pass: tuple(regions)
                                   for solve_pass in ('just_es', 'just_es_clean')}
    # Fail before computation if the library predates the cumulative cap.
    from gtap_invest.gtap_invest_functions import cap_cumulative_shocks
    cap_cumulative_shocks([0.0], *p.es_cumulative_bounds_by_header['TMBR'])

    # Yield-type land shocks (climate crop yield, erosion) are scaled by 1 / land's share so they act on output;
    # the share is floored at 0.05 and the scaled level bounded to [-50, +100] %. The caller picks the share basis.
    p.afeall_output_equivalent_sources = ('cropyield', 'erosion')
    p.land_share_floor = 0.05
    p.land_shock_cap = (-50.0, 100.0)
    if getattr(p, 'land_share_basis', None) not in ('total_cost', 'primary_factor'):
        raise NameError("set p.land_share_basis to 'total_cost' or 'primary_factor' before run_project")
    p.crop_shock_weight = 'area'        # crops aggregate to sectors by harvested area

    # Routing (service -> afeall | aoall | none) and the CMF family are set by the caller; fisheries values are used
    # as supplied, with no regression imputation.
    p.fisheries_value_overrides = {}
    if not isinstance(getattr(p, 'es_shock_variable_by_service', None), dict):
        raise NameError('set p.es_shock_variable_by_service (service -> afeall | aoall | none) before run_project')
    if not getattr(p, 'cmf_template_prefix', None):
        raise NameError('set p.cmf_template_prefix (the ES-pass CMF template family) before run_project')
    # Pollination on output: five pollinator-dependent sectors, set before hydration (which never overwrites).
    p.pollination_shock_acts = ['V_F', 'OSD', 'OCR', 'PFB', 'GRO']
    ngfs_pnas_helpers.configure_pollination_zone_sector_values(p)

    # ES stress chains. The rates are rows of ngfs_pnas_es_stress_specs.csv. A stress with its own SEALS maps (es20)
    # keeps its physical row; every other one becomes an ES-only economic chain derived from the physical rows, or
    # from the full scenarios file a pared run came from (p.economic_scenarios_source_path). Ratio services are cut
    # as f(100 + g) - 100; erosion is cut physically.
    p.es_provision_form_by_service = {'terrestrial_carbon': 'ratio', 'pollination': 'ratio',
                                      'erosion': 'physical_damage', 'fisheries': 'ratio'}
    from ngfs_pnas_helpers import (es_first_pass_template, mapped_stress_spec, read_es_stress_specs,
                                   resolve_es_stress_specs_csv)
    from gtap_invest.gtap_invest_functions import derive_economic_scenarios
    source_path = getattr(p, 'economic_scenarios_source_path', None)
    if source_path is None:
        source_df = p.scenarios_df
    else:
        import pandas as pd
        source_df = pd.read_csv(source_path, encoding='utf-8-sig')
    p.es_provision_specs = read_es_stress_specs(
        resolve_es_stress_specs_csv(os.path.dirname(os.path.abspath(__file__)), p.project_dir))
    p.economic_scenarios_df = derive_economic_scenarios(source_df, p.es_provision_specs,
                                                        es_first_pass_template(p.cmf_template_prefix))
    mapped = mapped_stress_spec(p.es_provision_specs, source_df['counterfactual_label'].astype(str))
    p.es_provision_retained = mapped['retained']
    p.es_provision_from_year = mapped['onset_year']
    p.es_provision_source_scenario = mapped['source_scenario']
    p.es_provision_label = mapped['label']
    p.no_climate_scenarios = ['noclimate']
    p.clean_es_scenario = 'noclimate'
    p.clean_es_provision_label = mapped['clean_label']
    # The unshocked baseline is a reference; stress_test is not a paper scenario.
    p.es_shock_excluded_scenarios = ('baseline_ignore_dependencies', 'stress_test')
    p.es_shock_required_scenarios = [s for s in dict.fromkeys(
        list(p.es_shock_scenarios) + [spec['label'] for spec in p.es_provision_specs])
        if s not in p.es_shock_excluded_scenarios]
    # Fisheries is keyed on the RCP: its header comes from the scenarios CSV's climate_label column.
    p.es_shock_climate_labels = dict(zip(p.scenarios_df['scenario_label'], p.scenarios_df['climate_label']))

    # Inputs of the dynamic path, which recomputes a service from the SEALS maps.
    if getattr(p, 'dynamic_es', []):
        p.es_lulc_path_template = os.path.join(p.intermediate_dir, 'stitched_lulc_simplified_scenarios',
                                               'lulc_esa_seals7_*_magpie_{scenario}_{year}.tif')
        p.es_shock_years = gtap_invest_utils.es_year_list(getattr(p, 'seals_years', []))
        # Not p.base_year_lulc_path, which SEALS overwrites with its raw-ESA source.
        p.es_base_year_lulc_path = os.path.join(
            p.intermediate_dir, 'fine_processed_inputs', 'lulc', 'esa', 'seals7',
            'lulc_esa_seals7_%d.tif' % int(p.key_base_year))

    # A dynamic service must also be included: otherwise its whole chain is built and only partly skipped.
    dynamic_not_included = [s for s in getattr(p, 'dynamic_es', [])
                            if s not in getattr(p, 'include_es', [])]
    if dynamic_not_included:
        raise ValueError('dynamic_es lists service(s) absent from include_es: %s. A dynamic service '
                         'that is not included still builds its full chain and is only partly '
                         'skipped. Add them to include_es, or drop them from dynamic_es.'
                         % dynamic_not_included)


def run_project(p):
    """Run the pipeline on the ProjectFlow the caller configured (create_project, or a variant). Returns p.

    Reads p.scenario_definitions_filename and p.build_task_tree, and optionally p.tasks_to_skip, p.task_selection and
    p.scenario_rows_kept (a variant that runs some of the production rows: ngfs_pnas_helpers.keep_scenario_rows).
    """
    p.run_in_parallel = 1   # before the tree is built: the SEALS zone iterator reads it

    # An explicit base_data_dir must exist; only an unset one falls back to the default location.
    supplied = getattr(p, 'base_data_dir', None)
    if supplied:
        if not hb.path_exists(supplied):
            raise NameError(
                'base_data_dir was given as %r and does not exist. Refusing to substitute the '
                'default (%s): a run against data the caller did not choose is worse than no run. '
                'Create or stage it, or leave base_data_dir unset to use the default.'
                % (supplied, os.path.join(p.user_dir, 'Files/base_data')))
    else:
        p.base_data_dir = os.path.join(p.user_dir, 'Files/base_data')
    # As create_project set them from the machine settings; None means hazelbean's default bucket, without credentials.
    p.data_credentials_path = getattr(p, 'data_credentials_path', None) or None
    p.input_bucket_name = getattr(p, 'input_bucket_name', None) or None
    # Check and obtain the manifest's base_data inputs before parameter hydration or any task reads base_data.
    ngfs_pnas_helpers.prepare_base_data_inputs(p)
    # The SEALS processing tile (degrees), which the 3600 sec calibration was fitted on; before the parameters load.
    p.processing_resolution = 1.0

    hb.initialize_parameters(p, p.parameter_definitions_filename)        # constant across scenarios
    hb.initialize_scenarios(p, p.scenario_definitions_filename)          # one row per scenario
    # The ES horizon is the last year of any row (the baseline row stops at 2023).
    p.es_end_year = max(int(y) for row in p.scenarios_df['years'].dropna() for y in str(row).split())
    configure_es_shocks(p)

    # Refuse to resume onto ES outputs or solutions computed from other scenario or stress definitions.
    from ngfs_pnas_helpers import guard_run_definitions
    guard_run_definitions(os.path.dirname(os.path.abspath(__file__)), p.project_dir,
                          getattr(p, 'scenario_definitions_filename', None), getattr(p, 'economic_scenarios_source_path', None),
                          erosion_damage_alpha=p.erosion_damage_alpha)

    p.build_task_tree(p)
    apply_task_selection(p)

    gtappy_initialize_project.initialize_output_definitions(p)
    p.aggregation_method_string = 'covariate_additive'      # the coarse downscaling SEALS uses
    seals_initialize_project.initialize_project(p)          # seals first: gtappy reads its derived attributes
    gtappy_initialize_project.initialize_project(p)
    # Every scenario uses endogenous labour productivity, so they stay comparable (after set_advanced_options).
    p.force_standard_productivity = 0
    p.get_gtap_runs_dir_from_scenarios = 1
    # The 2023 land-cover state SEALS starts from: the published GTAP release database, as the paper's runs used.
    # The economy still starts from the initial 2023 solve; only the base-year land rows for SEALS come from the release.
    p.base_year_lcov_source = 'release_database'

    # Worker pool from the CPUs this process was granted (not the node's cores), set after seals resets it.
    _granted = (len(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity')
                else (os.cpu_count() or 1))
    p.num_workers = max(1, int(os.environ.get('SLURM_CPUS_PER_TASK') or _granted))
    if not isinstance(p.num_workers, int) or p.num_workers < 1:
        raise ValueError('num_workers must be a positive int, got %r' % (p.num_workers,))
    if p.num_workers > _granted:
        raise ValueError('num_workers %d exceeds the %d CPU(s) this process was granted; an '
                         'oversized pool fills the memory cgroup and stalls'
                         % (p.num_workers, _granted))
    hb.log('  worker pool: num_workers=%d (granted CPUs=%d, node cores=%s)'
           % (p.num_workers, _granted, os.cpu_count()))

    # A variant keeps some production rows only after every check and all configuration have run on the full rows.
    if getattr(p, 'scenario_rows_kept', None):
        ngfs_pnas_helpers.keep_scenario_rows(p)

    p.execute()

    return p


def apply_task_selection(p):
    """Switch off what this run does not execute, once the tree is built. Returns the names skipped.

    In order: p.tasks_to_skip; the names p.task_selection(p) returns (a single-stage run, for example
    ngfs_pnas_helpers.service_selection('erosion')); every task of an ES service the scenarios CSV's include_es leaves
    out. Only labelled ES tasks are subject to include_es.
    """
    selection = getattr(p, 'task_selection', None)
    selected = list(selection(p)) if selection else []
    included = set(getattr(p, 'include_es', []) or [])
    es_not_included = [task.name for task in getattr(getattr(p, 'es_shocks_task', None), 'children', [])
                       if getattr(task, 'es_service', None) is not None
                       and task.es_service not in included]
    skipped = list(getattr(p, 'tasks_to_skip', None) or []) + selected + es_not_included
    p.skip_tasks(skipped)
    return skipped


def configure_production_caller(p):
    """The specification choices run_project requires of its caller, named once for every caller."""
    # Land's share = land over primary-factor payments, from base-year EVFP.
    p.land_share_basis = 'primary_factor'
    # Pollination, timber and fisheries on aoall; erosion on afeall; carbon reported at the social cost of carbon.
    p.es_shock_variable_by_service = {'pollination': 'aoall', 'timber_provision': 'aoall', 'terrestrial_carbon': 'none',
                                      'erosion': 'afeall', 'fisheries': 'aoall'}
    # The regions vector column an AOI label is read from (a GTAP r50 label); 'global' ignores it.
    p.aoi_column_label = 'gtapv7_r50_label'
    p.cmf_template_prefix = 'policy_es_aoall'
    p.cmf_template_paths = {'policy_noclimate': os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'input_template', 'cmf', 'policy_noclimate.cmf')}
    return p


def create_project(project_name=ngfs_pnas_helpers.PROJECT_NAME):
    """Construct the production project from this machine's settings, without running tasks.

    A variant passes its own project_name, so its outputs live in a separate project directory.

    Refuses, before anything is written beyond the seeded settings file: library code not at the locked pins or
    with tracked edits, a changed locked project file, an input/ definition that differs from its reviewed copy,
    and any configuration but the global production one (ngfs_pnas_helpers).
    """
    project_dir, settings = ngfs_pnas_helpers.require_pinned_stack(project_name=project_name,
                                                                   required=('stack_root', 'base_data_dir'))
    code_dir = ngfs_pnas_helpers.PACKAGE_DIR
    ngfs_pnas_helpers.stage_project_definitions(project_dir)
    ngfs_pnas_helpers.require_global_definitions(code_dir, project_dir)
    p = hb.ProjectFlow(project_dir=project_dir, run_mode='check')
    p.base_data_dir = settings['base_data_dir']
    # Optional machine setting: extract solved years' CSVs under this root instead of beside each solution file.
    if settings.get('gtap_extraction_cache_dir'):
        if not os.path.isabs(settings['gtap_extraction_cache_dir']):
            raise SystemExit('REFUSING: gtap_extraction_cache_dir = %r is not an absolute path'
                             % settings['gtap_extraction_cache_dir'])
        p.gtap_extraction_cache_dir = settings['gtap_extraction_cache_dir']
    # Optional machine settings: the bucket a missing listed input is requested from, and a service-account key file
    # for it (checked to exist, not opened). Blank bucket: hazelbean's default. A bucket other than the default needs the
    # key file, because hazelbean requests without credentials from its default bucket only.
    if settings.get('input_bucket_name'):
        if any(c.isspace() or c == '/' for c in settings['input_bucket_name']):
            raise SystemExit('REFUSING: input_bucket_name = %r is not a bucket name' % settings['input_bucket_name'])
        if not settings.get('data_credentials_path') and settings['input_bucket_name'] != ngfs_pnas_helpers.DEFAULT_INPUT_BUCKET:
            raise SystemExit('REFUSING: input_bucket_name = %r needs data_credentials_path: without a service-account key '
                             'file the pinned hazelbean requests from %s instead' % (settings['input_bucket_name'],
                                                                                     ngfs_pnas_helpers.DEFAULT_INPUT_BUCKET))
        p.input_bucket_name = settings['input_bucket_name']
    if settings.get('data_credentials_path'):
        if not os.path.isabs(settings['data_credentials_path']) or not os.path.isfile(settings['data_credentials_path']):
            raise SystemExit('REFUSING: data_credentials_path = %r is not an existing absolute file path'
                             % settings['data_credentials_path'])
        p.data_credentials_path = settings['data_credentials_path']
    p.ngfs_code_dir = code_dir
    p.parameter_definitions_filename = 'ngfs_pnas_parameters.csv'
    p.output_definitions_filename = 'ngfs_pnas_outputs.csv'
    # run_scope in the project parameters picks the scenarios file, so a small project stays small in every stage.
    from ngfs_pnas_helpers import configured_scenarios_filename
    p.scenario_definitions_filename = configured_scenarios_filename(code_dir, project_dir)
    configure_production_caller(p)
    # 'computed': the paper tasks read only this project's own model outputs in its intermediate/ (written by this run
    # or verified ones it reuses; clean arm retained_stress_clean_arm: ES stress kept in both arms), and the locked
    # region groups.
    # 'supplied' (run_paper_figures.py, run_paper_tables.py) reads the bundled historical CSVs instead, which use a
    # different clean-arm definition (unstressed_clean_arm). The two are never mixed.
    p.paper_data_source = 'computed'
    p.paper_results_region_groups_path = ngfs_pnas_helpers.locked_definition_path('region_groups.json')
    p.build_task_tree = build_task_tree
    return p


if __name__ == '__main__':
    p = create_project()
    run_project(p)
