"""Extract and aggregate the seven GTAP GDP source tables for the NGFS-PNAS paper.

Provides one maintained ProjectFlow task (`paper_gdp_tables`) plus pure calculation
and GTAP SL4/HAR reader functions reusing pinned `gtappy.harpy`. Writes fresh CSVs
and a provenance manifest into the task's own directory; never overwrites existing
different outputs or bundled reference CSVs under `paper_figures/data/`.
"""

import hashlib
import io
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_REGION_GROUPS_PATH = PACKAGE_DIR / 'paper_figures' / 'data' / 'region_groups.json'
BUNDLED_DATA_DIR = PACKAGE_DIR / 'paper_figures' / 'data'

BASE_YEAR = 2023
START_YEAR = 2024
END_YEAR = 2050
EXPECTED_REGION_COUNT = 50
ALLOWED_TARGETS = ('unstressed_clean_arm', 'retained_stress_clean_arm')

SCENARIOS_ALL_10 = [
    'current_policies',
    'net_zero',
    'below_2c',
    'low_demand',
    'delayed_transition',
    'fragmented_world',
    'ndcs',
    'current_policies-es20',
    'current_policies-es10',
    'current_policies-es30',
]

SCENARIOS_8 = SCENARIOS_ALL_10[:8]

GROUPED_SCENARIOS_8 = [
    'net_zero',
    'below_2c',
    'low_demand',
    'ndcs',
    'delayed_transition',
    'fragmented_world',
    'current_policies',
    'current_policies-es20',
]

SCENARIO_LABELS_8 = {
    'current_policies': 'Current Policies',
    'net_zero': 'Net Zero',
    'below_2c': 'Below 2°C',
    'low_demand': 'Low Demand',
    'delayed_transition': 'Delayed Transition',
    'fragmented_world': 'Fragmented World',
    'ndcs': 'NDCs',
    'current_policies-es20': 'ES20',
}

STRESS_COLUMNS_4 = [
    ('current_policies', 'Current Policies'),
    ('current_policies-es10', 'ES10'),
    ('current_policies-es20', 'ES20'),
    ('current_policies-es30', 'ES30'),
]

DISCOUNT_RATES = (0, 0.014, 0.03, 0.05)

TABLE_FILENAMES = (
    'fig2_gdp_decomposition.csv',
    'fig3_fig4_grouped_gdp.csv',
    'crosscheck_world_gdp_20261020.csv',
    'si_s3_4_cumulative_gdp_losses.csv',
    'si_s4_2_stress_regional_signs_2050.csv',
    'si_s4_3_quick_sensitivity.csv',
    'si_s4_4_s4_5_regional_aggregation_timeseries.csv',
)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_integral_year(value):
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f'Year must be an integer, not bool: {value!r}')
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        if not np.isfinite(value) or value != int(value):
            raise ValueError(f'Year must be a finite integer, got {value!r}')
        return int(value)
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.lstrip('+-').isdigit():
            return int(stripped)
        raise ValueError(f'Year string must be an integer, got {value!r}')
    raise ValueError(f'Unsupported year value: {value!r}')


def _normalize_base_gdp(starting_gdp):
    series = starting_gdp if isinstance(starting_gdp, pd.Series) else pd.Series(starting_gdp)
    idx = [str(r).strip().lower() for r in series.index]
    if len(idx) != len(set(idx)):
        raise ValueError('Starting GDP contains duplicate region keys')
    out = pd.Series(series.to_numpy(dtype=float), index=idx, dtype=float).sort_index()
    if out.empty or not np.isfinite(out.to_numpy()).all() or (out <= 0).any():
        raise ValueError('Starting GDP must be non-empty, finite, and strictly positive')
    return out


def _normalize_growth(growth, expected_regions, base_year=BASE_YEAR, end_year=END_YEAR):
    if not isinstance(growth, pd.DataFrame):
        raise ValueError('Growth input must be a pandas DataFrame')
    years = [_parse_integral_year(y) for y in growth.index]
    if len(years) != len(set(years)):
        raise ValueError('Growth contains duplicate years')
    cols = [str(c).strip().lower() for c in growth.columns]
    if len(cols) != len(set(cols)):
        raise ValueError('Growth contains duplicate region columns')
    df = growth.copy()
    df.index = years
    df.columns = cols
    df = df.sort_index()
    expected_years = list(range(base_year + 1, end_year + 1))
    if list(df.index) != expected_years:
        raise ValueError(
            f'Growth years must be consecutive {base_year + 1}..{end_year}, got {list(df.index)}'
        )
    if set(df.columns) != set(expected_regions):
        missing = sorted(set(expected_regions) - set(df.columns))
        extra = sorted(set(df.columns) - set(expected_regions))
        raise ValueError(f'Growth regions mismatch starting GDP (missing={missing}, extra={extra})')
    df = df.reindex(columns=expected_regions).astype(float)
    arr = df.to_numpy()
    if not np.isfinite(arr).all() or (arr <= -100).any():
        raise ValueError('Missing/non-finite growth or growth <= -100%')
    return df


def reconstruct_levels(growth, starting_gdp, base_year=BASE_YEAR, end_year=None):
    """Compound each region's annual percentage growth from a common starting year."""
    base = _normalize_base_gdp(starting_gdp)
    if end_year is None:
        parsed = [_parse_integral_year(y) for y in growth.index]
        target_end = max(parsed) if parsed else END_YEAR
    else:
        target_end = _parse_integral_year(end_year)
    aligned = _normalize_growth(growth, base.index, base_year=base_year, end_year=target_end)
    levels = (1 + aligned / 100).cumprod().mul(base, axis=1)
    levels.loc[base_year] = base
    return levels.sort_index()


def level_gap(scenario, baseline, regions=None):
    """Sum matching regional levels before calculating a percentage difference."""
    if not scenario.index.equals(baseline.index) or not scenario.columns.equals(baseline.columns):
        raise ValueError('Scenario and baseline grids differ')
    cols = list(scenario.columns if regions is None else regions)
    if not cols or len(cols) != len(set(cols)) or not set(cols) <= set(scenario.columns):
        raise ValueError('Invalid aggregation region list')
    if not np.isfinite(scenario[cols]).all().all() or not np.isfinite(baseline[cols]).all().all():
        raise ValueError('Missing or non-finite GDP levels')
    denom = baseline[cols].sum(axis=1)
    if (denom <= 0).any():
        raise ValueError('Baseline summed GDP must be strictly positive')
    return 100 * (scenario[cols].sum(axis=1) / denom - 1)


def discounted_difference(scenario, baseline, rate=0.014, base_year=BASE_YEAR):
    """Discount annual GDP-level differences, retaining signs and input units."""
    if not scenario.index.equals(baseline.index) or not scenario.columns.equals(baseline.columns):
        raise ValueError('Scenario and baseline grids differ')
    delta = (scenario - baseline).sum(axis=1)
    delta = delta.loc[delta.index > base_year]
    return float((delta / (1 + rate) ** (delta.index - base_year)).sum())


def load_region_groups(groups_path, expected_regions):
    """Load geographic/income partitions and enforce exact coverage of all regions."""
    raw = json.loads(Path(groups_path).read_text(encoding='utf-8'))
    expected_set = {str(r).strip().lower() for r in expected_regions}

    geo = {k: list(v) for k, v in raw['GEOGRAPHIC_REGIONS'].items()}
    if 'bol' in expected_set and not any(
        'bol' in [str(r).strip().lower() for r in v] for v in geo.values()
    ):
        if 'Latin America & Caribbean' in geo:
            geo['Latin America & Caribbean'].append('BOL')

    inc = {k: list(v) for k, v in raw['INCOME_GROUPS'].items()}
    partitions = {}
    for key, mapping_raw in (('GEOGRAPHIC_REGIONS', geo), ('INCOME_GROUPS', inc)):
        mapping, members = {}, []
        for grp, regs in mapping_raw.items():
            norm = [str(r).strip().lower() for r in regs if str(r).strip().lower() in expected_set]
            if norm:
                mapping[grp] = norm
                members.extend(norm)
        if len(members) != len(set(members)):
            raise ValueError(f'{key} assigns a region to more than one group')
        if set(members) != expected_set:
            raise ValueError(f'{key} omits expected region(s): {sorted(expected_set - set(members))}')
        partitions[key] = mapping
    return partitions


def build_seven_gdp_tables(
    base_gdp,
    baseline_growth,
    just_es_growth,
    just_es_clean_growth,
    region_groups,
    *,
    target,
    specification=None,
    source_sha256='',
    base_year=BASE_YEAR,
    end_year=END_YEAR,
    expected_region_count=EXPECTED_REGION_COUNT,
):
    """Compute the seven GDP source CSVs from regional annual `qgdp` and 2023 `GDPE`."""
    if target not in ALLOWED_TARGETS:
        raise ValueError(f'target must be one of {ALLOWED_TARGETS}, got {target!r}')
    spec_label = target if specification is None else specification
    if target == 'retained_stress_clean_arm' and 'Original timber' in spec_label:
        raise ValueError('retained_stress_clean_arm must not use unstressed_clean_arm specification wording')

    base = _normalize_base_gdp(base_gdp)
    if expected_region_count is not None and len(base) != expected_region_count:
        raise ValueError(f'Expected {expected_region_count} regions, got {len(base)}')

    missing_es = sorted(set(SCENARIOS_ALL_10) - set(just_es_growth))
    missing_clean = sorted(set(SCENARIOS_ALL_10) - set(just_es_clean_growth))
    if missing_es:
        raise ValueError(f'Missing just_es scenario(s): {missing_es}')
    if missing_clean:
        raise ValueError(f'Missing just_es_clean scenario(s): {missing_clean}')

    baseline = reconstruct_levels(baseline_growth, base, base_year=base_year, end_year=end_year)
    es_levels = {
        s: reconstruct_levels(just_es_growth[s], base, base_year=base_year, end_year=end_year)
        for s in SCENARIOS_ALL_10
    }
    clean_levels = {
        s: reconstruct_levels(just_es_clean_growth[s], base, base_year=base_year, end_year=end_year)
        for s in SCENARIOS_ALL_10
    }

    fig2_rows = []
    for s in SCENARIOS_ALL_10:
        e, k = es_levels[s], clean_levels[s]
        delta = e - k
        ep = 100 * (e.sum(axis=1) / baseline.sum(axis=1) - 1)
        kp = 100 * (k.sum(axis=1) / baseline.sum(axis=1) - 1)
        dp = 100 * delta.sum(axis=1) / baseline.sum(axis=1)
        if not np.allclose(ep, kp + dp, atol=1e-10, rtol=0):
            raise ValueError(f'Decomposition identity failed for {s}')
        for y in baseline.index:
            fig2_rows.append(
                {
                    'scenario': s,
                    'year': int(y),
                    'just_es_pct': float(ep[y]),
                    'just_es_clean_pct': float(kp[y]),
                    'difference_pp': float(dp[y]),
                    'equal_region_difference_pp': float((100 * delta.loc[y] / baseline.loc[y]).mean()),
                    'difference_gdp_level': float(delta.loc[y].sum()),
                }
            )
    df_fig2 = pd.DataFrame(fig2_rows)

    grouped_rows = []
    for part_key in ('GEOGRAPHIC_REGIONS', 'INCOME_GROUPS'):
        mapping = region_groups[part_key]
        members = [r for regs in mapping.values() for r in regs]
        if len(members) != len(set(members)) or set(members) != set(base.index):
            raise ValueError(f'{part_key} must partition all {len(base)} regions without omission or overlap')
        for s in GROUPED_SCENARIOS_8:
            e = es_levels[s]
            for grp, regs in mapping.items():
                for y, val in level_gap(e, baseline, regs).items():
                    grouped_rows.append(
                        {
                            'partition': part_key,
                            'group': grp,
                            'scenario': s,
                            'year': int(y),
                            'gdp_gap_pct': float(val),
                        }
                    )
    df_grouped = pd.DataFrame(grouped_rows)

    cross_rows, cum_rows = [], []
    for s in SCENARIOS_8:
        e = es_levels[s]
        reg_pct = 100 * (e / baseline - 1)
        agg = 100 * (e.sum(axis=1) / baseline.sum(axis=1) - 1)
        cum = (baseline - e).sum(axis=1).cumsum()
        for y in baseline.index:
            y_int = int(y)
            cross_rows.append(
                {
                    'scenario': s,
                    'year': y_int,
                    'aggregate_pct': float(agg[y]),
                    'mean_region_pct': float(reg_pct.loc[y].mean()),
                    'median_region_pct': float(reg_pct.loc[y].median()),
                }
            )
            v = float(cum[y])
            cum_rows.append(
                {
                    'scenario': s,
                    'year': y_int,
                    'cumulative_loss_model_million': v,
                    'cumulative_loss_pct_2023_gdp': float(100 * v / base.sum()),
                    'cumulative_loss_pct_summed_baseline_gdp': (
                        0.0
                        if y_int == base_year
                        else float(100 * v / baseline.loc[base_year + 1 : y_int].to_numpy().sum())
                    ),
                }
            )
    df_cross = pd.DataFrame(cross_rows)
    df_cum = pd.DataFrame(cum_rows)

    sign_data = {'region': list(base.index)}
    for sc, col_label in STRESS_COLUMNS_4:
        reg_2050 = 100 * (es_levels[sc].loc[end_year] / baseline.loc[end_year] - 1)
        sign_data[col_label] = [float(reg_2050[r]) for r in base.index]
    df_signs = pd.DataFrame(sign_data)

    sens_rows, regagg_rows = [], []
    cum_idx = df_cum.set_index(['scenario', 'year'])
    for s in SCENARIOS_8:
        label = SCENARIO_LABELS_8[s]
        e = es_levels[s]
        regional = 100 * (e / baseline - 1)
        global_gap = level_gap(e, baseline)
        weighted = (regional * baseline.div(baseline.sum(axis=1), axis=0)).sum(axis=1)
        if not np.allclose(global_gap, weighted, atol=1e-10, rtol=0):
            raise ValueError(f'Baseline-weighted regional identity failed for {s}')
        for y in global_gap.index:
            regagg_rows.append(
                {
                    'scenario': s,
                    'label': label,
                    'year': int(y),
                    'global_gdp_pct': float(global_gap[y]),
                    'equal_region_mean_pct': float(regional.loc[y].mean()),
                    'median_region_pct': float(regional.loc[y].median()),
                }
            )
        for rate in DISCOUNT_RATES:
            loss = -discounted_difference(e, baseline, rate=rate, base_year=base_year)
            if rate == 0:
                ref_loss = float(cum_idx.loc[(s, end_year), 'cumulative_loss_model_million'])
                if not np.isclose(loss, ref_loss, rtol=1e-10, atol=0):
                    raise ValueError(f'Undiscounted cumulative loss mismatch for {s}: {loss} vs {ref_loss}')
            sens_rows.append(
                {
                    'scenario': s,
                    'label': label,
                    'discount_rate': rate,
                    'cumulative_loss_trillion_model_usd': float(loss / 1e6),
                    'global_gdp_loss_2050_pct': float(-global_gap.loc[end_year]),
                    'equal_region_mean_loss_2050_pct': float(-regional.loc[end_year].mean()),
                    'median_region_loss_2050_pct': float(-regional.loc[end_year].median()),
                    'specification': spec_label,
                    'source_sha256': source_sha256,
                    'start_year': base_year + 1,
                    'end_year': end_year,
                    'discount_reference_year': base_year,
                    'region_count': len(base),
                }
            )
    return {
        'fig2_gdp_decomposition.csv': df_fig2,
        'fig3_fig4_grouped_gdp.csv': df_grouped,
        'crosscheck_world_gdp_20261020.csv': df_cross,
        'si_s3_4_cumulative_gdp_losses.csv': df_cum,
        'si_s4_2_stress_regional_signs_2050.csv': df_signs,
        'si_s4_3_quick_sensitivity.csv': pd.DataFrame(sens_rows),
        'si_s4_4_s4_5_regional_aggregation_timeseries.csv': pd.DataFrame(regagg_rows),
    }


def read_base_gdp_from_sum_har(sum_har_path, open_har=None):
    """Read 2023 base-year regional GDP (million model USD) from a `-SUM_Y2023.har` file."""
    if open_har is None:
        from gtappy.harpy.har_file import HarFileObj
        open_har = HarFileObj
    gdpe = open_har(str(sum_har_path))['GDPE']
    regions = [str(r).strip().lower() for r in gdpe.setElements[0]]
    values = np.asarray(gdpe.array, dtype=float)
    totals = values.sum(axis=1) if values.ndim > 1 else values.reshape(-1)
    return _normalize_base_gdp(pd.Series(totals, index=regions))


def read_chain_variables_from_sl4_dir(
    chain_dir,
    chain_name,
    variables,
    *,
    base_year=BASE_YEAR,
    end_year=END_YEAR,
    open_sl4=None,
):
    """Read annual SL4 variables across `base_year+1..end_year` and verify solver logs.

    variables: {name: expected set names, or None to skip the set-name check}. Returns ({name: {year: Series}},
    records), each Series indexed by its element labels (a MultiIndex for more than one dimension; region labels
    lower-cased), so callers align by label, never by position.
    """
    if open_sl4 is None:
        from gtappy.harpy.sl4 import SL4
        open_sl4 = lambda path: SL4(str(path), extractList=list(variables))
    directory = Path(chain_dir)
    out, records = {name: {} for name in variables}, []
    for year in range(base_year + 1, end_year + 1):
        stem = directory / str(year) / f'{chain_name}_Y{year}'
        sl4_path = stem.with_suffix('.sl4')
        log_path = stem.with_suffix('.log')
        if not sl4_path.is_file():
            raise FileNotFoundError(f'Missing solved SL4 file: {sl4_path}')
        if not log_path.is_file():
            raise FileNotFoundError(f'Missing solver log file: {log_path}')
        if 'The program has completed without error.' not in log_path.read_text(errors='replace'):
            raise ValueError(f'Solver log lacks clean completion marker: {log_path}')
        solution = open_sl4(sl4_path)
        for name, expected_sets in variables.items():
            out[name][year] = _labelled_values(solution.getVariable(name), name, expected_sets, sl4_path)
        for kind, path in (('sl4', sl4_path), ('solver_log', log_path)):
            records.append({'kind': kind, 'chain': chain_name, 'year': year, 'path': str(path),
                            'size_bytes': path.stat().st_size, 'sha256': sha256_file(path)})
    return out, records


def _labelled_values(header, name, expected_sets, source):
    """A header's values as a Series indexed by its element labels, after checking its set names when expected."""
    if header is None:
        raise ValueError(f'Variable {name} is missing from {source}')
    if expected_sets is not None:
        sets = [str(s).strip().upper() for s in (getattr(header, 'setNames', None) or [])]
        if sets != [s.upper() for s in expected_sets]:
            raise ValueError(f'{name} in {source} has sets {sets}, expected {list(expected_sets)}')
    labels = [[str(e).strip() for e in elements] for elements in header.setElements]
    # Region labels are lower-cased, as everywhere in this module; without set names (qgdp) every dimension is a region.
    region_dims = range(len(labels)) if expected_sets is None else [i for i, s in enumerate(expected_sets) if s.upper() == 'REG']
    for i in region_dims:
        labels[i] = [e.lower() for e in labels[i]]
    values = np.asarray(header.array, dtype=float)
    if len(labels) == 1:
        index = pd.Index(labels[0])
    else:
        index = pd.MultiIndex.from_product(labels)
    if index.has_duplicates:
        raise ValueError(f'Duplicate labels for {name} in {source}')
    flat = values.reshape(-1)
    if len(flat) != len(index) or not np.isfinite(flat).all():
        raise ValueError(f'Invalid or non-finite {name} values in {source}')
    return pd.Series(flat, index=index, dtype=float)


def read_chain_qgdp_from_sl4_dir(
    chain_dir,
    chain_name,
    *,
    base_year=BASE_YEAR,
    end_year=END_YEAR,
    open_sl4=None,
):
    """Read annual regional `qgdp` (%) across `base_year+1..end_year` and verify solver logs."""
    if open_sl4 is None:
        from gtappy.harpy.sl4 import SL4
        open_sl4 = lambda path: SL4(str(path), extractList=['qgdp'])
    values, records = read_chain_variables_from_sl4_dir(chain_dir, chain_name, {'qgdp': None}, base_year=base_year,
                                                        end_year=end_year, open_sl4=open_sl4)
    rows = {year: series.to_dict() for year, series in values['qgdp'].items()}
    return pd.DataFrame.from_dict(rows, orient='index').sort_index(), records


def extract_from_gtap_runs(
    baseline_dir,
    just_es_dirs,
    just_es_clean_dirs,
    *,
    baseline_base_gdp_path=None,
    baseline_base_gdp_sha256=None,
    base_year=BASE_YEAR,
    end_year=END_YEAR,
    open_har=None,
    open_sl4=None,
    scenarios=SCENARIOS_ALL_10,
):
    """Read and cross-check `base_gdp`, `baseline_ignore_dependencies`, and both ES chains of each of `scenarios`
    (all 20 chains by default)."""
    missing_es = sorted(set(scenarios) - set(just_es_dirs))
    missing_clean = sorted(set(scenarios) - set(just_es_clean_dirs))
    if missing_es:
        raise ValueError(f'Missing just_es run directory for: {missing_es}')
    if missing_clean:
        raise ValueError(f'Missing just_es_clean run directory for: {missing_clean}')

    sources = []
    first_year = str(base_year + 1)

    # Validate baseline starting GDPE first: prefer baseline's own SUM_Y2023.har; if absent,
    # require an explicit hash-verified baseline GDPE reference HAR (never assume compatibility).
    base_dir_path = Path(baseline_dir)
    baseline_sum_path = base_dir_path / first_year / f'baseline_ignore_dependencies-SUM_Y{base_year}.har'
    if baseline_sum_path.is_file():
        reference_base_gdp = read_base_gdp_from_sum_har(baseline_sum_path, open_har=open_har)
        sources.append(
            {
                'kind': 'baseline_sum_har',
                'chain': 'baseline_ignore_dependencies',
                'year': base_year,
                'path': str(baseline_sum_path),
                'size_bytes': baseline_sum_path.stat().st_size,
                'sha256': sha256_file(baseline_sum_path),
            }
        )
    else:
        if not baseline_base_gdp_path or not baseline_base_gdp_sha256:
            raise FileNotFoundError(
                f'Missing baseline base-year SUM HAR ({baseline_sum_path}); supply explicit '
                'baseline_base_gdp_path and baseline_base_gdp_sha256 rather than assuming compatibility'
            )
        ref_path = Path(baseline_base_gdp_path)
        if not ref_path.is_file():
            raise FileNotFoundError(f'Missing baseline base-GDP reference HAR: {ref_path}')
        actual_sha = sha256_file(ref_path)
        if actual_sha != baseline_base_gdp_sha256:
            raise ValueError(
                f'Baseline base-GDP reference SHA-256 mismatch for {ref_path}: '
                f'expected {baseline_base_gdp_sha256}, got {actual_sha}'
            )
        reference_base_gdp = read_base_gdp_from_sum_har(ref_path, open_har=open_har)
        sources.append(
            {
                'kind': 'baseline_base_gdp_ref_har',
                'chain': 'baseline_ignore_dependencies',
                'year': base_year,
                'path': str(ref_path),
                'size_bytes': ref_path.stat().st_size,
                'sha256': actual_sha,
            }
        )

    baseline_growth, base_recs = read_chain_qgdp_from_sl4_dir(
        base_dir_path,
        'baseline_ignore_dependencies',
        base_year=base_year,
        end_year=end_year,
        open_sl4=open_sl4,
    )
    sources.extend(base_recs)

    just_es_growth, just_es_clean_growth = {}, {}
    for arm_name, dirs_map, out_map in (
        ('just_es', just_es_dirs, just_es_growth),
        ('just_es_clean', just_es_clean_dirs, just_es_clean_growth),
    ):
        for s in scenarios:
            chain_name = f'{s}_{arm_name}'
            chain_dir = Path(dirs_map[s])
            sum_path = chain_dir / first_year / f'{chain_name}-SUM_Y{base_year}.har'
            if not sum_path.is_file():
                raise FileNotFoundError(f'Missing base-year SUM HAR: {sum_path}')
            chain_base = read_base_gdp_from_sum_har(sum_path, open_har=open_har)
            if (
                list(chain_base.index) != list(reference_base_gdp.index)
                or not np.array_equal(chain_base.to_numpy(), reference_base_gdp.to_numpy())
            ):
                raise ValueError(f'Base-year GDPE mismatch vs baseline in {sum_path}')
            sources.append(
                {
                    'kind': 'sum_har',
                    'chain': chain_name,
                    'year': base_year,
                    'path': str(sum_path),
                    'size_bytes': sum_path.stat().st_size,
                    'sha256': sha256_file(sum_path),
                }
            )
            growth, recs = read_chain_qgdp_from_sl4_dir(
                chain_dir,
                chain_name,
                base_year=base_year,
                end_year=end_year,
                open_sl4=open_sl4,
            )
            out_map[s] = growth
            sources.extend(recs)

    return reference_base_gdp, baseline_growth, just_es_growth, just_es_clean_growth, sources


def _link_new(path, payload):
    """Write payload to path through a temporary file in the same directory, then os.link, which never overwrites:
    a run stopped part way leaves either the whole file or no file under its name (the pattern of
    ngfs_pnas_helpers' definitions record)."""
    import tempfile
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name + '.')
    try:
        with os.fdopen(handle, 'wb') as out:
            out.write(payload)
        os.link(temporary, path)
    finally:
        os.unlink(temporary)


def write_gdp_tables_and_manifest(tables, output_dir, *, target, origin, sources, filenames=TABLE_FILENAMES,
                                  manifest_name='paper_gdp_tables_manifest.json', extra_bytes=None):
    """Write the CSVs (the 7 paper tables by default) and manifest cleanly; reuse only on exact match, otherwise refuse.

    extra_bytes: {file name: bytes} of other products (a rendered figure) bound into the same manifest by size and
    sha256, so that each is reused only when it matches exactly. Every product is written whole before the
    manifest, which is written last.
    """
    extra_bytes = dict(extra_bytes or {})
    out_dir = Path(output_dir)
    resolved_out = out_dir.resolve()
    resolved_bundled = BUNDLED_DATA_DIR.resolve()
    if resolved_out == resolved_bundled or resolved_bundled in resolved_out.parents:
        raise ValueError(f'Refusing to write inside bundled reference directory: {BUNDLED_DATA_DIR}')

    rendered_csvs = {}
    outputs_meta = {}
    for fname in filenames:
        df = tables[fname]
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        payload = buf.getvalue().encode('utf-8')
        rendered_csvs[fname] = payload
        outputs_meta[fname] = {
            'rows': int(len(df)),
            'cols': int(len(df.columns)),
            'sha256': hashlib.sha256(payload).hexdigest(),
        }

    for fname, payload in extra_bytes.items():
        if fname in rendered_csvs or fname == manifest_name:
            raise ValueError(f'extra output {fname} collides with a table or the manifest')
        outputs_meta[fname] = {'size_bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest()}
    products = {**rendered_csvs, **extra_bytes}

    manifest = {
        'target': target,
        'origin': origin,
        'sources': sources,
        'outputs': outputs_meta,
    }
    manifest_bytes = (json.dumps(manifest, indent=2) + '\n').encode('utf-8')
    manifest_path = out_dir / manifest_name

    if manifest_path.exists():
        existing_manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        all_match = (
            existing_manifest == manifest
            and all(
                (out_dir / fname).is_file()
                and sha256_file(out_dir / fname) == outputs_meta[fname]['sha256']
                for fname in products
            )
        )
        if all_match:
            return existing_manifest
        raise ValueError(
            f'Refusing to overwrite existing outputs in {out_dir}: target, sources, or outputs differ'
        )

    existing_partial = [fname for fname in products if (out_dir / fname).exists()]
    if out_dir.is_dir():                       # a temporary of _link_new left by a run stopped part way
        existing_partial += sorted(n for n in os.listdir(out_dir)
                                   for fname in list(products) + [manifest_name] if n.startswith('.' + fname + '.'))
    if existing_partial:
        raise ValueError(
            f'Refusing to write into {out_dir}: partial output file(s) exist without manifest: {existing_partial}'
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    for fname, payload in products.items():
        _link_new(out_dir / fname, payload)
    _link_new(manifest_path, manifest_bytes)
    return manifest


def paper_gdp_tables(p):
    """ProjectFlow task: extract and aggregate the seven GTAP GDP paper source tables.

    Production task enforces all 50 regions, 2024..2050, solver completion logs, and
    baseline + 20-arm GDPE parity. Writes only into `p.cur_dir` and publishes
    `p.paper_gdp_tables_dir` and `p.paper_gdp_tables_manifest`.
    """
    p.paper_gdp_tables_dir = p.cur_dir
    if not p.run_this:
        return p

    target = getattr(p, 'paper_results_target', None)
    if target not in ALLOWED_TARGETS:
        raise ValueError(f'p.paper_results_target must be one of {ALLOWED_TARGETS}, got {target!r}')

    groups_path = Path(getattr(p, 'paper_results_region_groups_path', DEFAULT_REGION_GROUPS_PATH))
    if not groups_path.is_file():
        raise FileNotFoundError(f'Missing region_groups JSON: {groups_path}')

    base_gdp, baseline_growth, just_es_growth, just_es_clean_growth, sources = extract_from_gtap_runs(
        baseline_dir=p.paper_results_baseline_dir,
        just_es_dirs=p.paper_results_just_es_dirs,
        just_es_clean_dirs=p.paper_results_just_es_clean_dirs,
        baseline_base_gdp_path=getattr(p, 'paper_results_baseline_base_gdp_path', None),
        baseline_base_gdp_sha256=getattr(p, 'paper_results_baseline_base_gdp_sha256', None),
    )
    sources.append(
        {
            'kind': 'region_groups_json',
            'path': str(groups_path),
            'size_bytes': groups_path.stat().st_size,
            'sha256': sha256_file(groups_path),
        }
    )
    source_sha256 = hashlib.sha256(
        json.dumps(sources, sort_keys=True).encode('utf-8')
    ).hexdigest()
    specification = getattr(p, 'paper_results_specification', target)
    region_groups = load_region_groups(groups_path, list(base_gdp.index))
    tables = build_seven_gdp_tables(
        base_gdp=base_gdp,
        baseline_growth=baseline_growth,
        just_es_growth=just_es_growth,
        just_es_clean_growth=just_es_clean_growth,
        region_groups=region_groups,
        target=target,
        specification=specification,
        source_sha256=source_sha256,
        base_year=BASE_YEAR,
        end_year=END_YEAR,
        expected_region_count=EXPECTED_REGION_COUNT,
    )
    p.paper_gdp_tables_manifest = write_gdp_tables_and_manifest(
        tables,
        p.cur_dir,
        target=target,
        origin='gtap_sl4_runs',
        sources=sources,
    )
    return p


# ------------------------------------------------------------------------------------------------- Current Policies only
# run_ngfs_pnas_current_policies.py solves the baseline and both Current Policies ES chains only. These three tables
# are its result, from the same readers and level arithmetic as the paper's tables; they are not the paper's tables.

CURRENT_POLICIES = 'current_policies'
CURRENT_POLICIES_TARGET = 'current_policies_only'
CURRENT_POLICIES_FILENAMES = ('current_policies_gdp_trajectory.csv', 'current_policies_gdp_groups.csv',
                              'current_policies_gdp_discounted.csv')
CURRENT_POLICIES_FIGURE = 'current_policies_gdp_trajectory.png'


def current_policies_tables(base_gdp, baseline_growth, just_es_growth, just_es_clean_growth, region_groups):
    """World trajectory of both arms against the baseline, the region and income groups, and the discounted sums."""
    baseline = reconstruct_levels(baseline_growth, base_gdp)
    e, k = reconstruct_levels(just_es_growth, base_gdp), reconstruct_levels(just_es_clean_growth, base_gdp)
    ep, kp = level_gap(e, baseline), level_gap(k, baseline)
    dp = 100 * (e - k).sum(axis=1) / baseline.sum(axis=1)
    if not np.allclose(ep, kp + dp, atol=1e-10, rtol=0):
        raise ValueError('Decomposition identity failed for current_policies')
    trajectory = pd.DataFrame(dict(scenario=CURRENT_POLICIES, year=[int(y) for y in baseline.index],
                                   just_es_pct=ep.values, just_es_clean_pct=kp.values, difference_pp=dp.values,
                                   difference_gdp_level=(e - k).sum(axis=1).values))
    rows = [dict(scenario=CURRENT_POLICIES, arm=arm, partition=partition, group=group, year=int(y), gdp_gap_pct=float(v))
            for partition in ('GEOGRAPHIC_REGIONS', 'INCOME_GROUPS')
            for group, regions in region_groups[partition].items()
            for arm, levels in (('just_es', e), ('just_es_clean', k))
            for y, v in level_gap(levels, baseline, regions).items()]
    # Discounted to the base year with signs kept, in GDPE units (million model USD); no currency conversion.
    discounted = pd.DataFrame([dict(scenario=CURRENT_POLICIES, rate=r, units='million model USD, discounted to 2023',
                                    just_es_minus_baseline=discounted_difference(e, baseline, rate=r),
                                    just_es_clean_minus_baseline=discounted_difference(k, baseline, rate=r),
                                    just_es_minus_just_es_clean=discounted_difference(e, k, rate=r))
                               for r in DISCOUNT_RATES])
    return dict(zip(CURRENT_POLICIES_FILENAMES, (trajectory, pd.DataFrame(rows), discounted)))


def current_policies_gdp(p):
    """ProjectFlow task body: the three Current Policies tables and their figure, from the sources
    configure_computed_sources set. The figure is rendered before anything is written and bound into the manifest."""
    p.current_policies_gdp_dir = p.cur_dir
    if not p.run_this:
        return p
    groups_path = Path(p.paper_results_region_groups_path)
    base_gdp, baseline_growth, just_es_growth, just_es_clean_growth, sources = extract_from_gtap_runs(
        baseline_dir=p.paper_results_baseline_dir,
        just_es_dirs=p.paper_results_just_es_dirs,
        just_es_clean_dirs=p.paper_results_just_es_clean_dirs,
        baseline_base_gdp_path=getattr(p, 'paper_results_baseline_base_gdp_path', None),
        baseline_base_gdp_sha256=getattr(p, 'paper_results_baseline_base_gdp_sha256', None),
        scenarios=(CURRENT_POLICIES,),
    )
    sources.append({'kind': 'region_groups_json', 'path': str(groups_path), 'size_bytes': groups_path.stat().st_size,
                    'sha256': sha256_file(groups_path)})
    tables = current_policies_tables(base_gdp, baseline_growth, just_es_growth[CURRENT_POLICIES],
                                     just_es_clean_growth[CURRENT_POLICIES],
                                     load_region_groups(groups_path, list(base_gdp.index)))
    import ngfs_pnas_figures
    figure = ngfs_pnas_figures.render_current_policies_gdp_png(tables[CURRENT_POLICIES_FILENAMES[0]])
    p.current_policies_gdp_manifest = write_gdp_tables_and_manifest(
        tables, p.cur_dir, target=CURRENT_POLICIES_TARGET, origin='gtap_sl4_runs', sources=sources,
        filenames=CURRENT_POLICIES_FILENAMES, manifest_name='current_policies_gdp_manifest.json',
        extra_bytes={CURRENT_POLICIES_FIGURE: figure})
    return p
