"""Draw the paper's main and SI figures from one stated source. Task code; run through run_ngfs_pnas.py or
run_paper_figures.py.

Two sources, never mixed:
  - 'computed': this project's own results. The seven GDP tables come only from a paper_gdp_tables output whose
    manifest says target='retained_stress_clean_arm'; bundled GDP tables are never read. What those tables carry is
    drawn (Figures 2-4, SI S.3.4 and S.4.1-S.4.5), plus S.3.1-S.3.3, S.3.5 and S.3.6 from this project's SI data,
    each image labelled as computed, and nothing is checked against the manuscript's numbers.
  - 'supplied': the figures of the tables bundled in paper_figures/data (or a target='unstressed_clean_arm'
    extraction), checked against the numbers the manuscript states. Described below.

Writes figure PNG (and PDF for the drawn figures) and manifest.json, with every input and output sha256 and every
check made, into the output directory it is given.

What it reproduces, and how far (paper_figures/README.md has the detail):
  - Figures 2, 3 and 4 are drawn from the bundled tables with the plotting code of their original
    generators. Their values are checked against the numbers the manuscript states.
  - Figures 1 and 5 are conceptual diagrams with no data. The bundled images are the ones embedded in
    the manuscript (manuscript_20261104q.docx); no reproducible source for those exact
    versions was found, so they are copied, not drawn.
  - The SI Appendix figures (si_20261104q.docx, S.3.1 to S.4.5) are drawn by ngfs_pnas_si_figures.py from
    bundled tables, again with the plotting code of their generators. S.3.6 is drawn from a bundled
    display grid sampled from the two 300 m SEALS maps; its caption's panel A is not in the
    manuscript image and is not drawn. The SI text tables (1.1, 1.2, 2.1, 5.1) are not figures and are not drawn.

The supplied tables hold the specification the 20261104 manuscript reports (target label
unstressed_clean_arm: timber cumulative cap of plus or minus 5%, unstressed terrestrial clean arm). They are not
outputs of run_ngfs_pnas.py, which computes the paper's specification (retained_stress_clean_arm: the
same ES10/20/30 stress in the full and the clean arm). Never substitute one for the other.
"""
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import textwrap

import numpy as np
import pandas as pd

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
FIGURE_DIR = os.path.join(PACKAGE_DIR, 'paper_figures')
YEARS = list(range(2023, 2051))
ORDINARY = ['net_zero', 'below_2c', 'low_demand', 'ndcs', 'delayed_transition', 'fragmented_world', 'current_policies']
STRESS = ['current_policies-es10', 'current_policies-es20', 'current_policies-es30']
PARTITIONS = {'GEOGRAPHIC_REGIONS': 'GEO_REGION_COLORS', 'INCOME_GROUPS': 'INCOME_GROUP_COLORS'}
DRAWN_FIGURES = (
    'figure_2', 'figure_3', 'figure_4',
    'si_figure_s3_1', 'si_figure_s3_2', 'si_figure_s3_3', 'si_figure_s3_4', 'si_figure_s3_5', 'si_figure_s3_6',
    'si_figure_s4_1', 'si_figure_s4_2', 'si_figure_s4_3', 'si_figure_s4_4', 'si_figure_s4_5',
)
EXPECTED_FIGURE_OUTPUTS = frozenset(
    {'figure_1.png', 'figure_5.png'}
    | {f'{name}.{ext}' for name in DRAWN_FIGURES for ext in ('png', 'pdf')}
)
REGENERATED_GDP_FILES = (
    'fig2_gdp_decomposition.csv',
    'fig3_fig4_grouped_gdp.csv',
    'crosscheck_world_gdp_20261020.csv',
    'si_s3_4_cumulative_gdp_losses.csv',
    'si_s4_2_stress_regional_signs_2050.csv',
    'si_s4_3_quick_sensitivity.csv',
    'si_s4_4_s4_5_regional_aggregation_timeseries.csv',
)
REGENERATED_GDP_RELPATHS = {'data/' + f for f in REGENERATED_GDP_FILES}
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')

# Numbers the manuscript (manuscript_20261104q.docx) states, with the paragraph that states them. Each is
# (scenarios, low, high, decimals): the plotted 2050 values, rounded to `decimals`, must span low..high.
FIGURE2_STATED = {  # P42 and P44: 2050 world GDP difference (%), as (stated value, decimal places stated)
    'low_demand': (-0.069, 3), 'net_zero': (-0.070, 3), 'below_2c': (-0.070, 3), 'ndcs': (-0.071, 3),
    'current_policies': (-0.072, 3), 'fragmented_world': (-0.073, 3), 'delayed_transition': (-0.073, 3),
    'current_policies-es20': (-0.34, 2)}
FIGURE2_ADDITIONAL = {'current_policies-es10': 0.13, 'current_policies-es20': 0.27, 'current_policies-es30': 0.45}  # P44, net of 0.07
GROUP_STATED = {  # P47 and P48 (Figure 3, seven NGFS scenarios) and P50 (Figure 4, ES20)
    ('figure_3', 'Sub-Saharan Africa'): (-0.47, -0.44, 2), ('figure_3', 'South Asia'): (-0.38, -0.37, 2),
    ('figure_3', 'East Asia & Pacific'): (-0.12, -0.12, 2), ('figure_3', 'North America'): (0.02, 0.03, 2),
    ('figure_3', 'Europe & Central Asia'): (0.05, 0.07, 2), ('figure_3', 'Lower middle income'): (-0.38, -0.37, 2),
    ('figure_3', 'Low income'): (-0.37, -0.33, 2), ('figure_3', 'Upper middle income'): (-0.09, -0.09, 2),
    ('figure_3', 'High income'): (0.03, 0.04, 2),
    ('figure_4', 'Sub-Saharan Africa'): (-1.3, -1.3, 1), ('figure_4', 'East Asia & Pacific'): (-0.9, -0.9, 1),
    ('figure_4', 'South Asia'): (-0.7, -0.7, 1), ('figure_4', 'North America'): (0.14, 0.14, 2),
    ('figure_4', 'Europe & Central Asia'): (0.07, 0.07, 2), ('figure_4', 'Low income'): (-1.0, -1.0, 1),
    ('figure_4', 'Lower middle income'): (-1.2, -1.2, 1), ('figure_4', 'Upper middle income'): (-0.6, -0.6, 1),
    ('figure_4', 'High income'): (0.08, 0.08, 2)}


def sha256(path):
    with open(path, 'rb') as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def read_inventory(figure_dir=FIGURE_DIR):
    with open(os.path.join(figure_dir, 'figure_inventory.csv'), encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def verify_bundled_files(figure_dir=FIGURE_DIR, skip_relpaths=()):
    """Refuse unless every required bundled file in the inventory exists with its recorded sha256."""
    skip = set(skip_relpaths)
    checked, problems = {}, []
    for row in read_inventory(figure_dir):
        if not row['file'] or row['file'] in checked or row['file'] in skip:
            continue
        path = os.path.join(figure_dir, row['file'])
        if not os.path.isfile(path):
            problems.append('%s is missing' % row['file'])
        elif sha256(path) != row['sha256']:
            problems.append('%s has sha256 %s, not the recorded %s' % (row['file'], sha256(path), row['sha256']))
        else:
            checked[row['file']] = row['sha256']
    if problems:
        raise SystemExit('REFUSING: bundled figure inputs do not match figure_inventory.csv: ' + '; '.join(problems))
    return checked


PROVENANCE_TARGETS = {'supplied': 'unstressed_clean_arm', 'computed': 'retained_stress_clean_arm'}
# What the computed source draws from the seven GDP tables alone. The SI items that need shock, MAgPIE or SEALS
# tables are added when this project's SI data exist; the conceptual artwork is never drawn as a computed result.
COMPUTED_ITEMS = ('figure_2', 'figure_3', 'figure_4', 'si_figure_s3_4', 'si_figure_s4_1', 'si_figure_s4_2',
                 'si_figure_s4_3', 'si_figure_s4_4', 'si_figure_s4_5')
COMPUTED_NOTE = ("Computed by this project's own run (ES10/20/30 stress retained in both the full and the clean arm); "
                'not the supplied tables.')


class Written(list):
    """The list of written files, carrying the provenance every save helper stamps onto its image."""

    def __init__(self, provenance):
        super().__init__()
        self.provenance = provenance


# Caption phrases true only of the supplied specification. The computed run keeps the ±5% timber cumulative cap and the
# Bangladesh zero (timber_cumulative_bounds and es_shock_zero_regions in ngfs_pnas_parameters.csv), so those phrases
# stay; only the clean arm differs: it carries the same ES stress, so "unstressed" is false for a computed image.
SUPPLIED_ONLY_PHRASES = (
    ('relative to the unstressed terrestrial reference', 'relative to the clean arm at the same ES reduction'),
)


def stamp(fig, written):
    """Called last, just before saving. For a computed image: label it as computed and replace every caption phrase that
    describes only the supplied specification. A plain list (the supplied path and its tests) changes nothing."""
    if getattr(written, 'provenance', 'supplied') != 'computed':
        return
    from matplotlib.text import Text
    for item in fig.findobj(Text):
        text = item.get_text()
        for old, new in SUPPLIED_ONLY_PHRASES:
            text = text.replace(old, new)
        if text != item.get_text():
            item.set_text(text)
    fig.text(.5, .995, COMPUTED_NOTE, ha='center', va='top', fontsize=8, color='#8B0000')


def is_computed(written):
    """True for the computed source (a Written list); the supplied path and its plain lists keep the manuscript layout."""
    return getattr(written, 'provenance', 'supplied') == 'computed'


def data_limits(values, pad=.06):
    """(low, high) covering every finite value and zero, padded, so computed data of any sign or size is never clipped."""
    finite = [float(v) for v in values if np.isfinite(v)]
    if not finite:
        raise SystemExit('REFUSING: nothing finite to plot')
    lo, hi = min(finite + [0.0]), max(finite + [0.0])
    span = (hi - lo) or 1e-3
    return lo - pad * span, hi + pad * span


def endpoint_label_positions(order, end, ylim=None, top=-.016, bottom=-.151):
    """Label heights for the ordinary scenarios' 2050 endpoints, in endpoint order. With no ylim (supplied) the
    manuscript spread is kept; given the computed axis range, the labels centre on the endpoints, at least 4% of the
    axis apart so they never overlap, and stay inside the axis."""
    if ylim is not None:
        values = [float(end.loc[s, 'just_es_pct']) for s in order]
        low, high = min(ylim), max(ylim)
        span = max(max(values) - min(values), .04 * (high - low) * (len(order) - 1))
        middle = min(max((max(values) + min(values)) / 2, low + span / 2), high - span / 2)
        top, bottom = middle + span / 2, middle - span / 2
    return dict(zip(order, np.linspace(top, bottom, len(order))))


def verify_regenerated_gdp_dir(regenerated_gdp_dir, target='unstressed_clean_arm'):
    """Verify a paper_gdp_tables output directory for one target ('unstressed_clean_arm' or 'retained_stress_clean_arm').

    Shared by the figures and the tables. Never falls back to bundled GDP CSVs.
    Raises FileNotFoundError for missing directory/manifest/CSV and ValueError for wrong target,
    unreadable manifest, or hash mismatch.
    """
    gdp_dir = os.path.abspath(str(regenerated_gdp_dir))
    if not os.path.isdir(gdp_dir):
        raise FileNotFoundError('Regenerated GDP directory does not exist: %s' % gdp_dir)
    manifest_path = os.path.join(gdp_dir, 'paper_gdp_tables_manifest.json')
    if not os.path.isfile(manifest_path):
        raise FileNotFoundError('Missing paper_gdp_tables_manifest.json in %s' % gdp_dir)
    try:
        manifest = json.loads(open(manifest_path, encoding='utf-8').read())
    except (OSError, ValueError) as exc:
        raise ValueError('Unreadable paper_gdp_tables_manifest.json in %s: %s' % (gdp_dir, exc)) from exc
    found = manifest.get('target')
    if found != target:
        raise ValueError(
            'Refusing regenerated GDP target=%r; this provenance accepts target=%r only '
            '(unstressed_clean_arm and retained_stress_clean_arm results are never relabelled as each other)'
            % (found, target)
        )
    outputs = manifest.get('outputs') or {}
    verified = {}
    for fname in REGENERATED_GDP_FILES:
        meta = outputs.get(fname)
        expected = meta.get('sha256') if isinstance(meta, dict) else None
        if not isinstance(expected, str) or not SHA256_RE.fullmatch(expected):
            raise ValueError('%s lacks a valid sha256 in paper_gdp_tables_manifest.json' % fname)
        path = os.path.join(gdp_dir, fname)
        if not os.path.isfile(path):
            raise FileNotFoundError('Missing regenerated GDP CSV: %s' % path)
        actual = sha256(path)
        if actual != expected:
            raise ValueError('SHA256 mismatch for regenerated %s: expected %s, got %s' % (fname, expected, actual))
        verified[fname] = actual
    return verified, sha256(manifest_path), manifest


def _is_inside(path, root):
    p = os.path.realpath(path)
    r = os.path.realpath(root)
    return p == r or p.startswith(r + os.sep)


def _renderer_identity(figure_dir):
    return {
        'ngfs_pnas_figures.py': sha256(os.path.abspath(__file__)),
        'ngfs_pnas_si_figures.py': sha256(os.path.join(PACKAGE_DIR, 'ngfs_pnas_si_figures.py')),
        'figure_inventory.csv': sha256(os.path.join(figure_dir, 'figure_inventory.csv')),
    }


def _check_existing_figure_output(
    output_dir, input_mode, regenerated_inputs, bundled_inputs, regen_manifest_sha, renderer_id, expected=None
):
    """Reuse output_dir only when manifest, renderer identity, and all 30 expected files match; else refuse."""
    manifest_path = os.path.join(output_dir, 'manifest.json')
    if os.path.isfile(manifest_path):
        existing = json.loads(open(manifest_path, encoding='utf-8').read())
        same_inputs = (
            existing.get('input_mode') == input_mode
            and existing.get('regenerated_inputs') == regenerated_inputs
            and existing.get('bundled_inputs') == bundled_inputs
            and existing.get('regenerated_gdp_manifest_sha256') == regen_manifest_sha
            and existing.get('renderer_identity') == renderer_id
        )
        outputs = existing.get('outputs') or {}
        same_outputs = set(outputs) == (expected or EXPECTED_FIGURE_OUTPUTS) and all(
            os.path.isfile(os.path.join(output_dir, name))
            and sha256(os.path.join(output_dir, name)) == digest
            for name, digest in outputs.items()
        )
        if same_inputs and same_outputs:
            return existing
        raise SystemExit(
            'REFUSING: output directory %s already holds different, stale, or incomplete outputs; '
            'choose a fresh output directory rather than overwriting prior results' % output_dir
        )
    if os.path.isdir(output_dir):
        existing_files = [
            f for f in os.listdir(output_dir)
            if f.startswith(('figure_', 'si_figure_')) and f.endswith(('.png', '.pdf'))
        ]
        if existing_files:
            raise SystemExit(
                'REFUSING: output directory %s already holds figure file(s) without manifest.json: %s'
                % (output_dir, sorted(existing_files)[:5])
            )
    return None


def load_figure2(figure_dir=FIGURE_DIR):
    """The Figure 2 table, checked complete: ten scenarios, every year 2023-2050, the decomposition identity."""
    d = pd.read_csv(os.path.join(figure_dir, 'data', 'fig2_gdp_decomposition.csv'))
    need = {'scenario', 'year', 'just_es_pct', 'just_es_clean_pct', 'difference_pp'}
    if not need <= set(d.columns):
        raise SystemExit('REFUSING: fig2_gdp_decomposition.csv lacks %s' % sorted(need - set(d.columns)))
    if d.duplicated(['scenario', 'year']).any() or not np.isfinite(d[sorted(need - {'scenario'})].to_numpy(float)).all():
        raise SystemExit('REFUSING: fig2_gdp_decomposition.csv has duplicate or non-finite rows')
    for s in ORDINARY + STRESS:
        if d[d.scenario == s].year.sort_values().tolist() != YEARS:
            raise SystemExit('REFUSING: fig2_gdp_decomposition.csv does not cover %s for every year 2023-2050' % s)
    if not np.allclose(d.just_es_clean_pct + d.difference_pp, d.just_es_pct, atol=1e-10, rtol=0):
        raise SystemExit('REFUSING: fig2_gdp_decomposition.csv: reference plus additional does not equal the total')
    if not (d[d.year == 2023][['just_es_pct', 'just_es_clean_pct', 'difference_pp']] == 0).all().all():
        raise SystemExit('REFUSING: fig2_gdp_decomposition.csv: the 2023 base year is not zero')
    return d


def load_groups(figure_dir=FIGURE_DIR):
    """The Figure 3 and 4 table and group definitions, checked complete for every group, scenario and year."""
    g = pd.read_csv(os.path.join(figure_dir, 'data', 'fig3_fig4_grouped_gdp.csv'))
    with open(os.path.join(figure_dir, 'data', 'region_groups.json'), encoding='utf-8') as handle:
        groups = json.load(handle)
    if list(g.columns) != ['partition', 'group', 'scenario', 'year', 'gdp_gap_pct']:
        raise SystemExit('REFUSING: fig3_fig4_grouped_gdp.csv has columns %s' % list(g.columns))
    if g.duplicated(['partition', 'group', 'scenario', 'year']).any() or not np.isfinite(g.gdp_gap_pct.to_numpy(float)).all():
        raise SystemExit('REFUSING: fig3_fig4_grouped_gdp.csv has duplicate or non-finite rows')
    for partition in PARTITIONS:
        for group in groups[partition]:
            for s in ORDINARY + ['current_policies-es20']:
                years = g[(g.partition == partition) & (g.group == group) & (g.scenario == s)].year.sort_values().tolist()
                if years != YEARS:
                    raise SystemExit('REFUSING: fig3_fig4_grouped_gdp.csv does not cover %s / %s / %s for 2023-2050' % (partition, group, s))
    if set(g.group) != {k for p in PARTITIONS for k in groups[p]}:
        raise SystemExit('REFUSING: fig3_fig4_grouped_gdp.csv groups differ from region_groups.json')
    if (g[g.year == 2023].gdp_gap_pct != 0).any():
        raise SystemExit('REFUSING: fig3_fig4_grouped_gdp.csv: the 2023 base year is not zero')
    return g, groups


def check_crosscheck(d, figure_dir=FIGURE_DIR):
    """The 20 October world series must equal Figure 2 exactly for the eight scenarios both hold."""
    t = pd.read_csv(os.path.join(figure_dir, 'data', 'crosscheck_world_gdp_20261020.csv'))
    m = t.merge(d, on=['scenario', 'year'])
    if sorted(m.scenario.unique()) != sorted(ORDINARY + ['current_policies-es20']) or len(m) != 8 * len(YEARS):
        raise SystemExit('REFUSING: the cross-check table does not cover the eight shared scenarios')
    largest = float((m.aggregate_pct - m.just_es_pct).abs().max())
    if largest > 1e-12:
        raise SystemExit('REFUSING: Figure 2 differs from the 20 October world series by %.3g' % largest)
    return {'scenarios': 8, 'years': len(YEARS), 'largest_difference': largest}


def check_stated_values(d, g):
    """Every number the manuscript states for Figures 2-4 must follow from the plotted values."""
    end, results, failures = d[d.year == 2050].set_index('scenario'), [], []
    # The precision is stated explicitly: repr(-0.070) is '-0.07', so deriving it from repr checks a three-place value at two.
    for s, (stated, decimals) in FIGURE2_STATED.items():
        ok = round(float(end.loc[s, 'just_es_pct']), decimals) == stated
        results.append(dict(figure='figure_2', item=s, plotted=float(end.loc[s, 'just_es_pct']), stated=stated, ok=ok))
    for s, stated in FIGURE2_ADDITIONAL.items():
        value = -(float(end.loc[s, 'just_es_pct']) + 0.07)
        ok = round(value, 2) == stated
        results.append(dict(figure='figure_2', item=s + ' additional to 0.07', plotted=value, stated=stated, ok=ok))
    final = g[g.year == 2050]
    for (figure, group), (low, high, decimals) in GROUP_STATED.items():
        scenarios = ORDINARY if figure == 'figure_3' else ['current_policies-es20']
        values = final[(final.group == group) & final.scenario.isin(scenarios)].gdp_gap_pct
        span = (round(float(values.min()), decimals), round(float(values.max()), decimals))
        ok = span == (low, high)
        results.append(dict(figure=figure, item=group, plotted=[float(values.min()), float(values.max())], stated=[low, high], ok=ok))
    failures = [r for r in results if not r['ok']]
    if failures:
        raise SystemExit('REFUSING: plotted values disagree with the manuscript: %s' % failures)
    return results


def finish(ax):
    ax.axhline(0, c='gray', lw=.5)
    ax.set_xticks([2023, 2030, 2040, 2050])
    ax.set_xlim(2023, 2050)
    ax.grid(alpha=.15)


def save(fig, output_dir, name, title, caption, written):
    """reproduce_manuscript_panels.py's save, writing PNG and PDF."""
    fig.suptitle(title, fontsize=15)
    fig.text(.02, .015, caption, fontsize=8)
    fig.tight_layout(rect=(0, .075, 1, .95))
    stamp(fig, written)
    for ext in ['png', 'pdf']:
        path = os.path.join(output_dir, name + '.' + ext)
        fig.savefig(path, dpi=180)
        written.append(path)


def figure_2(d, output_dir, written):
    """plot_decomposition_interpreted_20261104.py, unchanged except for its input and output paths."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    scenarios = ['net_zero', 'below_2c', 'low_demand', 'ndcs', 'delayed_transition', 'fragmented_world', 'current_policies',
                 'current_policies-es10', 'current_policies-es20', 'current_policies-es30']
    names = ['Net Zero', 'Below 2°C', 'Low Demand', 'NDCs', 'Delayed Transition', 'Fragmented World', 'Current Policies', 'ES10', 'ES20', 'ES30']
    colors = ['#48915e', '#6db879', '#478e9c', '#775391', '#9c72aa', '#dd7467', '#b64e41', '#57a3bd', '#333333', '#873e76']
    labels, palette = dict(zip(scenarios, names)), dict(zip(scenarios, colors))
    end = d[d.year == 2050].set_index('scenario')
    plt.rcParams.update({'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    fig = plt.figure(figsize=(18, 8))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.1, 1], left=.065, right=.98, top=.88, bottom=.28, wspace=.66)
    a, b = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
    for s in scenarios:
        g = d[d.scenario == s].sort_values('year')
        a.plot(g.year, g.just_es_pct, color=palette[s], lw=1.9)
    computed = is_computed(written)
    ylim = data_limits(d[d.scenario.isin(scenarios)].just_es_pct) if computed else (-.55, .012)
    a.set(xlim=(2023, 2050), ylim=ylim, xticks=[2023, 2030, 2040, 2050], xlabel='Year', ylabel='Difference from baseline (%)')
    a.set_title('A. GDP effects over time', loc='left', pad=16, fontweight='normal')
    a.grid(alpha=.16)
    a.axhline(0, color='#999999', lw=.6)
    order = sorted(scenarios[:7], key=lambda s: end.loc[s, 'just_es_pct'], reverse=True)
    positions = endpoint_label_positions(order, end, ylim if computed else None)  # labels spread, endpoint order kept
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
    legend = (('Clean arm (same ES reduction, no added climate shocks)', 'Difference between full and clean arms')
              if computed else ('Reference nature effect', 'Additional nature effect'))
    fig.legend(handles=[Patch(color='#4178A8', label=legend[0]), Patch(color='#DE9945', label=legend[1])],
               loc='lower center', bbox_to_anchor=((b.get_position().x0 + b.get_position().x1) / 2, .12), ncol=1, frameon=False, fontsize=11)
    if computed:
        # Both arms carry the same ES reduction (the ES10/20/30 stress included), but the economy responds to it
        # nonlinearly, so the difference can still hold an interaction with that common reduction: it is described
        # as a difference between arms, never as an effect with the stress removed.
        orange = 'Orange: difference between the full and clean arms at the same ES reduction (ES10/20/30 stress in both arms).'
        blue = 'Blue: clean arm, with the same ES reduction and fisheries inputs as the full scenario and without the added climate shocks.'
    else:
        orange = 'Orange: climate-mediated land-use effect for ordinary NGFS scenarios; climate-mediated land-use effect plus additional terrestrial stress for ES10/20/30.'
        blue = 'Blue: terrestrial reference without the added climate shocks or terrestrial stress, plus fisheries inputs identical to the corresponding full scenario.'
    fig.text(.065, .075, orange, fontsize=10, color='#444444')
    fig.text(.065, .042, blue, fontsize=10, color='#444444')
    stamp(fig, written)
    for ext in ['png', 'pdf']:
        path = os.path.join(output_dir, 'figure_2.' + ext)
        fig.savefig(path, dpi=200)
        written.append(path)
    plt.close(fig)


def figure_3(g, groups, output_dir, written):
    """The regional_income block of reproduce_manuscript_panels.py, drawn from its saved grouped_gdp.csv."""
    import matplotlib.pyplot as plt
    names = ['Net Zero', 'Below 2°C', 'Low Demand', 'NDCs', 'Delayed Transition', 'Fragmented World', 'Current Policies']
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    fig, axs = plt.subplots(2, 2, figsize=(16, 10))
    for row, (key, palette) in enumerate(PARTITIONS.items()):
        part = g[g.partition == key]
        series = {k: part[(part.group == k)].pivot(index='year', columns='scenario', values='gdp_gap_pct') for k in groups[key]}
        mat = np.array([[series[k].loc[2050, s] for s in ORDINARY] for k in groups[key]])
        lim = max(abs(mat).max(), 1e-8)
        ax = axs[row, 0]
        im = ax.imshow(mat, cmap='RdBu', vmin=-lim, vmax=lim, aspect='auto')
        ax.set_yticks(range(len(groups[key])), ['\n'.join(textwrap.wrap(k, 20)) for k in groups[key]])
        ax.set_xticks(range(7), names, rotation=30, ha='right', fontsize=8)
        for i in range(mat.shape[0]):
            for j in range(7):
                ax.text(j, i, f'{mat[i, j]:+.3f}', ha='center', va='center', fontsize=7, color='white' if abs(mat[i, j]) > .6 * lim else 'black')
        fig.colorbar(im, ax=ax, shrink=.7, label='GDP gap (%)')
        ax.set_title(('A. Geographic group' if row == 0 else 'C. Income group') + ': GDP level gap in 2050')
        ax = axs[row, 1]
        for k in groups[key]:
            v = series[k]['current_policies']
            ax.plot(v.index, v, color=groups[palette][k], label=k)
        finish(ax)
        ax.legend(fontsize=7, ncol=2)
        ax.set_title(('B.' if row == 0 else 'D.') + ' Current Policies over time')
        ax.set_ylabel('Group GDP gap (%)')
    save(fig, output_dir, 'figure_3', 'Regional and income-group GDP effects — ES-only',
         'Document four-panel layout. Group GDP is summed before the baseline ratio; all 50 model regions retained.\n'
         'Saved project group classifications; Bolivia included in Latin America & Caribbean (omitted in saved geographic list).', written)
    plt.close(fig)


def figure_4(g, groups, output_dir, written):
    """The ES20 regional_income_es20 block recovered from the 9 September 2026 analysis log, from grouped_gdp.csv."""
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    fig, axs = plt.subplots(2, 2, figsize=(13, 10))
    stress = 'current_policies-es20'
    for row, (key, palette) in enumerate(PARTITIONS.items()):
        part = g[(g.partition == key) & (g.scenario == stress)]
        gg = {k: part[part.group == k].set_index('year').gdp_gap_pct.sort_index() for k in groups[key]}
        vals = [v[2050] for v in gg.values()]
        ax = axs[row, 0]
        bars = ax.barh(range(len(vals)), vals, color=[groups[palette][k] for k in groups[key]])
        ax.set_yticks(range(len(vals)), ['\n'.join(textwrap.wrap(k, 20)) for k in groups[key]])
        ax.invert_yaxis()
        ax.axvline(0, color='gray', lw=.6)
        ax.bar_label(bars, fmt='%.3f', padding=3, fontsize=8)
        ax.margins(x=.2)
        ax.set_xlabel('GDP gap in 2050 (%)')
        ax.set_title('ES20 — ' + ('geographic groups' if row == 0 else 'income groups'))
        ax = axs[row, 1]
        for k, v in gg.items():
            ax.plot(v.index, v, color=groups[palette][k], label=k)
        finish(ax)
        ax.set_ylabel('Group GDP gap (%)')
        ax.set_title('ES20 over time')
        ax.legend(fontsize=7, ncol=2)
    save(fig, output_dir, 'figure_4', 'ES20 / Stress — regional and income-group GDP effects',
         'Original timber cumulative ±5%; other ES unchanged. Same group definitions and common baseline as ordinary panels.\n'
         'Separate ES20 scales; all 50 model regions retained.', written)
    plt.close(fig)


def item_statuses(inventory):
    """Identity status per item and panels, so a drawn panel and an absent panel of one figure both stay visible."""
    statuses = {}
    for row in inventory:
        key = row['item'] + ' ' + row['panels']
        if statuses.setdefault(key, row['identity_status']) != row['identity_status']:
            raise SystemExit('REFUSING: inventory gives %s two identity statuses' % key)
    return statuses


def run_paper_figures(figure_dir=FIGURE_DIR, output_dir=None, regenerated_gdp_dir=None, provenance='supplied',
                      s3_6_data_dir=None, si_data_dir=None):
    """Check every input, then write the figures of one provenance and manifest.json to output_dir.

    provenance 'supplied' (the bundled tables): main Figures 1-5 and the SI figures. When `regenerated_gdp_dir`
    is given, the seven GDP CSVs are read strictly from that verified target='unstressed_clean_arm' `paper_gdp_tables`
    output directory (never falling back to bundled GDP CSVs), while non-GDP bundled inputs (static artwork,
    region_groups.json, climate/shock/MAgPIE/SEALS tables) remain hash-verified from `figure_dir`.

    provenance 'computed' (this project's results): `regenerated_gdp_dir` is required and must be a
    target='retained_stress_clean_arm' output. COMPUTED_ITEMS are drawn from those tables and the group
    definitions; when `s3_6_data_dir` and/or `si_data_dir` are also provided (verified outputs
    from this project's own runs), si_figure_s3_6 and/or si_figure_s3_1, s3_2, s3_3, s3_5 are drawn too.
    Missing computed inputs remain explicitly in not_generated and never fall back to bundled tables.
    """
    import matplotlib
    matplotlib.use('Agg')

    if provenance not in PROVENANCE_TARGETS:
        raise SystemExit('REFUSING: provenance must be one of %s, got %r' % (sorted(PROVENANCE_TARGETS), provenance))
    if not output_dir:
        raise SystemExit('REFUSING: no output directory given')
    if provenance == 'computed':
        return _run_computed_figures(
            figure_dir, output_dir, regenerated_gdp_dir,
            s3_6_data_dir=s3_6_data_dir, si_data_dir=si_data_dir,
        )

    if _is_inside(output_dir, os.path.join(figure_dir, 'data')):
        raise SystemExit('REFUSING: output_dir must not be inside bundled paper_figures/data/')

    if regenerated_gdp_dir is not None:
        try:
            verified_7, regen_manifest_sha, regen_manifest = verify_regenerated_gdp_dir(regenerated_gdp_dir)
        except (FileNotFoundError, ValueError) as exc:
            raise SystemExit('REFUSING: %s' % exc) from exc
        regenerated_inputs = {'data/' + k: v for k, v in verified_7.items()}
        bundled_inputs = verify_bundled_files(figure_dir, skip_relpaths=REGENERATED_GDP_RELPATHS)
        input_mode = 'regenerated_gdp_plus_bundled_non_gdp'
    else:
        regenerated_inputs, regen_manifest_sha, regen_manifest = {}, None, None
        bundled_inputs = verify_bundled_files(figure_dir)
        input_mode = 'bundled'

    renderer_id = _renderer_identity(figure_dir)
    reused = _check_existing_figure_output(
        output_dir, input_mode, regenerated_inputs, bundled_inputs, regen_manifest_sha, renderer_id
    )
    if reused is not None:
        return reused

    inputs = {**bundled_inputs, **regenerated_inputs}
    with tempfile.TemporaryDirectory() as tmp_overlay:
        if regenerated_gdp_dir is not None:
            # Explicit verified file copies in owned temp directory (no symlinks; Windows-portable).
            active_dir = os.path.join(tmp_overlay, 'paper_figures')
            os.makedirs(os.path.join(active_dir, 'data'), exist_ok=True)
            shutil.copytree(os.path.join(figure_dir, 'static'), os.path.join(active_dir, 'static'))
            shutil.copy2(
                os.path.join(figure_dir, 'figure_inventory.csv'),
                os.path.join(active_dir, 'figure_inventory.csv'),
            )
            for name in os.listdir(os.path.join(figure_dir, 'data')):
                if name in REGENERATED_GDP_FILES:
                    continue
                shutil.copy2(
                    os.path.join(figure_dir, 'data', name),
                    os.path.join(active_dir, 'data', name),
                )
            for fname in REGENERATED_GDP_FILES:
                shutil.copy2(
                    os.path.join(regenerated_gdp_dir, fname),
                    os.path.join(active_dir, 'data', fname),
                )
        else:
            active_dir = figure_dir

        d = load_figure2(active_dir)
        g, groups = load_groups(active_dir)
        crosscheck = check_crosscheck(d, active_dir)
        stated = check_stated_values(d, g)
        os.makedirs(output_dir, exist_ok=True)
        written = []
        figure_2(d, output_dir, written)
        figure_3(g, groups, output_dir, written)
        figure_4(g, groups, output_dir, written)
        import ngfs_pnas_si_figures
        si_checks = ngfs_pnas_si_figures.draw_si(active_dir, output_dir, d, written)
        for item, name in (('figure_1', 'figure1_conceptual.png'), ('figure_5', 'figure5_conceptual.png')):
            path = os.path.join(output_dir, item + '.png')
            shutil.copyfile(os.path.join(active_dir, 'static', name), path)
            written.append(path)

    inventory = read_inventory(figure_dir)
    manifest = {
        'target': 'unstressed_clean_arm figures, supplied (manuscript_20261104q.docx main Figures 1-5, si_20261104q.docx Figures S.3.1-S.4.5); supplied tables, not retained_stress_clean_arm',
        'provenance': 'supplied',
        'input_mode': input_mode,
        'renderer_identity': renderer_id,
        'regenerated_gdp_dir': os.path.abspath(str(regenerated_gdp_dir)) if regenerated_gdp_dir is not None else None,
        'regenerated_gdp_manifest_sha256': regen_manifest_sha,
        'regenerated_gdp_origin': regen_manifest.get('origin') if regen_manifest else None,
        'regenerated_inputs': regenerated_inputs,
        'bundled_inputs': bundled_inputs,
        'inputs': inputs,
        'outputs': {os.path.basename(p): sha256(p) for p in written},
        'items': item_statuses(inventory),
        'not_generated': sorted({row['item'] + ' ' + row['panels'] for row in inventory if row['kind'] in ('spatial_pending', 'text', 'not_in_paper_image')}),
        'checks': {'crosscheck_world_gdp_20261020': crosscheck, 'manuscript_stated_values': stated, 'si_table_consistency': si_checks},
        'versions': {'python': sys.version.split()[0], 'numpy': np.__version__, 'pandas': pd.__version__, 'matplotlib': matplotlib.__version__},
    }
    with open(os.path.join(output_dir, 'manifest.json'), 'w', encoding='utf-8') as handle:
        json.dump(manifest, handle, indent=1, default=str)
    return manifest


def _run_computed_figures(figure_dir, output_dir, regenerated_gdp_dir, s3_6_data_dir=None, si_data_dir=None):
    """The computed source: COMPUTED_ITEMS plus S.3.1-S.3.3/S.3.5/S.3.6 when verified, nothing bundled but the groups."""
    import matplotlib
    import ngfs_pnas_si_figures
    if regenerated_gdp_dir is None:
        raise SystemExit('REFUSING: computed figures need this project\'s paper_gdp_tables output; the supplied tables hold '
                         'another specification and never stand in for computed results')
    if _is_inside(output_dir, os.path.join(figure_dir, 'data')):
        raise SystemExit('REFUSING: output_dir must not be inside bundled paper_figures/data/')
    try:
        verified_7, regen_manifest_sha, regen_manifest = verify_regenerated_gdp_dir(regenerated_gdp_dir, PROVENANCE_TARGETS['computed'])
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit('REFUSING: %s' % exc) from exc

    s3_6_inputs, s3_6_manifest_sha = {}, None
    si_data_inputs, si_data_manifest_sha = {}, None
    expected_items = list(COMPUTED_ITEMS)
    if si_data_dir is not None:
        try:
            verified_si, si_data_manifest_sha, _ = ngfs_pnas_si_figures.verify_si_data_dir(si_data_dir)
        except (FileNotFoundError, ValueError) as exc:
            raise SystemExit('REFUSING: %s' % exc) from exc
        si_data_inputs = {'data/' + k: v for k, v in verified_si.items()}
        expected_items.extend(ngfs_pnas_si_figures.SI_DATA_ITEMS)
    if s3_6_data_dir is not None:
        try:
            verified_s3_6, s3_6_manifest_sha, _ = ngfs_pnas_si_figures.verify_s3_6_data_dir(s3_6_data_dir)
        except (FileNotFoundError, ValueError) as exc:
            raise SystemExit('REFUSING: %s' % exc) from exc
        s3_6_inputs = {'s3_6/' + k: v for k, v in verified_s3_6.items()}
        expected_items.append('si_figure_s3_6')

    groups_rel = 'data/region_groups.json'
    groups_sha = sha256(os.path.join(figure_dir, groups_rel))
    locked = {row['file']: row['sha256'] for row in read_inventory(figure_dir) if row['file'] == groups_rel}
    if locked.get(groups_rel) != groups_sha:
        raise SystemExit('REFUSING: %s differs from its inventory sha256' % groups_rel)
    regenerated_inputs = {**{'data/' + k: v for k, v in verified_7.items()}, **si_data_inputs, **s3_6_inputs}
    inputs = {**regenerated_inputs, groups_rel: groups_sha}
    renderer_id = _renderer_identity(figure_dir)
    reused = _check_existing_figure_output(output_dir, 'computed', regenerated_inputs, {groups_rel: groups_sha},
                                           regen_manifest_sha, renderer_id,
                                           expected={item + ext for item in expected_items for ext in ('.png', '.pdf')})
    if reused is not None:
        return reused
    with tempfile.TemporaryDirectory() as tmp_overlay:
        active_dir = os.path.join(tmp_overlay, 'paper_figures')
        os.makedirs(os.path.join(active_dir, 'data'))
        shutil.copy2(os.path.join(figure_dir, groups_rel), os.path.join(active_dir, groups_rel))
        for fname in REGENERATED_GDP_FILES:
            shutil.copy2(os.path.join(regenerated_gdp_dir, fname), os.path.join(active_dir, 'data', fname))
        if si_data_dir is not None:
            for fname in ngfs_pnas_si_figures.SI_DATA_FILES:
                shutil.copy2(os.path.join(si_data_dir, fname), os.path.join(active_dir, 'data', fname))
        d = load_figure2(active_dir)
        g, groups = load_groups(active_dir)
        crosscheck = check_crosscheck(d, active_dir)
        os.makedirs(output_dir, exist_ok=True)
        written = Written('computed')
        figure_2(d, output_dir, written)
        figure_3(g, groups, output_dir, written)
        figure_4(g, groups, output_dir, written)
        si_checks = ngfs_pnas_si_figures.draw_si_computed(
            active_dir, output_dir, d, written,
            s3_6_data_dir=s3_6_data_dir, include_si_data=(si_data_dir is not None),
        )
    drawn = sorted({os.path.basename(p).split('.')[0] for p in written})
    if drawn != sorted(expected_items):
        raise SystemExit('REFUSING: computed figures drew %s, not %s' % (drawn, sorted(expected_items)))
    inventory = read_inventory(figure_dir)
    manifest = {
        'target': 'retained_stress_clean_arm figures, computed by this project',
        'provenance': 'computed',
        'input_mode': 'computed',
        'renderer_identity': renderer_id,
        'regenerated_gdp_dir': os.path.abspath(str(regenerated_gdp_dir)),
        'regenerated_gdp_manifest_sha256': regen_manifest_sha,
        'regenerated_gdp_origin': regen_manifest.get('origin'),
        'si_data_dir': os.path.abspath(str(si_data_dir)) if si_data_dir is not None else None,
        'si_data_manifest_sha256': si_data_manifest_sha,
        's3_6_data_dir': os.path.abspath(str(s3_6_data_dir)) if s3_6_data_dir is not None else None,
        's3_6_data_manifest_sha256': s3_6_manifest_sha,
        'regenerated_inputs': regenerated_inputs,
        'bundled_inputs': {groups_rel: groups_sha},
        'inputs': inputs,
        'outputs': {os.path.basename(p): sha256(p) for p in written},
        'items': sorted(expected_items),
        'not_generated': sorted({row['item'] for row in inventory if row['item'].startswith(('figure_', 'si_figure_'))} - set(expected_items)),
        'checks': {'crosscheck_world_series_equals_figure_2': crosscheck, 'manuscript_stated_values': 'not applied: computed results are not compared with the manuscript, which reports the supplied specification',
                   'si_table_consistency': si_checks},
        'versions': {'python': sys.version.split()[0], 'numpy': np.__version__, 'pandas': pd.__version__, 'matplotlib': matplotlib.__version__},
    }
    with open(os.path.join(output_dir, 'manifest.json'), 'w', encoding='utf-8') as handle:
        json.dump(manifest, handle, indent=1, default=str)
    return manifest


def render_current_policies_gdp_png(t):
    """PNG bytes: world GDP of both Current Policies ES arms against the baseline, from the trajectory table.

    Not a paper figure. Nothing is written here: ngfs_pnas_gdp_tables.current_policies_gdp binds these bytes into
    its manifest with the tables, so an existing PNG is reused only when it matches exactly.
    """
    import io
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.plot(t.year, t.just_es_pct, label='just_es (ES on its own land maps)')
    ax.plot(t.year, t.just_es_clean_pct, label='just_es_clean (ES on no-climate land maps)')
    ax.axhline(0, color='0.6', lw=0.8)
    ax.set_title("Current Policies only (not the paper's figure): world GDP vs baseline (%)", fontsize=9)
    ax.set_xlabel('year')
    ax.legend(fontsize=7)
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format='png', dpi=150, metadata={'Software': None})
    plt.close(fig)
    return buffer.getvalue()
