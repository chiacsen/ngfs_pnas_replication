"""SI Appendix figures (si_20261104q.docx) drawn from bundled tables, with the plotting code of their generators.

Called by ngfs_pnas_figures.py. Each function names the generator it follows. S.3.6 is drawn from a
bundled display grid derived once from the two 300 m SEALS rasters (paper_figures/derive_si_s3_6_display_grid.py).
"""
import hashlib
import json
import os
import textwrap

import numpy as np
import pandas as pd

ORDINARY = ['net_zero', 'below_2c', 'low_demand', 'ndcs', 'delayed_transition', 'fragmented_world', 'current_policies']
# Preserved figure4a() Panel A LCOV definitions (climate-only just_cc 2050 minus 2050 baseline, 1000 ha -> Mha).
S3_6_BASELINE = 'baseline_ignore_dependencies'
S3_6_EXPECTED_AEZS = tuple(f'AEZ{i}' for i in range(1, 19))
S3_6_EXPECTED_LCOV = ('Builtupland', 'Cropland', 'Forestland', 'Otherland', 'Pastureland', 'SavnGrasland', 'Shrubland')
S3_6_EXPECTED_REGIONS = 50
S3_6_CLASSES = {
    'Cropland': ('Cropland',),
    'Forest': ('Forestland',),
    'Grassland': ('Pastureland', 'SavnGrasland'),
    'Other natural': ('Shrubland', 'Otherland'),
    'Urban': ('Builtupland',),
}
S3_6_COMPUTED_FILES = (
    'si_s3_6_panel_a_land_change_mha.csv',
    'si_s3_6_panel_a_direct_diagnostic.csv',
    'si_s3_6_display_grid.npz',
    'si_s3_6_display_panels.csv',
)
S3_6_MANIFEST_NAME = 'paper_s3_6_data_manifest.json'
SI_DATA_MANIFEST_NAME = 'paper_si_data_manifest.json'
SI_DATA_FILES = (
    'si_s3_1_weighted_scaled_crop_land_input.csv',
    'si_s3_1_weighted_input_summary_values.csv',
    'si_s3_2_shock_trajectories.csv',
    'si_s3_3_shock_observations_2050.csv.gz',
    'si_s3_5_magpie_native_area_changes.csv',
)
SI_DATA_ITEMS = ('si_figure_s3_1', 'si_figure_s3_2', 'si_figure_s3_3', 'si_figure_s3_5')
SI_YEARS = tuple(range(2024, 2051))
MAGPIE_YEARS = (2020, 2030, 2040, 2050)
MAGPIE_CLASSES = {
    'Cropland': ('crop',),
    'Pasture': ('past',),
    'Forest': ('primforest', 'secdforest', 'forestry'),
    'Other natural': ('other',),
    'Urban': ('urban',),
}
HAR_SHOCK_FAMILIES = (
    ('Timber', 'timber_aoall', '', ('TMBR',)),
    ('Pollination', 'pollination_aoall', '', ('PLVF', 'PLOS', 'PLOC', 'PLPF', 'PLGR')),
    ('Fisheries', 'fisheries', '', ('FISH',)),
    ('Erosion channel', 'combined_afeall', 'combined_afeall', ('AFEL',)),
)
# reproduce_manuscript_panels.py names and colours (S.3.2, S.3.3)
PANEL_SCENARIOS = ORDINARY + ['current_policies-es20']
PANEL_NAMES = ['Net Zero', 'Below 2°C', 'Low Demand', 'NDCs', 'Delayed Transition', 'Fragmented World', 'Current Policies', 'ES20 / Stress']
PANEL_COLORS = ['#48915e', '#6db879', '#478e9c', '#775391', '#9c72aa', '#dd7467', '#b64e41', '#333333']
SERVICES = [('Timber', ['TMBR']), ('Pollination', ['PLVF', 'PLOS', 'PLOC', 'PLPF', 'PLGR']), ('Fisheries', ['FISH']), ('Erosion channel', ['AFEL'])]


def data(figure_dir, name):
    return os.path.join(figure_dir, 'data', name)


def finish(ax):
    ax.axhline(0, c='gray', lw=.5)
    ax.set_xticks([2023, 2030, 2040, 2050])
    ax.set_xlim(2023, 2050)
    ax.grid(alpha=.15)


def stamp(fig, written):
    """Label a computed image as computed (see ngfs_pnas_figures.Written). A plain list adds nothing."""
    from ngfs_pnas_figures import stamp as render_stamp
    render_stamp(fig, written)


def panel_save(fig, output_dir, name, title, caption, written):
    """reproduce_manuscript_panels.py's save."""
    fig.suptitle(title, fontsize=15)
    fig.text(.02, .015, caption, fontsize=8)
    fig.tight_layout(rect=(0, .075, 1, .95))
    stamp(fig, written)
    for ext in ['png', 'pdf']:
        path = os.path.join(output_dir, name + '.' + ext)
        fig.savefig(path, dpi=180)
        written.append(path)


def plain_save(fig, output_dir, name, dpi, written, **kwargs):
    stamp(fig, written)
    for ext in ['png', 'pdf']:
        path = os.path.join(output_dir, name + '.' + ext)
        fig.savefig(path, dpi=dpi, **kwargs)
        written.append(path)


def si_s3_1(figure_dir, output_dir, written):
    """make_climate_panels_revised.py, replot path (no --levels), with make_gdp_figures.py's palette."""
    import matplotlib.pyplot as plt
    scenarios = {'net_zero': ('Net Zero', '#1c7d45'), 'below_2c': ('Below 2°C', '#2bbf6a'), 'low_demand': ('Low Demand', '#43e5c5'),
                 'ndcs': ('NDCs', '#6c3484'), 'delayed_transition': ('Delayed Transition', '#a163ba'),
                 'fragmented_world': ('Fragmented World', '#e85040'), 'current_policies': ('Current Policies', '#c0392b')}
    groups = {'net_zero': ('RCP2.6', ['below_2c', 'low_demand']), 'ndcs': ('RCP4.5', ['delayed_transition']),
              'current_policies': ('RCP7.0', ['fragmented_world'])}
    source = pd.read_csv(data(figure_dir, 'si_s3_1_weighted_input_summary_values.csv'))
    scaled = pd.read_csv(data(figure_dir, 'si_s3_1_weighted_scaled_crop_land_input.csv'))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2))
    ax = axes[0]
    for key, (label, members) in groups.items():
        fed = scaled[scaled.scenario == key].sort_values('year')
        for member in members:  # scenarios sharing an RCP share a crop curve
            np.testing.assert_allclose(fed.weighted_mean.values, scaled[scaled.scenario == member].sort_values('year').weighted_mean.values, atol=1e-9)
        ax.plot(fed.year, fed.weighted_mean, color=scenarios[key][1], lw=1.8, label=label)
    ax.set_title('Crop yield (land-productivity input)', loc='left')
    ax.set_ylabel('Weighted shock (%)')
    ax.legend(loc='upper center', bbox_to_anchor=(.5, -.13), ncol=3, fontsize=8, frameon=False)
    ax = axes[1]
    lab = source[source.service == 'Labour']
    for key, (label, color) in scenarios.items():
        r = lab[lab.scenario == key].sort_values('year')
        ax.plot(r.year, r.weighted_mean, color=color, lw=1.8, label=label)
    ax.set_title('Labour', loc='left')
    ax.set_ylabel('Weighted shock (%)')
    ax.legend(loc='upper center', bbox_to_anchor=(.5, -.13), ncol=3, fontsize=8, frameon=False)
    for ax in axes:
        ax.set_xticks([2023, 2030, 2040, 2050])
        ax.axhline(0, color='#888888', lw=.6)
        ax.grid(alpha=.15)
        ax.spines[['top', 'right']].set_visible(False)
    fig.suptitle('Climate shock trajectories')
    fig.tight_layout(rect=(0, .02, 1, .95))
    plain_save(fig, output_dir, 'si_figure_s3_1', 220, written)
    plt.close(fig)


def si_s3_2(figure_dir, output_dir, written):
    """reproduce_manuscript_panels.py shock_trajectories block, from its saved shock_trajectories.csv."""
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    tr = pd.read_csv(data(figure_dir, 'si_s3_2_shock_trajectories.csv'))
    fig, axs = plt.subplots(4, 2, figsize=(13, 12), sharex=True)
    for row, (title, hs) in enumerate(SERVICES):
        for col, ss in enumerate([PANEL_SCENARIOS, PANEL_SCENARIOS[:-1]]):
            ax = axs[row, col]
            for s in ss:
                z = tr[(tr.scenario == s) & tr.header.isin(hs)].groupby('year')['mean'].mean()
                z.loc[2023] = 0
                z = z.sort_index()
                ax.plot(z.index, z, color=PANEL_COLORS[PANEL_SCENARIOS.index(s)], label=PANEL_NAMES[PANEL_SCENARIOS.index(s)])
            finish(ax)
            ax.set_title(title + (' — with ES20' if col == 0 else ' — ordinary scenarios'))
            ax.set_ylabel('Mean cumulative input shock (%)')
    axs[-1, 0].legend(fontsize=7, ncol=2)
    axs[-1, 1].legend(fontsize=7, ncol=2)
    panel_save(fig, output_dir, 'si_figure_s3_2', 'Cumulative delivered ES shock trajectories',
               'Document paired trajectory layout, restricted to services fed to these solves. Unweighted mean of actual input cells.\n'
               'Carbon is not a CGE shock; its separate physical/carbon-value panel is retained pending source matching.', written)
    plt.close(fig)


def si_s3_3(figure_dir, output_dir, written):
    """reproduce_manuscript_panels.py shock_distributions block (seven ordinary scenarios).

    Reads every plotted observation, exported exactly from selected_shocks.json (sha256 5929e48b...) in its
    original concatenation order; float_precision='round_trip' keeps every value bit-identical.
    """
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    obs = pd.read_csv(data(figure_dir, 'si_s3_3_shock_observations_2050.csv.gz'), float_precision='round_trip')
    expected = {'Timber': 50, 'Pollination': 250, 'Fisheries': 50, 'Erosion channel': 32500}
    counts = obs.groupby(['service', 'scenario']).size()
    if set(obs.scenario) != set(ORDINARY) or any(counts[(k, s)] != n for k, n in expected.items() for s in ORDINARY):
        raise SystemExit('REFUSING: S.3.3 observations are not the expected cells per service and scenario')
    fig, axs = plt.subplots(2, 2, figsize=(15, 9))
    for ax, (title, hs) in zip(axs.flat, SERVICES):
        vals = [obs[(obs.service == title) & (obs.scenario == s)].cumulative_shock_2050_pct.to_numpy() for s in ORDINARY]
        bx = ax.boxplot(vals, orientation='horizontal', tick_labels=PANEL_NAMES[:-1], patch_artist=True, flierprops={'marker': '.', 'markersize': 3})
        for box, col in zip(bx['boxes'], PANEL_COLORS):
            box.set_facecolor(col)
            box.set_alpha(.6)
        ax.invert_yaxis()
        ax.axvline(0, c='gray', lw=.5)
        ax.set_title(title)
        ax.set_xlabel('Cumulative delivered input shock in 2050 (%)')
        ax.grid(axis='x', alpha=.15)
    panel_save(fig, output_dir, 'si_figure_s3_3', 'Distribution of delivered ecosystem-service shocks',
               'Document four-panel distribution layout; compounded actual annual HAR inputs. Timber and fish: 50 regional cells.\n'
               'Pollination: five sectors × 50 regions; erosion: all factor × sector × region cells, including zeros. No winsorization.', written)
    plt.close(fig)


def si_s3_4(figure_dir, output_dir, written):
    """reproduce_manuscript_panels.py current_policies_losses block, from the saved cumulative losses and world gap."""
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    c = pd.read_csv(data(figure_dir, 'si_s3_4_cumulative_gdp_losses.csv'))
    w = pd.read_csv(data(figure_dir, 'crosscheck_world_gdp_20261020.csv'))
    cumulative = c[c.scenario == 'current_policies'].set_index('year').cumulative_loss_model_million.sort_index()
    gap = w[w.scenario == 'current_policies'].set_index('year').aggregate_pct.sort_index()
    loss = cumulative.diff().fillna(cumulative)  # annual baseline-minus-scenario GDP, model USD million
    fig, axs = plt.subplots(1, 3, figsize=(16, 4.8))
    for ax, v, title, unit in zip(axs, [-gap, loss / 1000, cumulative / 1000],
                                  ['A. GDP shortfall in each year', 'B. Annual GDP shortfall', 'C. Sum of annual shortfalls'],
                                  ['Percent of same-year baseline GDP', 'Billion model USD', 'Billion model USD, 2024–2050']):
        ax.plot(v.index, v, color=PANEL_COLORS[6])
        ax.fill_between(v.index, 0, v, color=PANEL_COLORS[6], alpha=.12)
        finish(ax)
        ax.set_title(title)
        ax.set_ylabel(unit)
        ax.annotate(f'{v[2050]:,.3f}', (2050, v[2050]), xytext=(-5, 8), textcoords='offset points', ha='right')
        ax.set_xlabel('Year')
    panel_save(fig, output_dir, 'si_figure_s3_4', 'Current Policies — ES-only GDP losses',
               'Document Current Policies three-panel layout. Original timber cumulative ±5%; other ES unchanged.\n'
               'Cumulative loss sums annual baseline-minus-scenario levels over 2024–2050, undiscounted; positive means loss.', written)
    plt.close(fig)


def si_s3_5(figure_dir, output_dir, written):
    """compare_magpie.py plotting block, from its saved magpie_native_area_changes.csv (the NetCDF step is not rerun)."""
    import matplotlib.pyplot as plt
    s = {'net_zero': ('Net Zero', '#1c7d45'), 'below_2c': ('Below 2°C', '#2bbf6a'), 'low_demand': ('Low Demand', '#168f98'),
         'ndcs': ('NDCs', '#6c3484'), 'delayed_transition': ('Delayed Transition', '#a163ba'),
         'fragmented_world': ('Fragmented World', '#e85040'), 'current_policies': ('Current Policies', '#c0392b')}
    r = pd.read_csv(data(figure_dir, 'si_s3_5_magpie_native_area_changes.csv'))
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    fig, axs = plt.subplots(1, 3, figsize=(14, 5.8))
    fig.subplots_adjust(left=.075, right=.98, top=.8, bottom=.28, wspace=.28)
    for ax, k in zip(axs, ['Cropland', 'Pasture', 'Forest']):
        for key, (label, color) in s.items():
            z = r[(r.scenario == key) & (r.land_class == k)]
            ax.plot(z.year, z.change_since_2020_mha, color=color, lw=2, label=label)
        ax.set_title(k, loc='left')
        ax.axhline(0, color='#777', lw=.7)
        ax.grid(alpha=.15)
        ax.set_xticks([2020, 2030, 2040, 2050])
    axs[0].set_ylabel('Change since own 2020 map (million ha)')
    fig.suptitle('Native MAgPIE inputs: how different are the scenarios?', x=.075, ha='left', fontsize=17, y=.97)
    fig.text(.075, .88, 'Seven source scenarios · Before GTAP regional adjustment and SEALS allocation', fontsize=11)
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, ncol=4, loc='lower center', bbox_to_anchor=(.5, .08), frameon=False)
    fig.text(.075, .025, '0.5° fractional inputs, common finite support and project cell-area weights. Forest includes primary, secondary and forestry classes.', fontsize=9)
    plain_save(fig, output_dir, 'si_figure_s3_5', 170, written)
    plt.close(fig)


def si_s3_6(figure_dir, output_dir, written):
    """make_land_contrast_layout.py main(), drawn from the bundled display grid (derive_si_s3_6_display_grid.py).

    Panel B of the caption only: the manuscript image carries no panel A. The page geometry is that script's
    current one; the manuscript image came from an earlier, unsaved page geometry of the same script.
    """
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import ConnectionPatch, Patch, Rectangle
    colors = ['#ffffff', '#e8ebec', '#bb6b35', '#dcb635', '#83b75b', '#268879', '#bb78a0', '#b3a48b']
    labels = ['Urban', 'Cropland', 'Grassland', 'Forest', 'Other natural', 'Bare land and ice']
    panels = pd.read_csv(data(figure_dir, 'si_s3_6_display_panels.csv'))
    grids = np.load(data(figure_dir, 'si_s3_6_display_grid.npz'))

    def panel(ax, row):
        grid = grids[row.panel_key]
        if grid.shape != (row.display_rows, row.display_cols) or int((grid >= 2).sum()) != row.differing_display_cells:
            raise SystemExit('REFUSING: S.3.6 display grid %s does not match its panel record' % row.panel_name)
        ax.imshow(grid, extent=(row.west, row.east, row.south, row.north), origin='upper', cmap=ListedColormap(colors),
                  norm=BoundaryNorm(np.arange(-.5, 8), 8), interpolation='nearest')
        ax.set_aspect(1 / np.cos(np.deg2rad((row.south + row.north) / 2)))
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)

    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11})
    fig = plt.figure(figsize=(15, 10.8), facecolor='white')
    fig.text(.055, .969, 'Current Policies versus Net Zero', fontsize=21)
    fig.text(.055, .934, 'Land-cover differences in 2050 · climate-only land maps', fontsize=12, color='#505b61')
    overview = fig.add_axes([.05, .475, .90, .43])
    rows = list(panels.sort_values('panel_id').itertuples())
    panel(overview, rows[0])
    for index, row in enumerate(rows[1:], start=1):
        west, south, east, north = row.west, row.south, row.east, row.north
        overview.add_patch(Rectangle((west, south), east - west, north - south, fill=False, edgecolor='#45565d', linewidth=.8))
        overview.text(west, north + 2, str(index), fontsize=10, color='#24383f', bbox={'facecolor': 'white', 'edgecolor': 'none', 'pad': 1})
        left = .055 + (index - 1) * .313
        ax = fig.add_axes([left, .145, .285, .292])
        panel(ax, row)
        for source, destination in [((west, south), (0, 1)), ((east, south), (1, 1))]:
            fig.add_artist(ConnectionPatch(xyA=source, coordsA=overview.transData, xyB=destination, coordsB=ax.transAxes,
                                           color='#89969b', linewidth=.65, alpha=.75, clip_on=False, zorder=2))
        fig.text(left, .455, f'{index}  {row.panel_name}', fontsize=13, color='#24383f', zorder=3,
                 bbox={'facecolor': 'white', 'edgecolor': 'none', 'pad': 3})
    fig.text(.055, .106, 'Colours show the class under Current Policies where the two scenarios differ.', fontsize=11, color='#34464e')
    handles = [Patch(facecolor=colors[i + 2], label=label) for i, label in enumerate(labels)]
    handles.append(Patch(facecolor=colors[1], label='Same land-cover class'))
    fig.legend(handles=handles, loc='lower left', bbox_to_anchor=(.05, .052), ncol=7, frameon=False, fontsize=10,
               handlelength=1.25, columnspacing=1.4)
    fig.text(.055, .029, 'Insets maximize differing terrestrial area within each regional search box (12° × 11° windows). '
             'White: water or missing coverage.', fontsize=9, color='#667178')
    plain_save(fig, output_dir, 'si_figure_s3_6', 220, written)
    plt.close(fig)


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def build_s3_6_panel_a_tables(lcov_path, output_dir):
    """Build SI Figure S.3.6 Panel A tables from this project's own climate-only 2050 LCOV output.

    Retains the original figure4a() grouping (Cropland, Forestland, Pastureland+SavnGrasland) and explicit
    Other natural balancing residual -(Cropland + Forest + Grassland), while writing a companion direct
    native-class diagnostic CSV (including Urban and actual direct_sum_mha, without requiring native LCOV
    territory conservation). Refuses incomplete/duplicate/non-finite grids or missing bare just_cc scenarios.
    """
    if not os.path.isfile(lcov_path):
        raise SystemExit('REFUSING: missing LCOV_extended.csv for S.3.6 Panel A: %s' % lcov_path)
    df = pd.read_csv(lcov_path)
    keys = ['counterfactual', 'year', 'AEZS', 'LCOV', 'gtapv7_r50_label']
    missing_cols = [c for c in keys + ['Value'] if c not in df.columns]
    if missing_cols:
        raise SystemExit('REFUSING: LCOV file %s missing required column(s): %s' % (lcov_path, missing_cols))

    df = df[pd.to_numeric(df['year'], errors='coerce') == 2050].copy()
    if df.empty:
        raise SystemExit('REFUSING: LCOV file %s has no year 2050 rows' % lcov_path)

    required_counterfactuals = [S3_6_BASELINE] + list(ORDINARY)
    present = set(df['counterfactual'].dropna().astype(str))
    missing_scens = [s for s in required_counterfactuals if s not in present]
    if missing_scens:
        raise SystemExit(
            'REFUSING: LCOV 2050 missing required climate-only (just_cc) counterfactual(s): %s' % missing_scens
        )
    sub = df[df['counterfactual'].isin(required_counterfactuals)].copy()
    if sub[keys + ['Value']].isna().any().any():
        raise SystemExit('REFUSING: LCOV 2050 contains missing values in required scenarios')
    if not np.isfinite(pd.to_numeric(sub['Value'], errors='coerce')).all():
        raise SystemExit('REFUSING: LCOV 2050 contains non-finite values in required scenarios')
    sub['Value'] = sub['Value'].astype(float)
    if sub.duplicated(subset=keys).any():
        raise SystemExit('REFUSING: LCOV 2050 contains duplicate (counterfactual, year, AEZS, LCOV, region) cells')

    regions = sorted(sub['gtapv7_r50_label'].unique())
    if len(regions) != S3_6_EXPECTED_REGIONS:
        raise SystemExit('REFUSING: LCOV 2050 has %d regions, expected %d' % (len(regions), S3_6_EXPECTED_REGIONS))
    observed_lcov = tuple(sorted(sub['LCOV'].unique()))
    if observed_lcov != S3_6_EXPECTED_LCOV:
        raise SystemExit('REFUSING: LCOV 2050 classes %s != expected %s' % (observed_lcov, S3_6_EXPECTED_LCOV))

    expected_idx = pd.MultiIndex.from_product([S3_6_EXPECTED_AEZS, S3_6_EXPECTED_LCOV, regions])
    for name in required_counterfactuals:
        rows = sub[sub['counterfactual'] == name]
        actual_idx = pd.MultiIndex.from_frame(rows[['AEZS', 'LCOV', 'gtapv7_r50_label']])
        if len(actual_idx) != len(expected_idx) or len(expected_idx.difference(actual_idx)):
            raise SystemExit(
                'REFUSING: incomplete LCOV 2050 grid for %s (%d cells, expected %d)'
                % (name, len(actual_idx), len(expected_idx))
            )

    totals = sub.groupby(['counterfactual', 'LCOV'])['Value'].sum().unstack()
    baseline = totals.loc[S3_6_BASELINE]
    direct = pd.DataFrame({
        scen: {grp: float((totals.loc[scen, list(cols)] - baseline[list(cols)]).sum() / 1000.0)
               for grp, cols in S3_6_CLASSES.items()}
        for scen in ORDINARY
    }).T
    direct.index.name = 'scenario'
    direct['direct_sum_mha'] = direct[list(S3_6_CLASSES)].sum(axis=1)

    residual = direct[['Cropland', 'Forest', 'Grassland']].copy()
    residual['Other natural'] = -residual[['Cropland', 'Forest', 'Grassland']].sum(axis=1)
    max_residual_sum = float(residual.sum(axis=1).abs().max())
    if max_residual_sum > 1e-12:
        raise SystemExit('REFUSING: S.3.6 Panel A residual table failed zero-sum check: %.3e' % max_residual_sum)

    os.makedirs(output_dir, exist_ok=True)
    panel_a_path = os.path.join(output_dir, 'si_s3_6_panel_a_land_change_mha.csv')
    diag_path = os.path.join(output_dir, 'si_s3_6_panel_a_direct_diagnostic.csv')
    residual.to_csv(panel_a_path, index_label='scenario')
    direct.to_csv(diag_path, index_label='scenario')
    return {
        'source': {'path': os.path.abspath(lcov_path), 'sha256': _sha256_file(lcov_path)},
        'outputs': {
            'si_s3_6_panel_a_land_change_mha.csv': {'path': panel_a_path, 'sha256': _sha256_file(panel_a_path)},
            'si_s3_6_panel_a_direct_diagnostic.csv': {'path': diag_path, 'sha256': _sha256_file(diag_path)},
        },
        'max_residual_zero_sum_abs_mha': max_residual_sum,
    }


def verify_s3_6_data_dir(s3_6_dir):
    """Verify a prepared paper_s3_6_data directory for target='retained_stress_clean_arm'.

    Returns (verified_outputs_dict, manifest_sha256, manifest_dict).
    """
    d = os.path.abspath(str(s3_6_dir))
    if not os.path.isdir(d):
        raise FileNotFoundError('S.3.6 data directory does not exist: %s' % d)
    mpath = os.path.join(d, S3_6_MANIFEST_NAME)
    if not os.path.isfile(mpath):
        raise FileNotFoundError('Missing %s in %s' % (S3_6_MANIFEST_NAME, d))
    try:
        manifest = json.loads(open(mpath, encoding='utf-8').read())
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError('Unreadable %s: %s' % (mpath, exc)) from exc
    if manifest.get('target') != 'retained_stress_clean_arm':
        raise ValueError("S.3.6 manifest target is %r, expected 'retained_stress_clean_arm'" % (manifest.get('target'),))
    if manifest.get('pass') != 'just_cc' or manifest.get('year') != 2050:
        raise ValueError('S.3.6 manifest must record pass=just_cc and year=2050, got pass=%r year=%r'
                         % (manifest.get('pass'), manifest.get('year')))
    outputs = manifest.get('outputs') or {}
    verified = {}
    for fname in S3_6_COMPUTED_FILES:
        rec = outputs.get(fname)
        exp_sha = rec.get('sha256') if isinstance(rec, dict) else rec
        if not exp_sha:
            raise ValueError('S.3.6 manifest missing sha256 for %s' % fname)
        fpath = os.path.join(d, fname)
        if not os.path.isfile(fpath):
            raise FileNotFoundError('Missing S.3.6 data file: %s' % fpath)
        obs_sha = _sha256_file(fpath)
        if obs_sha != exp_sha:
            raise ValueError('S.3.6 file %s sha256 %s != manifest %s' % (fname, obs_sha, exp_sha))
        verified[fname] = obs_sha
    return verified, _sha256_file(mpath), manifest


def _s3_6_preparation_identity():
    """SHA-256 identity of the S.3.6 data-preparation code so code changes invalidate stale reuse."""
    root = os.path.dirname(os.path.abspath(__file__))
    return {
        'ngfs_pnas_si_figures.py': _sha256_file(os.path.join(root, 'ngfs_pnas_si_figures.py')),
        'paper_figures/derive_si_s3_6_display_grid.py': _sha256_file(
            os.path.join(root, 'paper_figures', 'derive_si_s3_6_display_grid.py')
        ),
    }


def prepare_s3_6_data(lcov_path, cp_map_path, nz_map_path, output_dir):
    """Prepare machine-readable Panel A tables and Panel B display grid from this project's own outputs."""
    from paper_figures import derive_si_s3_6_display_grid as s36_grid

    prep_id = _s3_6_preparation_identity()
    sources_now = {
        'lcov_extended_csv': {'path': os.path.abspath(lcov_path), 'sha256': _sha256_file(lcov_path)},
        'current_policies_2050_map': {'path': os.path.abspath(cp_map_path), 'sha256': _sha256_file(cp_map_path)},
        'net_zero_2050_map': {'path': os.path.abspath(nz_map_path), 'sha256': _sha256_file(nz_map_path)},
    }
    mpath = os.path.join(output_dir, S3_6_MANIFEST_NAME)
    if os.path.isfile(mpath):
        try:
            _, _, existing = verify_s3_6_data_dir(output_dir)
            old_srcs = existing.get('sources') or {}
            if (
                existing.get('preparation_identity') == prep_id
                and all((old_srcs.get(k) or {}).get('sha256') == v['sha256'] for k, v in sources_now.items())
            ):
                return existing
        except (FileNotFoundError, ValueError):
            pass

    panel_a = build_s3_6_panel_a_tables(lcov_path, output_dir)
    panel_b = s36_grid.derive_display_grid(cp_map_path, nz_map_path, output_dir=output_dir, expected_sha256=None)
    outputs = {}
    for fname, rec in {**panel_a['outputs'], **panel_b['outputs']}.items():
        outputs[fname] = {'sha256': rec['sha256']}
    manifest = {
        'target': 'retained_stress_clean_arm',
        'pass': 'just_cc',
        'year': 2050,
        'preparation_identity': prep_id,
        'panel_a_units': 'Mha (native GTAP-AEZ LCOV thousand ha divided by 1000)',
        'panel_a_baseline': S3_6_BASELINE,
        'panel_a_scenarios': list(ORDINARY),
        'panel_a_other_natural_definition': 'balancing_residual_minus_crop_forest_grass',
        'panel_a_max_residual_zero_sum_abs_mha': panel_a['max_residual_zero_sum_abs_mha'],
        'sources': sources_now,
        'outputs': outputs,
    }
    with open(mpath, 'w', encoding='utf-8') as handle:
        json.dump(manifest, handle, indent=2)
        handle.write('\n')
    return manifest


def si_s3_6_computed(s3_6_dir, output_dir, written):
    """Draw the computed two-panel SI Figure S.3.6 (Panel A GTAP-AEZ bars + Panel B SEALS contrast map)."""
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import ConnectionPatch, Patch, Rectangle

    panel_a_df = pd.read_csv(os.path.join(s3_6_dir, 'si_s3_6_panel_a_land_change_mha.csv')).set_index('scenario')
    if list(panel_a_df.index) != list(ORDINARY):
        raise SystemExit('REFUSING: S.3.6 Panel A scenarios %s != %s' % (list(panel_a_df.index), ORDINARY))
    max_sum = float(panel_a_df[['Cropland', 'Forest', 'Grassland', 'Other natural']].sum(axis=1).abs().max())
    if max_sum > 1e-9:
        raise SystemExit('REFUSING: S.3.6 Panel A residual table does not sum to zero: %.3e' % max_sum)

    panels = pd.read_csv(os.path.join(s3_6_dir, 'si_s3_6_display_panels.csv'))
    grids = np.load(os.path.join(s3_6_dir, 'si_s3_6_display_grid.npz'))

    colors = ['#ffffff', '#e8ebec', '#bb6b35', '#dcb635', '#83b75b', '#268879', '#bb78a0', '#b3a48b']
    labels = ['Urban', 'Cropland', 'Grassland', 'Forest', 'Other natural', 'Bare land and ice']
    bar_cols = ['Cropland', 'Forest', 'Grassland', 'Other natural']
    bar_colors = ['#c9a52f', '#338855', '#92b567', '#b7957a']
    scen_labels = dict(zip(ORDINARY, PANEL_NAMES[:-1]))

    def draw_map_panel(ax, row):
        grid = grids[row.panel_key]
        if grid.shape != (row.display_rows, row.display_cols) or int((grid >= 2).sum()) != row.differing_display_cells:
            raise SystemExit('REFUSING: S.3.6 display grid %s does not match its panel record' % row.panel_name)
        ax.imshow(grid, extent=(row.west, row.east, row.south, row.north), origin='upper', cmap=ListedColormap(colors),
                  norm=BoundaryNorm(np.arange(-.5, 8), 8), interpolation='nearest')
        ax.set_aspect(1 / np.cos(np.deg2rad((row.south + row.north) / 2)))
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)

    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10.5, 'pdf.fonttype': 42})
    fig = plt.figure(figsize=(15, 14.5), facecolor='white')

    # Panel A: top grouped bar chart (preserved figure4a convention, climate-only just_cc 2050 vs 2050 baseline)
    ax_a = fig.add_axes([.07, .695, .88, .225])
    pos = np.arange(len(ORDINARY))
    width = 0.18
    for i, (col, col_hex) in enumerate(zip(bar_cols, bar_colors)):
        ax_a.bar(pos + (i - 1.5) * width, panel_a_df[col].values, width, label=col, color=col_hex)
    ax_a.axhline(0, color='#666666', lw=.7)
    ax_a.grid(axis='y', alpha=.18)
    ax_a.spines[['top', 'right']].set_visible(False)
    ax_a.set_xticks(pos, [scen_labels[s] for s in ORDINARY], rotation=18, ha='right')
    ax_a.set_ylabel('Difference from 2050 baseline (Mha)')
    ax_a.set_title('A. Net land-class change in 2050 (climate-only GTAP-AEZ solution)', loc='left', fontsize=13, pad=8)
    ax_a.legend(ncol=4, loc='upper right', frameon=False, fontsize=9.5)
    fig.text(.07, .622,
             'Panel A: Cropland, Forest, and Grassland (Pastureland + SavnGrasland) from climate-only (just_cc) 2050 GTAP-AEZ LCOV '
             '(1000 ha / 1000). Other natural is the balancing residual -(Cropland + Forest + Grassland), not native measured LCOV.',
             fontsize=8.5, color='#505b61')

    # Panel B: bottom global overview + 3 regional insets
    fig.text(.055, .588, 'B. Current Policies versus Net Zero (2050 climate-only SEALS maps)', fontsize=13, color='#1f2d33')
    overview = fig.add_axes([.05, .325, .90, .255])
    rows = list(panels.sort_values('panel_id').itertuples())
    draw_map_panel(overview, rows[0])
    for index, row in enumerate(rows[1:], start=1):
        west, south, east, north = row.west, row.south, row.east, row.north
        overview.add_patch(Rectangle((west, south), east - west, north - south, fill=False, edgecolor='#45565d', linewidth=.8))
        overview.text(west, north + 2, str(index), fontsize=9.5, color='#24383f', bbox={'facecolor': 'white', 'edgecolor': 'none', 'pad': 1})
        left = .055 + (index - 1) * .313
        ax_in = fig.add_axes([left, .105, .285, .185])
        draw_map_panel(ax_in, row)
        for source, destination in [((west, south), (0, 1)), ((east, south), (1, 1))]:
            fig.add_artist(ConnectionPatch(xyA=source, coordsA=overview.transData, xyB=destination, coordsB=ax_in.transAxes,
                                           color='#89969b', linewidth=.65, alpha=.75, clip_on=False, zorder=2))
        fig.text(left, .300, f'{index}  {row.panel_name}', fontsize=11.5, color='#24383f', zorder=3,
                 bbox={'facecolor': 'white', 'edgecolor': 'none', 'pad': 2})

    fig.text(.055, .072, 'Panel B colours show the class under Current Policies where the two 2050 climate-only maps differ.',
             fontsize=10, color='#34464e')
    handles = [Patch(facecolor=colors[i + 2], label=label) for i, label in enumerate(labels)]
    handles.append(Patch(facecolor=colors[1], label='Same land-cover class'))
    fig.legend(handles=handles, loc='lower left', bbox_to_anchor=(.05, .035), ncol=7, frameon=False, fontsize=9.5,
               handlelength=1.25, columnspacing=1.3)
    fig.text(.055, .016, 'Nearest-neighbour display sample (not an area estimator). Insets show 12° × 11° regional windows. White: water or missing coverage.',
             fontsize=8.5, color='#667178')
    plain_save(fig, output_dir, 'si_figure_s3_6', 220, written)
    plt.close(fig)


def _si_data_preparation_identity():
    """SHA-256 identity of the SI data-preparation code so code changes invalidate stale reuse."""
    root = os.path.dirname(os.path.abspath(__file__))
    return {'ngfs_pnas_si_figures.py': _sha256_file(os.path.join(root, 'ngfs_pnas_si_figures.py'))}


def _factor_weights_from_sum_har(sum_y2023_har_path):
    """Read 2023 primary-factor payment weights (header COST excluding IntDom, IntImp, PTAX) from own-run SUM_Y2023.har."""
    if not os.path.isfile(sum_y2023_har_path):
        raise SystemExit('REFUSING: missing own-run base-year SUM_Y2023.har for S.3.1 weights: %s' % sum_y2023_har_path)
    from gtappy.harpy.har_file import HarFileObj
    har = HarFileObj(sum_y2023_har_path)
    if 'COST' not in har.getHeaderArrayNames():
        raise SystemExit('REFUSING: %s has no COST header for S.3.1 factor weights' % sum_y2023_har_path)
    head = har['COST']
    arr = np.asarray(head.array, dtype=float)
    if arr.ndim != 3 or len(head.setElements) != 3:
        raise SystemExit('REFUSING: COST header in %s must be 3D (ACTS, REG, COST), got shape %s' % (sum_y2023_har_path, arr.shape))
    if not np.isfinite(arr).all():
        raise SystemExit('REFUSING: COST header in %s contains non-finite weights' % sum_y2023_har_path)
    acts = [str(v).strip().upper() for v in head.setElements[0]]
    regs = [str(v).strip().upper() for v in head.setElements[1]]
    costs = [str(v).strip().upper() for v in head.setElements[2]]
    idx = pd.MultiIndex.from_product([acts, regs, costs], names=['ACTS', 'REG', 'ENDW'])
    w = pd.DataFrame({'weight': arr.ravel()}, index=idx).reset_index()
    w = w[~w['ENDW'].isin(['INTDOM', 'INTIMP', 'PTAX'])].copy()
    if (w['weight'] < 0).any():
        raise SystemExit('REFUSING: negative factor payment weights in %s' % sum_y2023_har_path)
    return w


def build_s3_1_climate_tables(just_cc_levels_dir, sum_y2023_har_path, output_dir):
    """Build S.3.1 Panel A (scaled crop yield) and Panel B (unscaled labour) tables from own-run just_cc levels + 2023 COST weights."""
    weights = _factor_weights_from_sum_har(sum_y2023_har_path)
    land_w = weights[weights['ENDW'].str.startswith('AEZ')].copy()
    lab_w = weights[weights['ENDW'].str.endswith('LAB')].copy()
    if land_w.empty or lab_w.empty:
        raise SystemExit('REFUSING: COST weights in %s lack AEZ or *LAB endowments' % sum_y2023_har_path)
    if float(land_w['weight'].sum()) <= 0 or float(lab_w['weight'].sum()) <= 0:
        raise SystemExit('REFUSING: non-positive total AEZ or *LAB weights in %s' % sum_y2023_har_path)

    crop_rows, lab_rows, source_hashes = [], [], {}
    for scen in ORDINARY:
        for yr in SI_YEARS:
            fpath = os.path.join(just_cc_levels_dir, f'combined_afeall_{scen}_{yr}.csv')
            if not os.path.isfile(fpath):
                raise SystemExit('REFUSING: missing own-run just_cc level CSV for S.3.1: %s' % fpath)
            source_hashes[os.path.relpath(fpath, just_cc_levels_dir)] = _sha256_file(fpath)
            d = pd.read_csv(fpath, encoding='utf-8-sig')
            for col in ('ENDW', 'ACTS', 'REG', 'value'):
                if col not in d.columns:
                    raise SystemExit('REFUSING: %s missing column %s' % (fpath, col))
            for col in ('ENDW', 'ACTS', 'REG'):
                d[col] = d[col].astype(str).str.strip().str.upper()
            if d.duplicated(subset=['ENDW', 'ACTS', 'REG']).any():
                raise SystemExit('REFUSING: duplicate (ENDW, ACTS, REG) rows in %s' % fpath)
            if not np.isfinite(pd.to_numeric(d['value'], errors='coerce')).all():
                raise SystemExit('REFUSING: non-finite values in %s' % fpath)
            d['value'] = d['value'].astype(float)

            # Panel A: scaled crop land-productivity input (AEZ* endowments, zero-filled on 2023 factor support)
            land = d[d['ENDW'].str.startswith('AEZ')]
            j_land = land_w.merge(land[['ENDW', 'ACTS', 'REG', 'value']], on=['ENDW', 'ACTS', 'REG'], how='left')
            j_land['value'] = j_land['value'].fillna(0.0)
            crop_mean = float(np.average(j_land['value'], weights=j_land['weight']))
            crop_rows.append({'scenario': scen, 'year': yr, 'weighted_mean': crop_mean})

            # Panel B: labour productivity input (*LAB endowments, weighted by 2023 factor payments)
            lab = d[d['ENDW'].str.endswith('LAB')]
            j_lab = lab_w.merge(lab[['ENDW', 'ACTS', 'REG', 'value']], on=['ENDW', 'ACTS', 'REG'], how='left')
            j_lab['value'] = j_lab['value'].fillna(0.0)
            lab_mean = float(np.average(j_lab['value'], weights=j_lab['weight']))
            lab_rows.append({
                'service': 'Labour', 'scenario': scen, 'year': yr,
                'weighted_mean': lab_mean, 'weight_sum': float(j_lab['weight'].sum()), 'cells': int(len(j_lab)),
            })

    crop_df = pd.DataFrame(crop_rows)
    lab_df = pd.DataFrame(lab_rows)
    # Verify RCP grouping identity on crop yield (same check si_s3_1 enforces)
    rcp_groups = {'net_zero': ('below_2c', 'low_demand'), 'ndcs': ('delayed_transition',), 'current_policies': ('fragmented_world',)}
    for rep, members in rcp_groups.items():
        ref_vals = crop_df[crop_df['scenario'] == rep].sort_values('year')['weighted_mean'].to_numpy()
        for mem in members:
            mem_vals = crop_df[crop_df['scenario'] == mem].sort_values('year')['weighted_mean'].to_numpy()
            if not np.allclose(ref_vals, mem_vals, atol=1e-9, rtol=0):
                raise SystemExit('REFUSING: S.3.1 crop curve for %s disagrees with RCP peer %s' % (mem, rep))

    os.makedirs(output_dir, exist_ok=True)
    crop_path = os.path.join(output_dir, 'si_s3_1_weighted_scaled_crop_land_input.csv')
    lab_path = os.path.join(output_dir, 'si_s3_1_weighted_input_summary_values.csv')
    crop_df.to_csv(crop_path, index=False)
    lab_df.to_csv(lab_path, index=False)
    return {
        'sources': {
            'sum_y2023_har': {'path': os.path.abspath(sum_y2023_har_path), 'sha256': _sha256_file(sum_y2023_har_path)},
            'just_cc_levels_dir': os.path.abspath(just_cc_levels_dir),
            'just_cc_csv_count': len(source_hashes),
            'just_cc_csv_sha256': source_hashes,
        },
        'outputs': {
            'si_s3_1_weighted_scaled_crop_land_input.csv': {'path': crop_path, 'sha256': _sha256_file(crop_path)},
            'si_s3_1_weighted_input_summary_values.csv': {'path': lab_path, 'sha256': _sha256_file(lab_path)},
        },
    }


def build_s3_2_s3_3_shock_tables(annual_just_es_dir, output_dir):
    """Compound actual annual HAR inputs (just_es, 2024-2050) into S.3.2 trajectories and S.3.3 2050 observations."""
    from gtappy.harpy.har_file import HarFileObj
    if not os.path.isdir(annual_just_es_dir):
        raise SystemExit('REFUSING: missing own-run annual_afeall_inputs_just_es directory: %s' % annual_just_es_dir)

    traj_rows, obs_rows, source_hashes = [], [], {}
    for scen in PANEL_SCENARIOS:
        for service, prefix, subdir, headers in HAR_SHOCK_FAMILIES:
            factors = {h: None for h in headers}
            shapes = {h: None for h in headers}
            set_names_ref = {h: None for h in headers}
            set_elems_ref = {h: None for h in headers}
            for yr in SI_YEARS:
                fname = f'{prefix}_{scen}_just_es_{yr}.har'
                fpath = os.path.join(annual_just_es_dir, subdir, fname) if subdir else os.path.join(annual_just_es_dir, fname)
                if not os.path.isfile(fpath):
                    raise SystemExit('REFUSING: missing own-run annual HAR for S.3.2/S.3.3: %s' % fpath)
                rel = os.path.relpath(fpath, annual_just_es_dir)
                source_hashes[rel] = _sha256_file(fpath)
                har = HarFileObj(fpath)
                carried = set(har.getHeaderArrayNames())
                for h in headers:
                    if h not in carried:
                        raise SystemExit('REFUSING: %s missing expected header %s' % (fpath, h))
                    head = har[h]
                    arr = np.asarray(head.array, dtype=np.float64)
                    if not np.isfinite(arr).all():
                        raise SystemExit('REFUSING: non-finite annual shock in %s header %s' % (fpath, h))
                    set_names = tuple(str(x).strip().upper() for x in (head.setNames or ()))
                    set_elems = tuple(tuple(str(v).strip().lower() for v in (e or ())) for e in (head.setElements or ()))
                    if len(set_names) != arr.ndim or len(set_elems) != arr.ndim:
                        raise SystemExit('REFUSING: %s header %s set metadata does not match ndim=%d' % (fpath, h, arr.ndim))
                    for ax_i, elems in enumerate(set_elems):
                        if len(elems) != arr.shape[ax_i]:
                            raise SystemExit('REFUSING: %s header %s axis %d set length %d != shape %d'
                                             % (fpath, h, ax_i, len(elems), arr.shape[ax_i]))
                        if len(elems) != len(set(elems)):
                            raise SystemExit('REFUSING: duplicate set element in %s header %s axis %d' % (fpath, h, ax_i))
                    step = 1.0 + arr / 100.0
                    if (step <= 0.0).any():
                        raise SystemExit('REFUSING: non-positive annual growth factor in %s header %s' % (fpath, h))
                    if shapes[h] is None:
                        shapes[h] = arr.shape
                        set_names_ref[h] = set_names
                        set_elems_ref[h] = set_elems
                        factors[h] = step
                    else:
                        if arr.shape != shapes[h]:
                            raise SystemExit('REFUSING: shape changed for %s %s year %d: %s != %s' % (scen, h, yr, arr.shape, shapes[h]))
                        if set_names != set_names_ref[h]:
                            raise SystemExit('REFUSING: set names changed for %s %s year %d: %s != %s'
                                             % (scen, h, yr, set_names, set_names_ref[h]))
                        if set_elems != set_elems_ref[h]:
                            raise SystemExit('REFUSING: set elements changed for %s %s year %d' % (scen, h, yr))
                        factors[h] = factors[h] * step
                    cum = 100.0 * (factors[h] - 1.0)
                    traj_rows.append({
                        'scenario': scen, 'year': yr, 'header': h,
                        'mean': float(np.mean(cum)), 'minimum': float(np.min(cum)), 'maximum': float(np.max(cum)),
                    })
                    if yr == SI_YEARS[-1] and scen in ORDINARY:
                        flat = cum.ravel()
                        for cid, val in enumerate(flat):
                            obs_rows.append({
                                'service': service, 'scenario': scen, 'header': h,
                                'cell_id': cid, 'cumulative_shock_2050_pct': float(val),
                            })

    os.makedirs(output_dir, exist_ok=True)
    traj_path = os.path.join(output_dir, 'si_s3_2_shock_trajectories.csv')
    obs_path = os.path.join(output_dir, 'si_s3_3_shock_observations_2050.csv.gz')
    pd.DataFrame(traj_rows).to_csv(traj_path, index=False)
    pd.DataFrame(obs_rows).to_csv(obs_path, index=False, compression='gzip')
    return {
        'sources': {
            'annual_just_es_dir': os.path.abspath(annual_just_es_dir),
            'annual_har_count': len(source_hashes),
            'annual_har_sha256': source_hashes,
        },
        'outputs': {
            'si_s3_2_shock_trajectories.csv': {'path': traj_path, 'sha256': _sha256_file(traj_path)},
            'si_s3_3_shock_observations_2050.csv.gz': {'path': obs_path, 'sha256': _sha256_file(obs_path)},
        },
    }


def _resolve_s3_5_sources(scenarios_csv_path, base_data_dir):
    """Resolve and hash all required S.3.5 sources strictly inside base_data_dir (shared by build and reuse check)."""
    if not os.path.isfile(scenarios_csv_path):
        raise SystemExit('REFUSING: missing staged scenarios CSV for S.3.5: %s' % scenarios_csv_path)
    base_real = os.path.realpath(base_data_dir)
    area_path = os.path.realpath(os.path.join(base_real, 'pyramids', 'ha_per_cell_1800sec.tif'))
    if os.path.commonpath([area_path, base_real]) != base_real or not os.path.isfile(area_path):
        raise SystemExit('REFUSING: missing cell-area raster under base_data_dir: %s' % area_path)

    cfg = pd.read_csv(scenarios_csv_path).set_index('scenario_label')
    if 'coarse_projections_input_path' not in cfg.columns:
        raise SystemExit('REFUSING: %s missing coarse_projections_input_path column' % scenarios_csv_path)

    magpie_netcdfs = {}
    for scen in ORDINARY:
        if scen not in cfg.index:
            raise SystemExit('REFUSING: scenarios CSV missing required scenario %s for S.3.5' % scen)
        rel_nc = str(cfg.loc[scen, 'coarse_projections_input_path']).strip()
        nc_path = os.path.realpath(os.path.join(base_real, rel_nc))
        if os.path.commonpath([nc_path, base_real]) != base_real:
            raise SystemExit('REFUSING: MAgPIE path %s escapes base_data_dir %s' % (rel_nc, base_real))
        if not os.path.isfile(nc_path):
            raise SystemExit('REFUSING: missing MAgPIE NetCDF for %s: %s' % (scen, nc_path))
        magpie_netcdfs[scen] = {'path': nc_path, 'relative_path': rel_nc, 'sha256': _sha256_file(nc_path)}

    return {
        'scenarios_csv': {'path': os.path.realpath(scenarios_csv_path), 'sha256': _sha256_file(scenarios_csv_path)},
        'area_weights_tif': {'path': area_path, 'sha256': _sha256_file(area_path)},
        'magpie_netcdfs': magpie_netcdfs,
    }


def build_s3_5_magpie_table(scenarios_csv_path, base_data_dir, output_dir):
    """Build S.3.5 native REMIND-MAgPIE 0.5-degree area-change table from staged scenarios CSV + base_data_dir."""
    import rasterio
    from rasterio.crs import CRS
    import xarray as xr

    resolved = _resolve_s3_5_sources(scenarios_csv_path, base_data_dir)
    area_path = resolved['area_weights_tif']['path']
    prov_inputs = resolved['magpie_netcdfs']

    wgs84 = CRS.from_epsg(4326)
    with rasterio.open(area_path) as f:
        area = f.read(1).astype(float)
        tr = f.transform
        area_crs = f.crs
        area_nodata = f.nodata
    if area_crs is None or not area_crs.is_geographic or area_crs != wgs84:
        raise SystemExit('REFUSING: cell-area raster must use geographic WGS84 (EPSG:4326), got %r' % (area_crs,))
    affine_ok = (
        area.shape == (360, 720)
        and np.isclose(tr.a, 0.5) and np.isclose(tr.b, 0.0) and np.isclose(tr.c, -180.0)
        and np.isclose(tr.d, 0.0) and np.isclose(tr.e, -0.5) and np.isclose(tr.f, 90.0)
    )
    if not affine_ok:
        raise SystemExit('REFUSING: unexpected cell-area raster grid %s / north-up affine %s' % (area.shape, tr))

    data_by_scen = {}
    mask = np.isfinite(area) & (area >= 0)
    if area_nodata is not None and np.isfinite(area_nodata):
        mask &= (area != float(area_nodata))
    expected_lat = 89.75 - np.arange(360) * 0.5
    expected_lon = -179.75 + np.arange(720) * 0.5

    for scen in ORDINARY:
        nc_path = prov_inputs[scen]['path']
        with xr.open_dataset(nc_path, decode_times=False) as ds:
            if not (np.allclose(ds['lat'].values, expected_lat) and np.allclose(ds['lon'].values, expected_lon)):
                raise SystemExit('REFUSING: MAgPIE grid coordinates differ from 0.5-deg WGS84 in %s' % nc_path)
            data_by_scen[scen] = {}
            for yr in MAGPIE_YEARS:
                if yr not in set(ds['time'].values):
                    raise SystemExit('REFUSING: MAgPIE file %s missing year %d' % (nc_path, yr))
                data_by_scen[scen][yr] = {}
                for cls_name, var_names in MAGPIE_CLASSES.items():
                    parts = []
                    for vn in var_names:
                        if vn not in ds:
                            raise SystemExit('REFUSING: MAgPIE file %s missing variable %s' % (nc_path, vn))
                        da = ds[vn].sel(time=yr)
                        if tuple(da.dims) != ('lat', 'lon'):
                            raise SystemExit('REFUSING: MAgPIE variable %s has dimension order %s != (lat, lon) in %s'
                                             % (vn, da.dims, nc_path))
                        v_arr = da.values.astype(float)
                        if v_arr.shape != (360, 720):
                            raise SystemExit('REFUSING: MAgPIE array shape %s != (360, 720) in %s' % (v_arr.shape, nc_path))
                        fin = v_arr[np.isfinite(v_arr)]
                        if fin.size and (float(fin.min()) < -1e-6 or float(fin.max()) > 1.0 + 1e-6):
                            raise SystemExit('REFUSING: MAgPIE variable %s outside fractional [0, 1] range ([%.4g, %.4g]) in %s'
                                             % (vn, float(fin.min()), float(fin.max()), nc_path))
                        parts.append(v_arr)
                    arr = sum(parts)
                    mask &= np.isfinite(arr)
                    data_by_scen[scen][yr][cls_name] = arr

    if int(mask.sum()) == 0:
        raise SystemExit('REFUSING: empty common finite support across MAgPIE inputs')
    w = area[mask]
    rows = []
    for scen in ORDINARY:
        for yr in MAGPIE_YEARS:
            for cls_name in MAGPIE_CLASSES:
                a = data_by_scen[scen][yr][cls_name][mask]
                b = data_by_scen[scen][2020][cls_name][mask]
                rows.append({
                    'scenario': scen, 'year': yr, 'land_class': cls_name,
                    'area_mha': float(np.sum(a * w) / 1e6),
                    'change_since_2020_mha': float(np.sum((a - b) * w) / 1e6),
                })

    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, 'si_s3_5_magpie_native_area_changes.csv')
    pd.DataFrame(rows).to_csv(out_path, index=False)
    return {
        'sources': {
            **resolved,
            'common_finite_cells': int(mask.sum()),
        },
        'outputs': {
            'si_s3_5_magpie_native_area_changes.csv': {'path': out_path, 'sha256': _sha256_file(out_path)},
        },
    }


def verify_si_data_dir(si_data_dir):
    """Verify a prepared paper_si_data directory for target='retained_stress_clean_arm'."""
    d = os.path.abspath(str(si_data_dir))
    if not os.path.isdir(d):
        raise FileNotFoundError('SI data directory does not exist: %s' % d)
    mpath = os.path.join(d, SI_DATA_MANIFEST_NAME)
    if not os.path.isfile(mpath):
        raise FileNotFoundError('Missing %s in %s' % (SI_DATA_MANIFEST_NAME, d))
    try:
        manifest = json.loads(open(mpath, encoding='utf-8').read())
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError('Unreadable %s: %s' % (mpath, exc)) from exc
    if manifest.get('target') != 'retained_stress_clean_arm':
        raise ValueError("SI data manifest target is %r, expected 'retained_stress_clean_arm'" % (manifest.get('target'),))
    outputs = manifest.get('outputs') or {}
    verified = {}
    for fname in SI_DATA_FILES:
        rec = outputs.get(fname)
        exp_sha = rec.get('sha256') if isinstance(rec, dict) else rec
        if not exp_sha:
            raise ValueError('SI data manifest missing sha256 for %s' % fname)
        fpath = os.path.join(d, fname)
        if not os.path.isfile(fpath):
            raise FileNotFoundError('Missing SI data file: %s' % fpath)
        obs_sha = _sha256_file(fpath)
        if obs_sha != exp_sha:
            raise ValueError('SI data file %s sha256 %s != manifest %s' % (fname, obs_sha, exp_sha))
        verified[fname] = obs_sha
    return verified, _sha256_file(mpath), manifest


def prepare_si_data(just_cc_levels_dir, sum_y2023_har_path, annual_just_es_dir,
                            scenarios_csv_path, base_data_dir, output_dir):
    """Prepare S.3.1, S.3.2, S.3.3, and S.3.5 tables from this project's own outputs + base_data."""
    prep_id = _si_data_preparation_identity()
    mpath = os.path.join(output_dir, SI_DATA_MANIFEST_NAME)
    if os.path.isfile(mpath):
        try:
            _, _, existing = verify_si_data_dir(output_dir)
            if existing.get('preparation_identity') == prep_id:
                s1_old = (existing.get('sources') or {}).get('s3_1') or {}
                s23_old = (existing.get('sources') or {}).get('s3_2_s3_3') or {}
                s5_old = (existing.get('sources') or {}).get('s3_5') or {}

                # Resolve complete current expected source inventory (using shared _resolve_s3_5_sources helper)
                s5_now = _resolve_s3_5_sources(scenarios_csv_path, base_data_dir)
                expected_cc = {f'combined_afeall_{scen}_{yr}.csv' for scen in ORDINARY for yr in SI_YEARS}
                expected_har = {
                    (os.path.join(subdir, f'{prefix}_{scen}_just_es_{yr}.har') if subdir else f'{prefix}_{scen}_just_es_{yr}.har')
                    for scen in PANEL_SCENARIOS for _, prefix, subdir, _ in HAR_SHOCK_FAMILIES for yr in SI_YEARS
                }
                old_cc = s1_old.get('just_cc_csv_sha256') or {}
                old_har = s23_old.get('annual_har_sha256') or {}
                same_s1 = (
                    (s1_old.get('sum_y2023_har') or {}).get('sha256') == _sha256_file(sum_y2023_har_path)
                    and set(old_cc) == expected_cc
                    and all(
                        os.path.isfile(os.path.join(just_cc_levels_dir, r))
                        and _sha256_file(os.path.join(just_cc_levels_dir, r)) == h
                        for r, h in old_cc.items()
                    )
                )
                same_s23 = (
                    set(old_har) == expected_har
                    and all(
                        os.path.isfile(os.path.join(annual_just_es_dir, r))
                        and _sha256_file(os.path.join(annual_just_es_dir, r)) == h
                        for r, h in old_har.items()
                    )
                )
                same_s5 = (
                    s5_old.get('scenarios_csv') == s5_now['scenarios_csv']
                    and s5_old.get('area_weights_tif') == s5_now['area_weights_tif']
                    and s5_old.get('magpie_netcdfs') == s5_now['magpie_netcdfs']
                )
                if same_s1 and same_s23 and same_s5:
                    return existing
        except (FileNotFoundError, ValueError, OSError, SystemExit):
            pass

    s3_1 = build_s3_1_climate_tables(just_cc_levels_dir, sum_y2023_har_path, output_dir)
    s3_23 = build_s3_2_s3_3_shock_tables(annual_just_es_dir, output_dir)
    s3_5 = build_s3_5_magpie_table(scenarios_csv_path, base_data_dir, output_dir)
    outputs = {}
    for fname, rec in {**s3_1['outputs'], **s3_23['outputs'], **s3_5['outputs']}.items():
        outputs[fname] = {'sha256': rec['sha256']}
    manifest = {
        'target': 'retained_stress_clean_arm',
        'preparation_identity': prep_id,
        'items': list(SI_DATA_ITEMS),
        'sources': {
            's3_1': s3_1['sources'],
            's3_2_s3_3': s3_23['sources'],
            's3_5': s3_5['sources'],
        },
        'outputs': outputs,
    }
    with open(mpath, 'w', encoding='utf-8') as handle:
        json.dump(manifest, handle, indent=2)
        handle.write('\n')
    return manifest


def si_s4_1(d, output_dir, written):
    """plot_decomposition_final.py: the earlier rendering of main Figure 2 that the SI embeds."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    scenarios = ORDINARY[:6] + ['current_policies', 'current_policies-es10', 'current_policies-es20', 'current_policies-es30']
    names = ['Net Zero', 'Below 2°C', 'Low Demand', 'NDCs', 'Delayed Transition', 'Fragmented World', 'Current Policies', 'ES10', 'ES20', 'ES30']
    colors = ['#48915e', '#6db879', '#478e9c', '#775391', '#9c72aa', '#dd7467', '#b64e41', '#57a3bd', '#333333', '#873e76']
    labels, palette = dict(zip(scenarios, names)), dict(zip(scenarios, colors))
    end = d[d.year == 2050].set_index('scenario')
    plt.rcParams.update({'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    fig = plt.figure(figsize=(18, 8))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.1, 1], left=.065, right=.98, top=.88, bottom=.22, wspace=.66)
    a, b = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
    for s in scenarios:
        g = d[d.scenario == s].sort_values('year')
        a.plot(g.year, g.just_es_pct, color=palette[s], lw=1.9)
    from ngfs_pnas_figures import data_limits, endpoint_label_positions, is_computed
    computed = is_computed(written)
    ylim = data_limits(d[d.scenario.isin(scenarios)].just_es_pct) if computed else (-.55, .012)
    a.set(xlim=(2023, 2050), ylim=ylim, xticks=[2023, 2030, 2040, 2050], xlabel='Year', ylabel='Difference from baseline (%)')
    a.set_title('A. GDP effects over time', loc='left', pad=16, fontweight='normal')
    a.grid(alpha=.16)
    a.axhline(0, color='#999999', lw=.6)
    order = sorted(scenarios[:7], key=lambda s: end.loc[s, 'just_es_pct'], reverse=True)
    positions = endpoint_label_positions(order, end, ylim if computed else None)
    for s in scenarios[7:]:
        positions[s] = float(end.loc[s, 'just_es_pct'])
    for s in order + scenarios[7:]:
        y, ly = float(end.loc[s, 'just_es_pct']), positions[s]
        a.plot([2050, 2051.2, 2052.3], [y, ly, ly], color=palette[s], lw=.85, clip_on=False)
        a.text(2052.6, ly, labels[s], color=palette[s], va='center', fontsize=10.5, clip_on=False)
    barorder = order + scenarios[7:]
    for i, s in enumerate(barorder):
        x, y = float(end.loc[s, 'just_es_clean_pct']), float(end.loc[s, 'difference_pp'])
        b.barh(i, x, height=.57, color='#4178A8')
        b.barh(i, y, left=x if x * y >= 0 else 0, height=.57, color='#DE9945')
    b.set_yticks(range(len(barorder)), [labels[s] for s in barorder])
    b.invert_yaxis()
    if computed:
        clean, diff = end.loc[barorder, 'just_es_clean_pct'].astype(float), end.loc[barorder, 'difference_pp'].astype(float)
        b.set_xlim(*data_limits(list(clean) + list(diff) + list(clean + diff)))
    else:
        b.set_xlim(-.55, 0)
    b.set_xlabel('Percentage points of 2050 baseline GDP', labelpad=12)
    b.set_title('B. GDP decomposition of Nature Dependencies', loc='left', pad=16, fontweight='normal')
    b.grid(axis='x', alpha=.16)
    b.set_axisbelow(True)
    b.spines['left'].set_visible(False)
    b.tick_params(axis='y', length=0, pad=9)
    b.axvline(0, color='#888888', lw=.8)
    if computed:
        # Both arms carry the same ES reduction; the difference is between arms, not an effect with the stress removed.
        legend = ('Clean arm (same ES reduction, no added climate shocks)', 'Difference between full and clean arms')
        note = 'Orange: difference between the full and clean arms at the same ES reduction (ES10/20/30 stress in both arms).'
    else:
        legend = ('Direct effect of nature', 'Climate-amplified effect of nature')
        note = 'Stress cases: orange includes imposed terrestrial stress and climate mediation relative to the unstressed terrestrial reference.'
    fig.legend(handles=[Patch(color='#4178A8', label=legend[0]), Patch(color='#DE9945', label=legend[1])],
               loc='lower center', bbox_to_anchor=((b.get_position().x0 + b.get_position().x1) / 2, .055), ncol=1, frameon=False, fontsize=11)
    fig.text(.065, .035, note, fontsize=9, color='#555555')
    plain_save(fig, output_dir, 'si_figure_s4_1', 200, written)
    plt.close(fig)


def si_s4_2(figure_dir, output_dir, written):
    """plot_stress_comparison.py regional-signs block, from its stress_regional_signs_2050.csv."""
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import Patch
    regional = pd.read_csv(data(figure_dir, 'si_s4_2_stress_regional_signs_2050.csv'), index_col='region')
    scenarios, tolerance = list(regional.columns), 1e-6
    sign = np.sign(regional.where(regional.abs() > tolerance, 0))
    changed = sign.nunique(axis=1) > 1
    regional = regional.loc[sorted(regional.index, key=lambda r: (not changed[r], r))]
    counts = [int((sign[s] > 0).sum()) for s in scenarios]
    from ngfs_pnas_figures import is_computed
    computed = is_computed(written)
    if len(regional) != 50:
        raise SystemExit('REFUSING: S.4.2 has %d regions, not 50' % len(regional))
    if not computed and counts != [19, 12, 11, 12]:  # the manuscript figure's stated counts; computed data states its own
        raise SystemExit('REFUSING: S.4.2 regions gaining are %s of %d, not the 19/12/11/12 of 50 the figure states' % (counts, len(regional)))
    plt.rcParams.update({'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    fig, axes = plt.subplots(1, 2, figsize=(12, 10))
    cmap = ListedColormap(['#f4dac1', '#eeeeee', '#c5dfe9'])
    norm = BoundaryNorm([-1.5, -.5, .5, 1.5], 3)
    for ax, start in zip(axes, [0, 25]):
        block = regional.iloc[start:start + 25]
        ax.imshow(np.sign(block.where(block.abs() > tolerance, 0)), cmap=cmap, norm=norm, aspect='auto')
        for i, (_, row) in enumerate(block.iterrows()):
            for j, value in enumerate(row):
                ax.text(j, i, f'{value:+.3f}' if abs(value) >= .0005 else f'{value:+.5f}', ha='center', va='center', fontsize=9, color='#222222')
        ax.set_xticks(range(4), ['Current\nPolicies', 'ES10', 'ES20', 'ES30'])
        ax.xaxis.tick_top()
        ax.tick_params(length=0, pad=6)
        ax.set_yticks(range(len(block)), [r.upper() + (' *' if changed[r] else '') for r in block.index])
        ax.set_xticks(np.arange(-.5, 4, 1), minor=True)
        ax.set_yticks(np.arange(-.5, len(block), 1), minor=True)
        ax.grid(which='minor', color='white', linewidth=1.5)
        ax.tick_params(which='minor', length=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
    fig.suptitle('Regional GDP signs in 2050', fontsize=16, fontweight='normal', y=.98)
    fig.text(.5, .933, 'Regions gaining / losing:  ' + '   ·   '.join('%s %d / %d' % (s, c, len(regional) - c) for s, c in zip(scenarios, counts)),
             ha='center', fontsize=10)
    fig.legend(handles=[Patch(facecolor='#c5dfe9', label='GDP gain'), Patch(facecolor='#f4dac1', label='GDP loss')],
               loc='lower center', bbox_to_anchor=(.5, .045), ncol=2, frameon=False)
    fig.text(.5, .018, 'Cells report GDP differences from baseline (%). * Sign changes across the four cases, listed first.\n'
             'Region codes follow the model. Colours indicate sign, not magnitude. These are scenario comparisons, not confidence intervals.',
             ha='center', fontsize=9, color='#555555')
    fig.subplots_adjust(left=.09, right=.98, top=.87, bottom=.12, wspace=.28)
    plain_save(fig, output_dir, 'si_figure_s4_2', 180, written, bbox_inches='tight')
    plt.close(fig)


QUICK_SCENARIOS = dict(zip(['current_policies', 'net_zero', 'below_2c', 'low_demand', 'delayed_transition', 'fragmented_world', 'ndcs', 'current_policies-es20'],
                           ['Current Policies', 'Net Zero', 'Below 2°C', 'Low Demand', 'Delayed Transition', 'Fragmented World', 'NDCs', 'ES20']))
FOOT = ('Selected ES-only results • cumulative timber cap ±5% unchanged • all 50 regions retained\n'
        'Reporting sensitivity, not confidence intervals. Positive values denote losses. No new model solves.')


def si_s4_3(figure_dir, output_dir, written):
    """quick_sensitivity.py discount-rate page, from its quick_sensitivity.csv (source path column removed)."""
    import matplotlib.pyplot as plt
    result = pd.read_csv(data(figure_dir, 'si_s4_3_quick_sensitivity.csv'))
    plt.rcParams.update({'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    fig, ax = plt.subplots(figsize=(11.7, 8.3))
    for j, rate in enumerate([0, .014, .03, .05]):
        z = result[result.discount_rate == rate].set_index('scenario').loc[list(QUICK_SCENARIOS)]
        ax.scatter(z.cumulative_loss_trillion_model_usd, np.arange(8) + (j - 1.5) * .13, label=f'{100 * rate:g}%', s=42)
    ax.set_yticks(range(8), QUICK_SCENARIOS.values())
    ax.invert_yaxis()
    ax.set_xlabel('Cumulative discounted GDP loss, 2024–2050 (trillion model USD)')
    ax.set_title('Sensitivity to the discount rate', fontweight='normal', pad=18)
    ax.grid(axis='x', alpha=.2)
    ax.set_axisbelow(True)
    ax.legend(title='Annual discount rate; reference year 2023', loc='upper center', bbox_to_anchor=(.5, -.12), ncol=4, frameon=False)
    fig.text(.04, .025, FOOT, fontsize=9)
    fig.subplots_adjust(left=.23, right=.96, top=.88, bottom=.24)
    plain_save(fig, output_dir, 'si_figure_s4_3', 150, written)
    plt.close(fig)


def si_s4_4(figure_dir, output_dir, written):
    """quick_sensitivity.py regional_aggregation_timeseries figure, from regional_aggregation_timeseries.csv."""
    import matplotlib.pyplot as plt
    series = pd.read_csv(data(figure_dir, 'si_s4_4_s4_5_regional_aggregation_timeseries.csv'))
    series = series[series.year >= 2024]  # the generator wrote this figure from its 2024-2050 series
    plt.rcParams.update({'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    fig, axes = plt.subplots(2, 4, figsize=(14, 7.2))
    metrics = [('global_gdp_pct', 'Global GDP', '#256b9b', '-'), ('equal_region_mean_pct', 'Equal-region mean', '#d27b28', '--'),
               ('median_region_pct', 'Median region', '#248872', ':')]
    ordinary = series[series.scenario != 'current_policies-es20']
    lo, hi = ordinary[[m[0] for m in metrics]].min().min(), ordinary[[m[0] for m in metrics]].max().max()
    for ax, (s, label) in zip(axes.flat, QUICK_SCENARIOS.items()):
        z = series[series.scenario == s]
        for column, legend, color, style in metrics:
            ax.plot(z.year, z[column], label=legend, color=color, linestyle=style, linewidth=2)
        ax.axhline(0, color='.5', linewidth=.7)
        ax.set_title(label + (' (different y-scale)' if s == 'current_policies-es20' else ''), fontweight='normal', fontsize=11)
        ax.set_xlim(2024, 2050)
        ax.set_xticks([2024, 2030, 2040, 2050])
        ax.grid(alpha=.18)
        if s != 'current_policies-es20':
            ax.set_ylim(lo - .06 * (hi - lo), max(0, hi) + .06 * (hi - lo))
    fig.supylabel('GDP difference from the same-year baseline (%)', x=.012)
    fig.supxlabel('Year', y=.18)
    fig.suptitle('Annual GDP effects under alternative regional aggregation', fontweight='normal', y=.97)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='lower center', bbox_to_anchor=(.5, .105), ncol=3, frameon=False)
    fig.text(.04, .035, '2024–2050 • 50 regions • selected ES-only results • cumulative timber cap ±5% unchanged\n'
             'Ordinary scenarios share a y-scale. ES20 uses a separate y-scale. Mean and median summarize regional percentage effects.', fontsize=9)
    fig.subplots_adjust(left=.075, right=.98, top=.88, bottom=.26, hspace=.4, wspace=.3)
    plain_save(fig, output_dir, 'si_figure_s4_4', 160, written)
    plt.close(fig)


def si_s4_5(figure_dir, output_dir, written):
    """quick_sensitivity.py regional_aggregation_ordinary_scenarios figure (seven NGFS scenarios)."""
    import matplotlib.pyplot as plt
    series = pd.read_csv(data(figure_dir, 'si_s4_4_s4_5_regional_aggregation_timeseries.csv'))
    order = ['net_zero', 'below_2c', 'low_demand', 'ndcs', 'delayed_transition', 'fragmented_world', 'current_policies']
    colors = ['#48915e', '#6db879', '#478e9c', '#775391', '#9c72aa', '#dd7467', '#b64e41']
    plt.rcParams.update({'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    fig, axes = plt.subplots(1, 2, figsize=(11.7, 5.8), sharey=True)
    for ax, (column, title) in zip(axes, [('global_gdp_pct', 'A. Global GDP'), ('equal_region_mean_pct', 'B. Equal-region mean')]):
        for scenario, color in zip(order, colors):
            z = series[series.scenario == scenario]
            ax.plot(z.year, z[column], color=color, label=QUICK_SCENARIOS[scenario], linewidth=1.8)
        ax.set_title(title, fontweight='normal')
        ax.axhline(0, color='.5', linewidth=.6)
        ax.set_xlim(2023, 2050)
        ax.set_xticks([2023, 2030, 2040, 2050])
        ax.set_xlabel('Year')
        ax.grid(alpha=.18)
    axes[0].set_ylabel('GDP difference from the same-year baseline (%)')
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='lower center', bbox_to_anchor=(.5, .1), ncol=4, frameon=False)
    fig.text(.055, .025, 'All panels share the same vertical scale. 2023 is the common reference year.\n'
             'B is the unweighted mean of percentage effects across 50 regions. Selected ES-only results, timber cap ±5% unchanged.', fontsize=9)
    fig.subplots_adjust(left=.065, right=.98, top=.9, bottom=.32, wspace=.12)
    plain_save(fig, output_dir, 'si_figure_s4_5', 170, written, bbox_inches='tight')
    plt.close(fig)


def check_si_consistency(figure_dir, d):
    """The SI tables must agree with each other and with Figure 2 wherever they report the same quantity."""
    w = pd.read_csv(data(figure_dir, 'crosscheck_world_gdp_20261020.csv')).set_index(['scenario', 'year']).aggregate_pct
    series = pd.read_csv(data(figure_dir, 'si_s4_4_s4_5_regional_aggregation_timeseries.csv')).set_index(['scenario', 'year'])
    quick = pd.read_csv(data(figure_dir, 'si_s4_3_quick_sensitivity.csv'))
    cumulative = pd.read_csv(data(figure_dir, 'si_s3_4_cumulative_gdp_losses.csv')).set_index(['scenario', 'year']).cumulative_loss_model_million
    checks = {
        'S.4.4/S.4.5 global series equals the Figure 2 world series': float((series.global_gdp_pct - w.reindex(series.index)).abs().max()),
        'S.4.3 2050 global loss equals minus the Figure 2 2050 value': float(max(abs(r.global_gdp_loss_2050_pct + w[(r.scenario, 2050)]) for r in quick.itertuples())),
        'S.4.3 undiscounted total equals the S.3.4 cumulative sum': float(max(abs(r.cumulative_loss_trillion_model_usd * 1e6 - cumulative[(r.scenario, 2050)])
                                                                             for r in quick[quick.discount_rate == 0].itertuples())),
    }
    failed = {k: v for k, v in checks.items() if not v < 1e-6}
    if failed:
        raise SystemExit('REFUSING: SI tables disagree: %s' % failed)
    return checks


def draw_si(figure_dir, output_dir, d, written):
    """All SI figures that can be drawn from bundled tables. Returns the consistency checks."""
    checks = check_si_consistency(figure_dir, d)
    si_s3_1(figure_dir, output_dir, written)
    si_s3_2(figure_dir, output_dir, written)
    si_s3_3(figure_dir, output_dir, written)
    si_s3_4(figure_dir, output_dir, written)
    si_s3_5(figure_dir, output_dir, written)
    si_s3_6(figure_dir, output_dir, written)
    si_s4_1(d, output_dir, written)
    si_s4_2(figure_dir, output_dir, written)
    si_s4_3(figure_dir, output_dir, written)
    si_s4_4(figure_dir, output_dir, written)
    si_s4_5(figure_dir, output_dir, written)
    return checks


def draw_si_computed(figure_dir, output_dir, d, written, s3_6_data_dir=None, include_si_data=False):
    """The SI figures drawn from this project's own outputs: S.3.4, S.4.1-S.4.5, plus S.3.1-S.3.3/S.3.5/S.3.6 when prepared."""
    checks = check_si_consistency(figure_dir, d)
    if include_si_data:
        si_s3_1(figure_dir, output_dir, written)
        si_s3_2(figure_dir, output_dir, written)
        si_s3_3(figure_dir, output_dir, written)
    si_s3_4(figure_dir, output_dir, written)
    if include_si_data:
        si_s3_5(figure_dir, output_dir, written)
    if s3_6_data_dir is not None:
        si_s3_6_computed(s3_6_data_dir, output_dir, written)
    si_s4_1(d, output_dir, written)
    si_s4_2(figure_dir, output_dir, written)
    si_s4_3(figure_dir, output_dir, written)
    si_s4_4(figure_dir, output_dir, written)
    si_s4_5(figure_dir, output_dir, written)
    return checks
