"""SI Tables S6, S7 and S8: sector shares of 2023 GDP, sector output and exports in 2050, and the GDP expenditure
components in 2050.

Definitions are the model's own (gtapv7-aez-rd.tab):
  - COST (ACTS x REG x COSTS): IntDom, IntImp, each endowment at purchaser's prices (EVFP, factor-use taxes
    included), and PTAX, the production tax. GDPI: the endowments plus IndTaxes (indirect taxes net of factor-use
    taxes). GDPE: Household, Investment, Government, Exports (FOB), IntnlMargins, Imports (CIF, stored negative).
  - qo(a,r) is activity output weighted by VOS = the COST row without PTAX. qxw(c,r) is exports at FOB weights,
    VXW = sum_d VFOB(c,r,d), plus VST(c,r) for a margin commodity.
  - qp, qinv, qg, qfobxw, qstxw and qmwreg are the six GDPE components' quantity indices; qgdp is their
    GDPE-weighted sum within one solution.

Levels: each cell's 2023 value compounded by its annual percent changes (the GDP tables' arithmetic), summed over
regions, and compared with the baseline in 2050. The component changes are chain-linked and do not add up to the GDP
change. A zero 2023 value gives an undefined change, reported as such with both levels.
"""
from pathlib import Path

import numpy as np
import pandas as pd

import ngfs_pnas_gdp_tables as gdp

BASELINE = 'baseline_ignore_dependencies'
WORLD = 'world'
NON_ENDOWMENT_COSTS = ('IntDom', 'IntImp', 'PTAX')
S6_FILENAMES = ('si_s6_sector_gdp_shares_2023.csv', 'si_s6_gdp_accounting_2023.csv', 'si_s6_cost_components_2023.csv')
S7_S8_FILENAMES = ('si_s7_sector_output_exports_2050.csv', 'si_s8_expenditure_components_2050.csv')
S7_SCENARIOS = ('current_policies', 'current_policies-es20')
S8_SCENARIOS = tuple(gdp.SCENARIOS_ALL_10)
# measure: (SL4 variable, its sets)
S7_MEASURES = {'activity_output': ('qo', ('ACTS', 'REG')), 'exports_fob': ('qxw', ('COMM', 'REG'))}
# component: (GDPE item, SL4 variable, sign in the 2023 GDP identity)
S8_COMPONENTS = {
    'household': ('Household', 'qp', 1),
    'investment': ('Investment', 'qinv', 1),
    'government': ('Government', 'qg', 1),
    'exports_nonmargin': ('Exports', 'qfobxw', 1),
    'exports_margin': ('IntnlMargins', 'qstxw', 1),
    'imports': ('Imports', 'qmwreg', -1),
}
S8_DERIVED = {'exports_total': ('Exports+IntnlMargins', 'qfobxw+qstxw', 1), 'gdp': ('GDP', 'qgdp', 1)}
CHAIN_LINKED = 'chain-linked percent change of the 2050 level vs the baseline (not an additive contribution)'
# Source consistency of float32 HAR sums, per region: |a - b| <= 1e-6 * |b| + 1e-6 (million USD). Not a tolerance on
# results; the held 2023 sources differ by at most 4.8e-8 relative.
RELATIVE_TOLERANCE = 1e-6
ABSOLUTE_TOLERANCE = 1e-6


def read_sum_har(path, open_har=None):
    """GDPE, GDPI and COST of a 2023 SUM file, each a Series indexed by its labels (regions lower-cased)."""
    if open_har is None:
        from gtappy.harpy.har_file import HarFileObj
        open_har = HarFileObj
    har = open_har(str(path))
    return {name: gdp._labelled_values(har[name], name, sets, path)
            for name, sets in (('GDPE', ('REG', 'GDPEX')), ('GDPI', ('REG', 'GDPIN')), ('COST', ('ACTS', 'REG', 'COSTS')))}


def read_export_weights(basedata_path, open_har=None):
    """VXW(c,r) = sum_d VFOB(c,r,d) + VST(c,r) for margin commodities, from the 2023 GTAPDATA file (comm x reg)."""
    if open_har is None:
        from gtappy.harpy.har_file import HarFileObj
        open_har = HarFileObj
    har = open_har(str(basedata_path))
    release = ' '.join(str(x).strip() for x in np.asarray(har['DREL'].array).reshape(-1))
    if 'Y2023' not in release.split():
        raise ValueError(f'{basedata_path} is release {release!r}, not 2023 data')
    vfob = gdp._labelled_values(har['VFOB'], 'VFOB', ('COMM', 'REG', 'REG'), basedata_path)
    vst = gdp._labelled_values(har['VST'], 'VST', ('MARG', 'REG'), basedata_path)
    vxw = vfob.groupby(level=[0, 1]).sum().unstack()
    margins = vst.unstack()
    if not set(margins.index) <= set(vxw.index):
        raise ValueError(f'Margin commodities {list(margins.index)} are not all commodities in {basedata_path}')
    vxw.loc[margins.index] = vxw.loc[margins.index].add(margins.reindex(columns=vxw.columns), fill_value=0)
    return vxw, vfob.groupby(level=1).sum(), vst.groupby(level=1).sum()


def _close(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return a.shape == b.shape and np.allclose(a, b, rtol=RELATIVE_TOLERANCE, atol=ABSOLUTE_TOLERANCE)


def check_export_weights(gdpe, exports_by_region, margins_by_region, source):
    """Refuse export weights whose regional totals differ from the chain's own 2023 GDPE Exports and IntnlMargins."""
    table = gdpe.unstack()
    for item, totals in (('Exports', exports_by_region), ('IntnlMargins', margins_by_region)):
        expected = table[item]
        got = totals.reindex(expected.index)
        if got.isna().any() or not _close(got, expected):
            raise ValueError(f'{source}: {item} totals differ from the 2023 GDPE')


def endowments_and_costs(cost, gdpi):
    """COST as a sector x region x item frame, after checking COSTS = IntDom + IntImp + ENDW + PTAX by label."""
    frame = cost.unstack()
    endowments = [e for e in gdpi.index.get_level_values(1).unique() if e != 'IndTaxes']
    expected = set(endowments) | set(NON_ENDOWMENT_COSTS)
    if set(frame.columns) != expected:
        raise ValueError(f'COST items {sorted(frame.columns)} differ from IntDom, IntImp, PTAX and the GDPI endowments')
    return frame, endowments


def build_s6_tables(gdpe, gdpi, cost):
    """S6: per-sector factor payments and production tax as shares of world GDP, the accounting that ties them to
    GDP, and the raw COST components (so a caption choice needs no rerun)."""
    frame, endowments = endowments_and_costs(cost, gdpi)
    factor = frame[endowments].sum(axis=1)
    by_sector = pd.DataFrame({'factor_payments': factor.groupby(level=0).sum(),
                              'production_tax': frame['PTAX'].groupby(level=0).sum(),
                              'intermediate_domestic': frame['IntDom'].groupby(level=0).sum(),
                              'intermediate_imported': frame['IntImp'].groupby(level=0).sum()})
    sectors = list(dict.fromkeys(cost.index.get_level_values(0)))
    by_sector = by_sector.reindex(sectors)
    world_gdp = float(gdpe.sum())
    shares = by_sector.assign(
        output_value_vos=by_sector.factor_payments + by_sector.intermediate_domestic + by_sector.intermediate_imported,
        factor_payments_share_of_world_gdp_pct=100 * by_sector.factor_payments / world_gdp,
        factor_payments_plus_production_tax_share_of_world_gdp_pct=100 * (by_sector.factor_payments + by_sector.production_tax) / world_gdp,
    ).rename_axis('sector_label').reset_index()
    shares.insert(1, 'units', 'million USD, 2023')

    gdpe_r, gdpi_r = gdpe.unstack(), gdpi.unstack()
    factor_r = factor.groupby(level=1).sum().reindex(gdpe_r.index)
    accounting = pd.DataFrame({
        'gdp_expenditure': gdpe_r.sum(axis=1),
        'gdp_income': gdpi_r.sum(axis=1),
        'factor_payments_cost': factor_r,
        'factor_payments_gdpi': gdpi_r[endowments].sum(axis=1),
        'production_tax': frame['PTAX'].groupby(level=1).sum().reindex(gdpe_r.index),
        'indirect_taxes_net_of_factor_taxes': gdpi_r['IndTaxes'],
    })
    if not _close(accounting.factor_payments_cost, accounting.factor_payments_gdpi):
        raise ValueError('COST endowment payments differ from GDPI endowments')
    accounting.loc[WORLD] = accounting.sum()
    accounting['indirect_taxes_not_in_sector_rows'] = accounting.indirect_taxes_net_of_factor_taxes - accounting.production_tax
    accounting['expenditure_minus_income'] = accounting.gdp_expenditure - accounting.gdp_income
    accounting = accounting.rename_axis('region').reset_index()
    accounting.insert(1, 'units', 'million USD, 2023')

    components = cost.rename('value_usd_million_2023').rename_axis(['sector_label', 'region', 'cost_item']).reset_index()
    return dict(zip(S6_FILENAMES, (shares, accounting, components)))


def compound(weights, growth_by_year, base_year=gdp.BASE_YEAR, end_year=gdp.END_YEAR):
    """end_year level of every cell: its base_year value times the product of (1 + annual % / 100). Labels align."""
    years = list(range(base_year + 1, end_year + 1))
    if sorted(growth_by_year) != years:
        raise ValueError(f'Growth years must be {base_year + 1}..{end_year}, got {sorted(growth_by_year)}')
    if (weights < 0).any() or not np.isfinite(weights).all():
        raise ValueError('2023 weights must be finite and non-negative')
    factor = pd.Series(1.0, index=weights.index)
    for year in years:
        g = growth_by_year[year]
        if set(g.index) != set(weights.index):
            raise ValueError(f'Year {year} labels differ from the 2023 weights')
        g = g.reindex(weights.index)
        if (g <= -100).any():
            raise ValueError(f'Year {year} has a change at or below -100%')
        factor = factor * (1 + g / 100)
    return weights * factor


def _rows(base, baseline, scenario, extra):
    """One row per region and the world: levels and the percent change, undefined where the baseline level is 0."""
    rows = []
    totals = {WORLD: (base.sum(), baseline.sum(), scenario.sum())}
    cells = {r: (base[r], baseline[r], scenario[r]) for r in base.index}
    for region, (b, bl, sc) in {**cells, **totals}.items():
        defined = bl > 0
        rows.append({**extra, 'region': region, 'base_2023_value': float(b), 'baseline_2050_level': float(bl),
                     'scenario_2050_level': float(sc),
                     'pct_change_vs_baseline': float(100 * (sc / bl - 1)) if defined else np.nan,
                     'status': 'defined' if defined else 'undefined_zero_base'})
    return rows


def read_sector_names(path, expected_labels):
    """{sector label: name} from the locked labels file (gtapv7_c26_id, _label, _name), after checking that its labels
    are unique, its names nonempty and its labels exactly `expected_labels`."""
    frame = pd.read_csv(path, encoding='utf-8-sig', dtype=str)
    if not {'gtapv7_c26_label', 'gtapv7_c26_name'} <= set(frame.columns):
        raise ValueError(f'{path} lacks gtapv7_c26_label or gtapv7_c26_name')
    labels, names = frame['gtapv7_c26_label'].str.strip(), frame['gtapv7_c26_name'].fillna('').str.strip()
    if labels.duplicated().any():
        raise ValueError(f'Duplicate sector labels in {path}: {sorted(labels[labels.duplicated()])}')
    if (names == '').any() or (labels == '').any():
        raise ValueError(f'Empty sector label or name in {path}')
    if set(labels) != set(expected_labels):
        raise ValueError(f'Sector labels in {path} differ from the model sectors: missing '
                         f'{sorted(set(expected_labels) - set(labels))}, extra {sorted(set(labels) - set(expected_labels))}')
    return dict(zip(labels, names))


def with_sector_names(table, names):
    """`table` with sector_name inserted after sector_label, joined by label; every other column unchanged."""
    out = table.copy()
    out.insert(out.columns.get_loc('sector_label') + 1, 'sector_name', out['sector_label'].map(names))
    if out['sector_name'].isna().any():
        raise ValueError(f'No sector name for {sorted(set(out.sector_label[out.sector_name.isna()]))}')
    return out


def _file_record(kind, path):
    path = Path(path)
    return {'kind': kind, 'path': str(path), 'size_bytes': path.stat().st_size, 'sha256': gdp.sha256_file(path)}


def build_s7_table(vos, vxw, growth, scenarios=S7_SCENARIOS):
    """S7: activity output (qo, 2023 VOS weights) and exports (qxw, 2023 VXW weights) by sector, region and world.

    vos, vxw: sector x region frames. growth: {chain: {variable: {year: Series}}}.
    """
    rows = []
    for measure, weights in (('activity_output', vos), ('exports_fob', vxw)):
        variable = S7_MEASURES[measure][0]
        stacked = weights.stack()
        base = compound(stacked, growth[BASELINE][variable])
        for scenario in scenarios:
            level = compound(stacked, growth[f'{scenario}_just_es'][variable])
            for sector in weights.index:
                rows += _rows(stacked[sector], base[sector], level[sector],
                              {'measure': measure, 'variable': variable, 'sector_label': sector, 'scenario': scenario})
    out = pd.DataFrame(rows)
    out['units'] = 'million USD at 2023 values'
    out['note'] = CHAIN_LINKED
    return out


def build_s8_table(gdpe, growth, scenarios=S8_SCENARIOS):
    """S8: the six GDPE components, exports combined, and GDP, by region and world.

    Imports are compared as a positive level; their sign in the 2023 identity is kept in identity_sign. GDP is qgdp
    on 2023 GDPE GDP, the paper's GDP arithmetic, and is checked against it.
    """
    table = gdpe.unstack()
    regions = list(table.index)
    rows = []
    for scenario in scenarios:
        chain = growth[f'{scenario}_just_es']
        levels = {}
        for component, (item, variable, sign) in S8_COMPONENTS.items():
            weights = sign * table[item]
            levels[component] = (weights, compound(weights, growth[BASELINE][variable]), compound(weights, chain[variable]))
        exports = [levels[c] for c in ('exports_nonmargin', 'exports_margin')]
        levels['exports_total'] = tuple(a + b for a, b in zip(*exports))
        gdp_weights = table.sum(axis=1)
        levels['gdp'] = (gdp_weights, compound(gdp_weights, growth[BASELINE]['qgdp']), compound(gdp_weights, chain['qgdp']))
        for component, (b, bl, sc) in levels.items():
            item, variable, sign = {**S8_COMPONENTS, **S8_DERIVED}[component]
            rows += _rows(b.reindex(regions), bl.reindex(regions), sc.reindex(regions),
                          {'component': component, 'gdpe_item': item, 'variable': variable, 'identity_sign': sign,
                           'scenario': scenario})
        _check_gdp_parity(gdp_weights, growth[BASELINE]['qgdp'], chain['qgdp'], levels['gdp'], scenario)
    out = pd.DataFrame(rows)
    out['units'] = 'million USD at 2023 values'
    out['note'] = CHAIN_LINKED
    return out


def _check_gdp_parity(base_gdp, baseline_growth, scenario_growth, levels, scenario):
    """The S8 GDP change must equal the GDP tables' own (reconstruct_levels, level_gap)."""
    frame = lambda g: pd.DataFrame({y: s for y, s in g.items()}).T
    baseline = gdp.reconstruct_levels(frame(baseline_growth), base_gdp)
    shocked = gdp.reconstruct_levels(frame(scenario_growth), base_gdp)
    expected = float(gdp.level_gap(shocked, baseline).loc[gdp.END_YEAR])
    got = 100 * (levels[2].sum() / levels[1].sum() - 1)
    if not np.isclose(got, expected, rtol=0, atol=1e-9):
        raise ValueError(f'{scenario}: S8 GDP change {got} differs from the GDP tables {expected}')


def _sum_record(kind, chain, path):
    path = Path(path)
    return {'kind': kind, 'chain': chain, 'year': gdp.BASE_YEAR, 'path': str(path),
            'size_bytes': path.stat().st_size, 'sha256': gdp.sha256_file(path)}


def baseline_sum_path(baseline_dir, reference_path=None, reference_sha256=None):
    """The baseline's own 2023 SUM file, else the hash-checked reference configure_computed_sources named."""
    own = Path(baseline_dir) / str(gdp.START_YEAR) / f'{BASELINE}-SUM_Y{gdp.BASE_YEAR}.har'
    if own.is_file():
        return own
    if not reference_path or not reference_sha256 or not Path(reference_path).is_file():
        raise FileNotFoundError(f'Missing the baseline 2023 SUM file {own} and no hash-checked reference')
    if gdp.sha256_file(reference_path) != reference_sha256:
        raise ValueError(f'2023 SUM reference {reference_path} does not match its recorded sha256')
    return Path(reference_path)


def s6_tables(p):
    """S6 from the baseline's 2023 SUM file, into p.cur_dir."""
    path = baseline_sum_path(p.paper_results_baseline_dir, getattr(p, 'paper_results_baseline_base_gdp_path', None),
                             getattr(p, 'paper_results_baseline_base_gdp_sha256', None))
    sums = read_sum_har(path)
    tables = build_s6_tables(sums['GDPE'], sums['GDPI'], sums['COST'])
    names = read_sector_names(p.paper_results_sector_labels_path, sums['COST'].index.get_level_values(0))
    tables[S6_FILENAMES[0]] = with_sector_names(tables[S6_FILENAMES[0]], names)
    sources = [_sum_record('sum_har', BASELINE, path), _file_record('sector_labels', p.paper_results_sector_labels_path)]
    return gdp.write_gdp_tables_and_manifest(tables, p.cur_dir, target=p.paper_results_target, origin='gtap_sum_har',
                                             sources=sources, filenames=S6_FILENAMES,
                                             manifest_name='paper_s6_tables_manifest.json')


def s7_s8_tables(p, open_har=None, open_sl4=None):
    """S7 and S8 from the baseline and the just_es chains, into p.cur_dir. Refuses, naming it, any missing chain,
    year, variable or label, and any chain whose 2023 data differ from the baseline's; nothing is written then."""
    path = baseline_sum_path(p.paper_results_baseline_dir, getattr(p, 'paper_results_baseline_base_gdp_path', None),
                             getattr(p, 'paper_results_baseline_base_gdp_sha256', None))
    sums = read_sum_har(path, open_har=open_har)
    sources = [_sum_record('sum_har', BASELINE, path), _sum_record('gtapdata_2023', None, p.paper_results_basedata_path)]
    vxw, exports, margins = read_export_weights(p.paper_results_basedata_path, open_har=open_har)
    check_export_weights(sums['GDPE'], exports, margins, p.paper_results_basedata_path)
    frame, endowments = endowments_and_costs(sums['COST'], sums['GDPI'])
    vos = frame[['IntDom', 'IntImp'] + endowments].sum(axis=1).unstack()

    variables = {name: sets for name, sets in S7_MEASURES.values()}
    variables.update({v: ('REG',) for _, v, _ in S8_COMPONENTS.values()})
    variables['qgdp'] = ('REG',)
    chains = {BASELINE: Path(p.paper_results_baseline_dir)}
    missing = sorted(s for s in S8_SCENARIOS if s not in p.paper_results_just_es_dirs)
    if missing:
        raise ValueError(f'No just_es chain directory configured for {missing}')
    chains.update({f'{s}_just_es': Path(p.paper_results_just_es_dirs[s]) for s in S8_SCENARIOS})
    growth = {}
    for chain, directory in chains.items():
        if chain != BASELINE:
            own = directory / str(gdp.START_YEAR) / f'{chain}-SUM_Y{gdp.BASE_YEAR}.har'
            if not own.is_file():
                raise FileNotFoundError(f'Missing 2023 SUM file of {chain}: {own}')
            if not all(read_sum_har(own, open_har=open_har)[k].equals(sums[k]) for k in sums):
                raise ValueError(f'2023 GDPE, GDPI or COST of {chain} differ from the baseline ({own})')
            sources.append(_sum_record('sum_har', chain, own))
        growth[chain], records = gdp.read_chain_variables_from_sl4_dir(directory, chain, variables, open_sl4=open_sl4)
        sources += records
    names = read_sector_names(p.paper_results_sector_labels_path, sums['COST'].index.get_level_values(0))
    sources.append(_file_record('sector_labels', p.paper_results_sector_labels_path))
    s7 = with_sector_names(build_s7_table(vos, vxw, growth), names)
    tables = dict(zip(S7_S8_FILENAMES, (s7, build_s8_table(sums['GDPE'], growth))))
    return gdp.write_gdp_tables_and_manifest(tables, p.cur_dir, target=p.paper_results_target, origin='gtap_sl4_runs',
                                             sources=sources, filenames=S7_S8_FILENAMES,
                                             manifest_name='paper_s7_s8_tables_manifest.json')
