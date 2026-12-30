"""Write the paper's tables from one stated source. Task code; run through run_ngfs_pnas.py or run_paper_tables.py.

  - 'supplied': the four authored SI tables under paper_tables/authored/ and the three calculated summary tables,
    from the tables bundled under paper_figures/data/ (or a verified target='unstressed_clean_arm' paper_gdp_tables
    directory), with every input hash and a check against the numbers the 20261104 manuscript states.
  - 'computed' (this project's results): the three calculated summary tables, from a verified
    target='retained_stress_clean_arm' paper_gdp_tables directory, and SI Tables S6-S8 from this project's verified
    paper_s6_tables and paper_s7_s8_tables directories (saved CSVs only; no model file is read). The authored tables
    transcribe the SI text and are not results of a run; no manuscript-number check is made. S6-S8 have no supplied
    version and are not in table_inventory.csv, which describes the supplied tables.

Writes CSV + Markdown tables plus manifest.json into the output directory it is given.
"""

import csv
import hashlib
import io
import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

from ngfs_pnas_figures import (
    PROVENANCE_TARGETS,
    REGENERATED_GDP_FILES as REGENERATED_GDP_ALL_7,
    verify_regenerated_gdp_dir as _verify_regenerated_gdp_dir_all7,
)

ROOT = Path(__file__).resolve().parent
TABLES_DIR = ROOT / 'paper_tables'
AUTHORED_DIR = TABLES_DIR / 'authored'
FIGURES_DATA_DIR = ROOT / 'paper_figures' / 'data'
DEFINITIONS_DIR = ROOT / 'input_template'

TABLE_GDP_FILES = (
    'fig2_gdp_decomposition.csv',
    'fig3_fig4_grouped_gdp.csv',
    'si_s4_3_quick_sensitivity.csv',
    'si_s4_4_s4_5_regional_aggregation_timeseries.csv',
)
TABLE_GDP_RELPATHS = {'paper_figures/data/' + f for f in TABLE_GDP_FILES}

ORDINARY_SCENARIOS = [
    'low_demand',
    'net_zero',
    'below_2c',
    'ndcs',
    'current_policies',
    'fragmented_world',
    'delayed_transition',
]
ALL_SCENARIOS = ORDINARY_SCENARIOS + [
    'current_policies-es10',
    'current_policies-es20',
    'current_policies-es30',
]

SCENARIO_LABEL_TO_ID = {
    'NDCs': 'ndcs',
    'Current Policies': 'current_policies',
    'Fragmented World': 'fragmented_world',
    'Delayed Transition': 'delayed_transition',
    'Below 2°C': 'below_2c',
    'Net Zero 2050': 'net_zero',
    'Low Demand': 'low_demand',
}

AUTHORED_SCHEMA = {
    'si_table_1_1': (7, ['NGFS Scenario', 'Quadrant', 'Nearest RCP', 'Yield pathway',
                         'Fisheries pathway', 'MAgPIE Run Name', 'Configurations']),
    'si_table_1_2': (5, ['Feature', 'Johnson et al. (2023)', 'This study',
                         'Why it matters, and to whom']),
    'si_table_2_1': (6, ['Channel', 'Pathway', 'Endowments', 'Sectors affected', 'Source']),
    'si_table_5_1': (5, ['User', 'What the results and model provide', 'Where to find it']),
}


REQUIRED_TABLE_IDS = {
    'main_tables',
    'si_table_1_1',
    'si_table_1_2',
    'si_table_2_1',
    'si_table_5_1',
    'calc_table_global_gdp_2050',
    'calc_table_regional_income_2050',
    'calc_table_si_s4_sensitivities',
}

SHA256_RE = re.compile(r'^[0-9a-f]{64}$')

# The S6-S8 extraction outputs the computed tables read: {manifest: {file: exact columns}}.
SECTOR_TABLE_SOURCES = {
    'paper_s6_tables_manifest.json': {
        'si_s6_sector_gdp_shares_2023.csv': [
            'sector_label', 'sector_name', 'units', 'factor_payments', 'production_tax', 'intermediate_domestic',
            'intermediate_imported', 'output_value_vos', 'factor_payments_share_of_world_gdp_pct',
            'factor_payments_plus_production_tax_share_of_world_gdp_pct'],
        'si_s6_gdp_accounting_2023.csv': [
            'region', 'units', 'gdp_expenditure', 'gdp_income', 'factor_payments_cost', 'factor_payments_gdpi',
            'production_tax', 'indirect_taxes_net_of_factor_taxes', 'indirect_taxes_not_in_sector_rows',
            'expenditure_minus_income'],
        'si_s6_cost_components_2023.csv': ['sector_label', 'region', 'cost_item', 'value_usd_million_2023'],
    },
    'paper_s7_s8_tables_manifest.json': {
        'si_s7_sector_output_exports_2050.csv': [
            'measure', 'variable', 'sector_label', 'sector_name', 'scenario', 'region', 'base_2023_value',
            'baseline_2050_level', 'scenario_2050_level', 'pct_change_vs_baseline', 'status', 'units', 'note'],
        'si_s8_expenditure_components_2050.csv': [
            'component', 'gdpe_item', 'variable', 'identity_sign', 'scenario', 'region', 'base_2023_value',
            'baseline_2050_level', 'scenario_2050_level', 'pct_change_vs_baseline', 'status', 'units', 'note'],
    },
}
SECTOR_COUNT = 26
UNDEFINED = 'undefined (zero 2023 base)'


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def load_inventory(tables_dir: Path) -> list[dict]:
    inv_path = tables_dir / 'table_inventory.csv'
    if not inv_path.is_file():
        raise FileNotFoundError(f'Missing table inventory: {inv_path}')
    with inv_path.open('r', encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def verify_inputs(root: Path, rows: list[dict], skip_relpaths: set[str] | None = None) -> dict[str, str]:
    skip = skip_relpaths or set()
    seen_ids = [row['table_id'].strip() for row in rows]
    if len(seen_ids) != len(set(seen_ids)):
        raise ValueError('Duplicate table_id in table_inventory.csv')
    missing_ids = sorted(REQUIRED_TABLE_IDS - set(seen_ids))
    if missing_ids:
        raise ValueError(f'Missing required table_id(s) in table_inventory.csv: {missing_ids}')

    verified = {}
    for row in rows:
        tid = row['table_id'].strip()
        kind = row['kind'].strip()
        rel = row['source_file'].strip()
        expected = row['source_sha256'].strip()
        if kind == 'none':
            if rel or expected:
                raise ValueError(f'Unexpected source_file/source_sha256 for kind=none row {tid}')
            continue
        if not rel or not expected:
            raise ValueError(f'Missing source_file or source_sha256 for {tid}')
        rel_parts = [p.strip() for p in rel.split(';')]
        hash_parts = [p.strip() for p in expected.split(';')]
        if len(rel_parts) != len(hash_parts):
            raise ValueError(
                f'source_file/source_sha256 count mismatch for {tid}: '
                f'{len(rel_parts)} files vs {len(hash_parts)} hashes'
            )
        for rel_part, hash_part in zip(rel_parts, hash_parts):
            if not rel_part:
                raise ValueError(f'Empty source_file entry in {tid}')
            if not SHA256_RE.fullmatch(hash_part):
                raise ValueError(f'Invalid or missing SHA256 for {tid} ({rel_part}): {hash_part!r}')
            if rel_part in skip:
                continue
            path = root / rel_part
            if not path.is_file():
                raise FileNotFoundError(f'Missing required table input: {rel_part}')
            actual = sha256_file(path)
            if actual != hash_part:
                raise ValueError(
                    f'SHA256 mismatch for {rel_part}: expected {hash_part}, got {actual}'
                )
            verified[rel_part] = actual
    return verified


def verify_regenerated_gdp_dir(regenerated_gdp_dir: Path | str, target: str = 'unstressed_clean_arm') -> tuple[dict[str, str], str, dict]:
    """Delegate 7-file manifest verification for one target to ngfs_pnas_figures.verify_regenerated_gdp_dir."""
    all7, manifest_sha, manifest = _verify_regenerated_gdp_dir_all7(regenerated_gdp_dir, target)
    return {k: all7[k] for k in TABLE_GDP_FILES}, manifest_sha, manifest


def verify_sector_table_dirs(s6_dir, s7_s8_dir, target):
    """Check both S6-S8 extraction directories against their manifests: the target, exactly the expected files,
    each file's sha256 and its exact columns. Returns ({'<manifest>:<file>': sha256}, {manifest: sha256}, frames)."""
    inputs, manifests, frames = {}, {}, {}
    for directory, manifest_name in ((s6_dir, 'paper_s6_tables_manifest.json'), (s7_s8_dir, 'paper_s7_s8_tables_manifest.json')):
        if directory is None:
            raise FileNotFoundError(f'No directory given for {manifest_name}; computed tables need S6-S8 extracted first')
        directory = Path(directory)
        manifest_path = directory / manifest_name
        if not manifest_path.is_file():
            raise FileNotFoundError(f'Missing {manifest_name} in {directory}')
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        except ValueError as exc:
            raise ValueError(f'Unreadable {manifest_path}: {exc}') from exc
        if manifest.get('target') != target:
            raise ValueError(f'Refusing {manifest_path}: target {manifest.get("target")!r}, expected {target!r}')
        expected = SECTOR_TABLE_SOURCES[manifest_name]
        outputs = manifest.get('outputs') or {}
        if set(outputs) != set(expected):
            raise ValueError(f'{manifest_path} lists {sorted(outputs)}, expected exactly {sorted(expected)}')
        for name, columns in expected.items():
            digest = (outputs[name] or {}).get('sha256') if isinstance(outputs[name], dict) else None
            if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                raise ValueError(f'{name} lacks a valid sha256 in {manifest_path}')
            path = directory / name
            if not path.is_file():
                raise FileNotFoundError(f'Missing {path}')
            actual = sha256_file(path)
            if actual != digest:
                raise ValueError(f'SHA256 mismatch for {path}: expected {digest}, got {actual}')
            frame = pd.read_csv(path, keep_default_na=False, na_values=[''])
            if list(frame.columns) != columns:
                raise ValueError(f'{path} columns {list(frame.columns)} differ from {columns}')
            inputs[f'{manifest_name}:{name}'] = actual
            frames[name] = frame
        manifests[manifest_name] = sha256_file(manifest_path)
    return inputs, manifests, frames


def _display_pct(value):
    return UNDEFINED if pd.isna(value) else round(float(value), 6)


def _world(frame, key):
    """World rows of an S7/S8 extraction, refused unless every (key value, scenario) row is present exactly once."""
    world = frame[frame['region'] == 'world']
    if world.duplicated([key, 'scenario']).any():
        raise ValueError(f'Duplicate world rows by {key} and scenario')
    return world.set_index([key, 'scenario'])['pct_change_vs_baseline']


def compute_sector_tables(frames):
    """SI Tables S6-S8 for display, from the verified extraction CSVs (full precision stays in those CSVs)."""
    shares = frames['si_s6_sector_gdp_shares_2023.csv']
    if len(shares) != SECTOR_COUNT or shares['sector_label'].duplicated().any():
        raise ValueError(f'S6 must hold {SECTOR_COUNT} unique sectors, got {len(shares)}')
    t_s6 = pd.DataFrame({
        'sector_label': shares['sector_label'],
        'sector_name': shares['sector_name'],
        'factor_payments_share_of_world_gdp_pct': shares['factor_payments_share_of_world_gdp_pct'].map(_display_pct),
        'factor_payments_plus_production_tax_share_of_world_gdp_pct':
            shares['factor_payments_plus_production_tax_share_of_world_gdp_pct'].map(_display_pct),
    })
    world = frames['si_s6_gdp_accounting_2023.csv'].set_index('region').loc['world']
    other_taxes_pct = 100 * float(world['indirect_taxes_not_in_sector_rows']) / float(world['gdp_expenditure'])

    s7 = frames['si_s7_sector_output_exports_2050.csv']
    sectors = list(dict.fromkeys(s7['sector_label']))
    if len(sectors) != SECTOR_COUNT:
        raise ValueError(f'S7 must hold {SECTOR_COUNT} sectors, got {len(sectors)}')
    names = s7.drop_duplicates('sector_label').set_index('sector_label')['sector_name']
    pct = {m: _world(s7[s7['measure'] == m], 'sector_label') for m in ('activity_output', 'exports_fob')}
    rows_s7 = []
    for sector in sectors:
        row = {'sector_label': sector, 'sector_name': names[sector]}
        for measure, short in (('activity_output', 'output'), ('exports_fob', 'exports')):
            for scenario, tag in (('current_policies', 'cp'), ('current_policies-es20', 'es20')):
                if (sector, scenario) not in pct[measure].index:
                    raise ValueError(f'S7 lacks the world {measure} row for {sector}, {scenario}')
                row[f'{short}_{tag}_2050_pct'] = _display_pct(pct[measure][(sector, scenario)])
        rows_s7.append(row)
    t_s7 = pd.DataFrame(rows_s7)

    s8 = _world(frames['si_s8_expenditure_components_2050.csv'], 'component')
    components = ('household', 'investment', 'government', 'exports_total', 'imports', 'gdp')
    rows_s8 = []
    for scenario in ALL_SCENARIOS:
        row = {'scenario': scenario}
        for component in components:
            if (component, scenario) not in s8.index:
                raise ValueError(f'S8 lacks the world {component} row for {scenario}')
            row[f'{component}_2050_pct'] = _display_pct(s8[(component, scenario)])
        rows_s8.append(row)
    t_s8 = pd.DataFrame(rows_s8)
    return {
        'calc_table_si_s6_sector_shares_2023': t_s6,
        'calc_table_si_s7_world_sectors_2050': t_s7,
        'calc_table_si_s8_expenditure_2050': t_s8,
    }, round(other_taxes_pct, 4)


def validate_inventory_dimensions(
    inventory: list[dict], all_tables: dict[str, pd.DataFrame]
) -> None:
    inv_by_id = {row['table_id'].strip(): row for row in inventory}
    main_row = inv_by_id['main_tables']
    if int(main_row['rows']) != 0 or int(main_row['cols']) != 0:
        raise ValueError(
            f"main_tables dimensions must be (0, 0), got ({main_row['rows']}, {main_row['cols']})"
        )
    for tid, df in all_tables.items():
        if tid not in inv_by_id:
            raise ValueError(f'Generated table {tid} missing from table_inventory.csv')
        exp_rows = int(inv_by_id[tid]['rows'])
        exp_cols = int(inv_by_id[tid]['cols'])
        act_rows, act_cols = len(df), len(df.columns)
        if (act_rows, act_cols) != (exp_rows, exp_cols):
            raise ValueError(
                f'{tid} dimensions mismatch vs table_inventory.csv: '
                f'expected ({exp_rows}, {exp_cols}), got ({act_rows}, {act_cols})'
            )


def render_markdown_table(df: pd.DataFrame, title: str, note: str) -> str:
    cols = [str(c) for c in df.columns]
    lines = [f'# {title}', '', f'_{note}_', '']
    lines.append('| ' + ' | '.join(cols) + ' |')
    lines.append('| ' + ' | '.join(['---'] * len(cols)) + ' |')
    for _, r in df.iterrows():
        cells = [str(r[c]).replace('|', '\\|').replace('\n', ' ') for c in df.columns]
        lines.append('| ' + ' | '.join(cells) + ' |')
    lines.append('')
    return '\n'.join(lines)


def check_authored_tables(root: Path) -> tuple[dict[str, pd.DataFrame], dict]:
    tables = {}
    checks = {}
    file_map = {
        'si_table_1_1': root / 'paper_tables/authored/si_table_1_1_scenarios.csv',
        'si_table_1_2': root / 'paper_tables/authored/si_table_1_2_johnson2023_comparison.csv',
        'si_table_2_1': root / 'paper_tables/authored/si_table_2_1_dependency_pathways.csv',
        'si_table_5_1': root / 'paper_tables/authored/si_table_5_1_potential_users.csv',
    }
    for tid, path in file_map.items():
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        exp_rows, exp_cols = AUTHORED_SCHEMA[tid]
        if list(df.columns) != exp_cols:
            raise ValueError(f'{tid} columns mismatch: expected {exp_cols}, got {list(df.columns)}')
        if len(df) != exp_rows:
            raise ValueError(f'{tid} row count mismatch: expected {exp_rows}, got {len(df)}')
        if (df == '').any().any():
            raise ValueError(f'{tid} contains empty cells')
        tables[tid] = df

    # Cross-check SI Table 1.1 scenarios and RCP labels against bundled definitions CSV
    defs = pd.read_csv(root / 'input_template/ngfs_pnas_scenarios.csv')
    def_rcp = dict(zip(defs['scenario_label'], defs['climate_label']))
    t11 = tables['si_table_1_1']
    matched = 0
    for _, row in t11.iterrows():
        sid = SCENARIO_LABEL_TO_ID[row['NGFS Scenario']]
        rcp_expected = row['Nearest RCP'].lower().replace('.', '')
        if def_rcp.get(sid) != rcp_expected:
            raise ValueError(
                f'SI Table 1.1 RCP mismatch for {sid}: table={rcp_expected}, definitions={def_rcp.get(sid)}'
            )
        matched += 1
    checks['si_table_1_1_definitions_crosscheck'] = {'scenarios_matched': matched, 'ok': True}
    return tables, checks


def compute_calculated_tables(root: Path, gdp_data_dir: Path | None = None,
                              compare_to_manuscript: bool = True) -> tuple[dict[str, pd.DataFrame], dict]:
    """The three calculated summary tables. compare_to_manuscript checks them against the manuscript's numbers
    (supplied tables only); a computed result is not compared."""
    data_dir = Path(gdp_data_dir) if gdp_data_dir is not None else root / 'paper_figures' / 'data'
    fig2 = pd.read_csv(data_dir / 'fig2_gdp_decomposition.csv')
    grouped = pd.read_csv(data_dir / 'fig3_fig4_grouped_gdp.csv')
    qsens = pd.read_csv(data_dir / 'si_s4_3_quick_sensitivity.csv')
    regagg = pd.read_csv(data_dir / 'si_s4_4_s4_5_regional_aggregation_timeseries.csv')

    # 1. Global 2050 GDP + amplification + 1.4% discounted cumulative loss
    f50 = fig2[fig2['year'] == 2050].set_index('scenario')
    q14 = qsens[np.isclose(qsens['discount_rate'], 0.014)].set_index('scenario')
    rows_g = []
    for sc in ALL_SCENARIOS:
        r = f50.loc[sc]
        amp = 100.0 * float(r['difference_pp']) / float(r['just_es_clean_pct'])
        cum_14 = float(q14.loc[sc, 'cumulative_loss_trillion_model_usd']) if sc in q14.index else np.nan
        rows_g.append({
            'scenario': sc,
            'gdp_2050_pct': round(float(r['just_es_pct']), 6),
            'reference_nature_2050_pp': round(float(r['just_es_clean_pct']), 6),
            'additional_nature_2050_pp': round(float(r['difference_pp']), 6),
            'climate_amplification_pct': round(amp, 4) if sc in ORDINARY_SCENARIOS else np.nan,
            'cumulative_loss_2024_2050_disc1p4_trillion_usd': round(cum_14, 4) if pd.notna(cum_14) else np.nan,
        })
    t_global = pd.DataFrame(rows_g)

    # Check manuscript P43 & SI Table 1.2 3.8% mean amplification + P42/P44 cumulative losses
    mean_amp = float(t_global.loc[t_global['scenario'].isin(ORDINARY_SCENARIOS), 'climate_amplification_pct'].mean())
    if compare_to_manuscript and round(mean_amp, 1) != 3.8:
        raise ValueError(f'SI Table 1.2 / P43 mean amplification check failed: got {mean_amp:.4f}%, expected 3.8%')
    ord_cum = t_global.loc[t_global['scenario'].isin(ORDINARY_SCENARIOS), 'cumulative_loss_2024_2050_disc1p4_trillion_usd']
    if compare_to_manuscript and (round(float(ord_cum.min()), 2) != 1.32 or round(float(ord_cum.max()), 2) != 1.41):
        raise ValueError(f'P42 cumulative loss range mismatch: got {ord_cum.min():.3f}..{ord_cum.max():.3f}')
    es20_cum = float(t_global.loc[t_global['scenario'] == 'current_policies-es20', 'cumulative_loss_2024_2050_disc1p4_trillion_usd'].iloc[0])
    if compare_to_manuscript and round(es20_cum, 1) != 7.1:
        raise ValueError(f'P44 ES20 cumulative loss mismatch: got {es20_cum:.3f}, expected 7.1')

    # 2. Regional and income-group 2050 summary (P47-P50)
    g50 = grouped[grouped['year'] == 2050]
    g_ord = g50[g50['scenario'].isin(ORDINARY_SCENARIOS)]
    g_es20 = g50[g50['scenario'] == 'current_policies-es20'].set_index(['partition', 'group'])['gdp_gap_pct']
    rows_r = []
    for (part, grp), sub in g_ord.groupby(['partition', 'group'], sort=False):
        rows_r.append({
            'partition': part,
            'group': grp,
            'ngfs_2050_min_pct': round(float(sub['gdp_gap_pct'].min()), 6),
            'ngfs_2050_max_pct': round(float(sub['gdp_gap_pct'].max()), 6),
            'es20_2050_pct': round(float(g_es20.loc[(part, grp)]), 6),
        })
    t_regional = pd.DataFrame(rows_r)
    ssa_es20 = float(t_regional.loc[t_regional['group'] == 'Sub-Saharan Africa', 'es20_2050_pct'].iloc[0])
    if compare_to_manuscript and round(ssa_es20, 1) != -1.3:
        raise ValueError(f'P50 Sub-Saharan Africa ES20 mismatch: got {ssa_es20:.3f}%, expected -1.3%')

    # 3. SI Section 4 discount-rate and regional-weighting summary (SI P190, P193)
    piv_disc = qsens.pivot(index='scenario', columns='discount_rate', values='cumulative_loss_trillion_model_usd')
    r50 = regagg[regagg['year'] == 2050].set_index('scenario')
    rows_s4 = []
    for sc in ORDINARY_SCENARIOS + ['current_policies-es20']:
        rows_s4.append({
            'scenario': sc,
            'cum_loss_disc0_trillion_usd': round(float(piv_disc.loc[sc, 0.0]), 4),
            'cum_loss_disc1p4_trillion_usd': round(float(piv_disc.loc[sc, 0.014]), 4),
            'cum_loss_disc3_trillion_usd': round(float(piv_disc.loc[sc, 0.03]), 4),
            'cum_loss_disc5_trillion_usd': round(float(piv_disc.loc[sc, 0.05]), 4),
            'global_gdp_2050_pct': round(float(r50.loc[sc, 'global_gdp_pct']), 6),
            'equal_region_mean_2050_pct': round(float(r50.loc[sc, 'equal_region_mean_pct']), 6),
            'median_region_2050_pct': round(float(r50.loc[sc, 'median_region_pct']), 6),
        })
    t_s4 = pd.DataFrame(rows_s4)

    tables = {
        'calc_table_global_gdp_2050': t_global,
        'calc_table_regional_income_2050': t_regional,
        'calc_table_si_s4_sensitivities': t_s4,
    }
    if not compare_to_manuscript:
        return tables, {'manuscript_stated_values': 'not applied: computed results are not compared with the manuscript, which reports the supplied specification'}
    checks = {
        'si_table_1_2_mean_climate_amplification_pct': {
            'computed': round(mean_amp, 4),
            'stated': 3.8,
            'ok': True,
        },
        'p42_ordinary_cumulative_loss_trillion_usd': {
            'min': round(float(ord_cum.min()), 4),
            'max': round(float(ord_cum.max()), 4),
            'stated_range': [1.32, 1.41],
            'ok': True,
        },
        'p44_es20_cumulative_loss_trillion_usd': {
            'computed': round(es20_cum, 4),
            'stated': 7.1,
            'ok': True,
        },
        'p50_ssa_es20_2050_pct': {
            'computed': round(ssa_es20, 4),
            'stated': -1.3,
            'ok': True,
        },
    }
    return {
        'calc_table_global_gdp_2050': t_global,
        'calc_table_regional_income_2050': t_regional,
        'calc_table_si_s4_sensitivities': t_s4,
    }, checks


def _is_inside(path: Path, root: Path) -> bool:
    p = path.resolve()
    r = root.resolve()
    return p == r or r in p.parents


def run(
    root: Path = ROOT,
    output_dir: Path | None = None,
    regenerated_gdp_dir: Path | str | None = None,
    provenance: str = 'supplied',
    s6_dir: Path | str | None = None,
    s7_s8_dir: Path | str | None = None,
) -> dict:
    if provenance not in PROVENANCE_TARGETS:
        raise ValueError(f'provenance must be one of {sorted(PROVENANCE_TARGETS)}, got {provenance!r}')
    if output_dir is None:
        raise ValueError('No output directory given')
    if provenance == 'computed' and regenerated_gdp_dir is None:
        raise ValueError("Computed tables need this project's paper_gdp_tables output; the supplied tables hold another "
                         'specification and never stand in for computed results')
    if provenance == 'supplied' and (s6_dir is not None or s7_s8_dir is not None):
        raise ValueError('S6-S8 have no supplied version; the supplied tables take no S6-S8 directories')
    out_dir = Path(output_dir)
    for protected in (root / 'paper_tables' / 'authored', root / 'paper_figures' / 'data'):
        if _is_inside(out_dir, protected):
            raise ValueError(f'Refusing to write inside bundled directory: {protected}')

    inventory = load_inventory(root / 'paper_tables')
    if provenance == 'computed':
        regenerated_inputs, regen_manifest_sha, regen_manifest = verify_regenerated_gdp_dir(
            regenerated_gdp_dir, PROVENANCE_TARGETS['computed'])
        bundled_inputs = {}
        input_mode = 'computed'
        gdp_dir = Path(regenerated_gdp_dir).resolve()
    elif regenerated_gdp_dir is not None:
        regenerated_inputs, regen_manifest_sha, regen_manifest = verify_regenerated_gdp_dir(regenerated_gdp_dir)
        bundled_inputs = verify_inputs(root, inventory, skip_relpaths=TABLE_GDP_RELPATHS)
        input_mode = 'regenerated_gdp_plus_bundled_authored'
        gdp_dir = Path(regenerated_gdp_dir).resolve()
    else:
        regenerated_inputs, regen_manifest_sha, regen_manifest = {}, None, None
        bundled_inputs = verify_inputs(root, inventory)
        input_mode = 'bundled'
        gdp_dir = None

    if provenance == 'computed':
        authored_tables, authored_checks = {}, {}
    else:
        authored_tables, authored_checks = check_authored_tables(root)
    calc_tables, calc_checks = compute_calculated_tables(root, gdp_data_dir=gdp_dir,
                                                         compare_to_manuscript=provenance == 'supplied')
    all_tables = {**authored_tables, **calc_tables}
    validate_inventory_dimensions(inventory, all_tables)
    if provenance == 'computed':
        sector_inputs, sector_manifests, sector_frames = verify_sector_table_dirs(s6_dir, s7_s8_dir, PROVENANCE_TARGETS['computed'])
        sector_tables, other_taxes_pct = compute_sector_tables(sector_frames)
        all_tables.update(sector_tables)

    titles = {
        'si_table_1_1': ('SI Table S1. Scenario configuration',
                         'Authored specification table transcribed verbatim from si_20261104q.docx (not recalculated).'),
        'si_table_1_2': ('SI Table S2. Differences between this study and Johnson et al. (2023)',
                         'Authored comparison table transcribed from si_20261104q.docx; 3.8% amplification cross-checked against fig2_gdp_decomposition.csv.'),
        'si_table_2_1': ('SI Table S3. Overview of the dependency pathways applied',
                         'Authored specification table transcribed from si_20261104q.docx (inline draft query omitted from cell).'),
        'si_table_5_1': ('SI Table S4. Potential users of the results and what they can do with them',
                         'Authored summary table transcribed from si_20261104q.docx; cross-references use the submitted SI numbering.'),
        'calc_table_global_gdp_2050': ('Calculated Summary Table 1. Global 2050 GDP effects, amplification, and 1.4% discounted losses (supplied: unstressed clean arm)',
                                       'Computed from fig2_gdp_decomposition.csv and si_s4_3_quick_sensitivity.csv.'),
        'calc_table_regional_income_2050': ('Calculated Summary Table 2. Regional and income-group 2050 GDP gaps (supplied: unstressed clean arm)',
                                            'Computed from fig3_fig4_grouped_gdp.csv.'),
        'calc_table_si_s4_sensitivities': ('Calculated Summary Table 3. SI Section 4 discount-rate and regional-weighting sensitivities (supplied: unstressed clean arm)',
                                           'Computed from si_s4_3_quick_sensitivity.csv and si_s4_4_s4_5_regional_aggregation_timeseries.csv.'),
    }
    if provenance == 'computed':
        titles.update({
        'calc_table_si_s6_sector_shares_2023': (
            'SI Table S6. Sector factor payments and production tax as shares of world GDP, 2023 (computed by this project)',
            'Factor payments are the COST endowment payments at purchaser\'s prices (factor-use taxes included); the '
            'second share adds the production tax. Denominator: world GDP, expenditure side. The factor-payments-plus-'
            f'production-tax shares leave a remainder of {other_taxes_pct}% of world GDP: the other indirect taxes, not '
            'attributed to sectors. The factor-only shares also exclude the production tax. Full detail in si_s6_*.csv.'),
        'calc_table_si_s7_world_sectors_2050': (
            'SI Table S7. World sector output and exports in 2050, percent change vs baseline (computed by this project)',
            'Activity output (qo) at 2023 output values and exports (qxw) at 2023 FOB values, compounded year on year '
            'and summed over the 50 regions; Current Policies and ES20 against the baseline. Regional detail in '
            'si_s7_sector_output_exports_2050.csv.'),
        'calc_table_si_s8_expenditure_2050': (
            'SI Table S8. World GDP expenditure components in 2050, percent change vs baseline (computed by this project)',
            'Household (qp), investment (qinv), government (qg), total exports, imports (qmwreg) and GDP (qgdp), each '
            'at 2023 values. Total exports add the separately reconstructed levels of non-margin exports (qfobxw) and '
            'international margins (qstxw), then take the change of that sum; percentage changes are not added. Chain-linked component changes are not additive '
            'contributions to the GDP change. Regional detail in si_s8_expenditure_components_2050.csv.'),
        })
        titles = {tid: (title.replace('(supplied: unstressed clean arm)', '(computed by this project: ES stress in both arms)'), note)
                  for tid, (title, note) in titles.items()}

    rendered = {}
    outputs = {}
    for tid, df in all_tables.items():
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        csv_bytes = buf.getvalue().encode('utf-8')
        title, note = titles[tid]
        md_bytes = render_markdown_table(df, title, note).encode('utf-8')
        rendered[f'{tid}.csv'] = csv_bytes
        rendered[f'{tid}.md'] = md_bytes
        outputs[f'{tid}.csv'] = hashlib.sha256(csv_bytes).hexdigest()
        outputs[f'{tid}.md'] = hashlib.sha256(md_bytes).hexdigest()

    verified_inputs = {**bundled_inputs, **{f'regenerated:{k}': v for k, v in regenerated_inputs.items()}}
    if provenance == 'computed':
        verified_inputs.update({f'sector:{k}': v for k, v in sector_inputs.items()})
    manifest = {
        'target': ('retained_stress_clean_arm tables: 3 calculated summary tables and SI Tables S6-S8 computed by this project'
                   if provenance == 'computed' else
                   'unstressed_clean_arm tables, supplied (manuscript_20261104q.docx: 0 tables; si_20261104q.docx: 4 authored tables + 3 calculated summary tables)'),
        'provenance': provenance,
        'input_mode': input_mode,
        'renderer_identity': {
            'ngfs_pnas_tables.py': sha256_file(Path(__file__).resolve()),
            'table_inventory.csv': sha256_file(root / 'paper_tables' / 'table_inventory.csv'),
        },
        'regenerated_gdp_dir': str(gdp_dir) if gdp_dir is not None else None,
        'regenerated_gdp_manifest_sha256': regen_manifest_sha,
        'regenerated_gdp_origin': regen_manifest.get('origin') if regen_manifest else None,
        'regenerated_inputs': regenerated_inputs,
        'bundled_inputs': bundled_inputs,
        'inputs': verified_inputs,
        'outputs': outputs,
        'checks': {**authored_checks, **calc_checks},
        'main_manuscript_tables': 0,
    }
    if provenance == 'computed':
        manifest['sector_table_dirs'] = {'paper_s6_tables': str(Path(s6_dir).resolve()), 'paper_s7_s8_tables': str(Path(s7_s8_dir).resolve())}
        manifest['sector_table_manifests_sha256'] = sector_manifests
        manifest['sector_table_inputs'] = sector_inputs
    manifest_bytes = (json.dumps(manifest, indent=1) + '\n').encode('utf-8')
    manifest_path = out_dir / 'manifest.json'

    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding='utf-8'))
        all_match = existing == manifest and all(
            (out_dir / name).is_file() and sha256_file(out_dir / name) == digest
            for name, digest in outputs.items()
        )
        if all_match:
            return existing
        raise ValueError(
            f'Refusing to overwrite existing outputs in {out_dir}: inputs, mode, or outputs differ'
        )
    existing_partial = [name for name in rendered if (out_dir / name).exists()]
    if existing_partial:
        raise ValueError(
            f'Refusing to write into {out_dir}: partial table file(s) exist without manifest.json: {existing_partial}'
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in rendered.items():
        with (out_dir / name).open('xb') as fh:
            fh.write(payload)
    with manifest_path.open('xb') as fh:
        fh.write(manifest_bytes)
    return manifest
