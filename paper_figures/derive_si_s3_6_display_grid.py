"""Derive the display grid that SI Figure S.3.6 draws, from the two climate-only SEALS 2050 maps.

Why: the published map shows a nearest-neighbour display sample of two 263 MB, 300 m rasters. Bundling
that sample (a few MB) lets the figure renderer redraw the figure without the rasters. This is the
displayed picture only, not 300 m scientific output and not an area estimator.

The sampling is that of the archived manuscript script make_land_contrast_layout.py (panel(), calling
contrast() of make_land_contrast_manuscript.py): a rasterio read of each window decimated to the
display shape (nearest neighbour), then classes where the two maps differ. Panel bounds are the ones its
window selection recorded (output/main_figure5b_cp_vs_nz_roomy_rerun_manifest.json).

Run once, by hand, where the rasters exist. Not called by the figure renderer. Usage:
    python paper_figures/derive_si_s3_6_display_grid.py <land_maps_rerun directory> [--output-dir <dir>]

Writes outside the Git repo to ../output/si_s3_6_display_grid/ by default and refuses writing
inside tracked paper_figures/data/.
"""
import argparse
import csv
import hashlib
import os
import sys

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.windows import from_bounds

BUNDLED_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
DEFAULT_OUTPUT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    'output',
    'si_s3_6_display_grid',
)

SCENARIO = 'lulc_esa_seals7_ssp2_rcp70_magpie_current_policies_2050.tif'  # colours come from this
OTHER = 'lulc_esa_seals7_ssp2_rcp26_magpie_net_zero_2050.tif'
EXPECTED_SHA256 = {SCENARIO: 'd6b1a9bff196d7d5359a068ebe5101e4a9b52375defaab188d026058bd4a4ceb',
                   OTHER: '64a9b20ea7fbfe99adf36d4a96b2406fbd75e11b19bdd4f2117e243d8ea163fd'}
TERRESTRIAL = (1, 2, 3, 4, 5, 7)
# (panel, bounds west south east north, display width); heights follow the layout script's rule
PANELS = [('overview', (-180, -60, 180, 85), 4320),
          ('Brazil region', (-58.0, -29.5, -46.0, -18.5), 1600),
          ('Central & East Africa', (18.75, -6.0, 30.75, 5.0), 1600),
          ('Indonesia & Malaysia', (99.75, -7.75, 111.75, 3.25), 1600)]
# displayed code: 0 water or missing, 1 same class, 2-7 the Current Policies class where the maps differ
POSITIONS = [(1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (7, 7)]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 24), b''):
            digest.update(block)
    return digest.hexdigest()


def displayed(scen_path, other_path, bounds, width):
    west, south, east, north = bounds
    height = max(1, round(width * (north - south) / (east - west)))
    wgs84 = CRS.from_epsg(4326)
    with rasterio.open(scen_path) as s, rasterio.open(other_path) as o:
        if s.transform != o.transform or s.shape != o.shape or s.crs != o.crs:
            sys.exit('grids differ')
        if s.crs is None or not s.crs.is_geographic or s.crs != wgs84:
            sys.exit('REFUSING: SEALS maps must use geographic WGS84 (EPSG:4326) for degree bounds, got %r' % (s.crs,))
        kw = {'window': from_bounds(*bounds, transform=s.transform), 'out_shape': (height, width)}
        a, b, nod = s.read(1, **kw), o.read(1, **kw), s.nodata
    valid = np.isin(a, TERRESTRIAL) & np.isin(b, TERRESTRIAL)
    if nod is not None:
        valid &= (a != nod) & (b != nod)
    data = np.where(valid & (a != b), a, 0)
    out = np.where(valid, 1, 0).astype('uint8')
    for code, position in POSITIONS:
        out[data == code] = position
    return out


def _is_inside(path, root):
    p = os.path.realpath(path)
    r = os.path.realpath(root)
    return p == r or p.startswith(r + os.sep)


def derive_display_grid(scen_path, other_path, output_dir, expected_sha256=None):
    """Sample two 2050 SEALS 300 m GeoTIFFs into si_s3_6_display_grid.npz and si_s3_6_display_panels.csv.

    Refuses overwriting tracked paper_figures/data/, refuses mismatched grids/CRS/transforms, and
    when expected_sha256 is given (the supplied command-line path) refuses any map whose hash differs.
    For computed runs, expected_sha256 is None and the observed source hashes are recorded in the return dict.
    """
    if _is_inside(output_dir, BUNDLED_DATA_DIR):
        sys.exit('REFUSING: output_dir must not overwrite tracked paper_figures/data/: %s' % output_dir)
    for label, path in (('current_policies', scen_path), ('net_zero', other_path)):
        if not os.path.isfile(path):
            sys.exit('REFUSING: missing SEALS 2050 map (%s): %s' % (label, path))
    scen_sha = sha256(scen_path)
    other_sha = sha256(other_path)
    if expected_sha256 is not None:
        for name, obs in ((os.path.basename(scen_path), scen_sha), (os.path.basename(other_path), other_sha)):
            if name in expected_sha256 and obs != expected_sha256[name]:
                sys.exit('REFUSING: %s is not the map the published figure drew' % name)
    os.makedirs(output_dir, exist_ok=True)
    arrays, rows = {}, []
    for c_panel, (name, bounds, width) in enumerate(PANELS, start=1):
        grid = displayed(scen_path, other_path, bounds, width)
        key = 'panel_%d' % c_panel
        arrays[key] = grid
        rows.append({'panel_id': c_panel, 'panel_key': key, 'panel_name': name, 'west': bounds[0], 'south': bounds[1], 'east': bounds[2],
                     'north': bounds[3], 'display_rows': grid.shape[0], 'display_cols': grid.shape[1],
                     'differing_display_cells': int((grid >= 2).sum()), 'terrestrial_display_cells': int((grid >= 1).sum())})
    grid_path = os.path.join(output_dir, 'si_s3_6_display_grid.npz')
    panels_path = os.path.join(output_dir, 'si_s3_6_display_panels.csv')
    np.savez_compressed(grid_path, **arrays)
    with open(panels_path, 'w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return {
        'sources': {
            'current_policies_2050': {'path': os.path.abspath(scen_path), 'sha256': scen_sha},
            'net_zero_2050': {'path': os.path.abspath(other_path), 'sha256': other_sha},
        },
        'outputs': {
            'si_s3_6_display_grid.npz': {'path': grid_path, 'sha256': sha256(grid_path)},
            'si_s3_6_display_panels.csv': {'path': panels_path, 'sha256': sha256(panels_path)},
        },
        'panels': rows,
    }


def main(maps_dir, output_dir=DEFAULT_OUTPUT_DIR):
    paths = {k: os.path.join(maps_dir, k) for k in (SCENARIO, OTHER)}
    result = derive_display_grid(paths[SCENARIO], paths[OTHER], output_dir=output_dir, expected_sha256=EXPECTED_SHA256)
    for row in result['panels']:
        print(row)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Derive SI Figure S.3.6 display grid outside Git.')
    parser.add_argument('maps_dir', help='Directory containing the two SEALS 2050 300 m GeoTIFF maps')
    parser.add_argument('--output-dir', default=DEFAULT_OUTPUT_DIR, help='Output directory (outside paper_figures/data/)')
    args = parser.parse_args()
    main(args.maps_dir, output_dir=args.output_dir)
