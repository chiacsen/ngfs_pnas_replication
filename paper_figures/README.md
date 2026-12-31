# Paper figures

This folder lets anyone redraw the paper's figures from small, checked tables, so a reader can see that each figure follows from those tables without rerunning the models.

`run_paper_figures.py` draws them with `p.paper_data_source = 'supplied'` (no model task runs) into the project's `intermediate/paper_figures/supplied/`, together with `manifest.json`, which records every input and output sha256 and every check made. With `'computed'`, and in the full run `run_ngfs_pnas.py`, the figures are drawn from this project's own results instead, never from these tables.

## Which paper

The figures come from two documents, the files dated 4 November 2026:

- `manuscript_20261104q.docx` (sha256 a6b9cd9b…), which has 5 main figures;
- `si_20261104q.docx` (sha256 85ddae64…), which has 11 SI figures and 4 text tables.

The paper as submitted on 18 November 2026 numbers the SI items differently. Its eleven embedded SI images match
the 4 November images in decoded pixel data (RGB; for S6 the transparency is carried as the PDF's soft mask and
matches too). That is equivalence of the embedded images, not of the figures this repository redraws. Its SI text
changes numbering, citations and editorial references and adds one paragraph on the pollination method; the numeric
results it states are unchanged. The 29
numbers that the main text states for Figures 2 to 4 agree with the submitted main text at their stated precision.
That is a check of stated values, not of whole-figure equivalence for the main figures.

This repository keeps the 4 November item IDs (for example `si_figure_s3_6`) as stable file and function names. The
submitted labels are:

| Item ID (4 November label) | Submitted label |
|---|---|
| `si_figure_s3_1` to `si_figure_s3_6` (S.3.1 to S.3.6) | Figures S1 to S6 |
| `si_figure_s4_1` to `si_figure_s4_5` (S.4.1 to S.4.5) | Figures S7 to S11 |
| `si_table_1_1`, `si_table_1_2`, `si_table_2_1`, `si_table_5_1` (Tables 1.1, 1.2, 2.1, 5.1) | Tables S1, S2, S3, S4 |

The submitted SI describes the same `unstressed_clean_arm` specification as these tables: its reference component
uses terrestrial inputs without climate and without terrestrial stress, while fisheries carries the stress in both
configurations. Submitted Figure S6 also lacks Panel A.

The supplied tables hold the `unstressed_clean_arm` specification:

- timber cumulative cap of ±5%;
- suites `cdx_cap5_orig_20261020` and `cdx_esmag_20261102`;
- an unstressed terrestrial clean arm.

They are not outputs of `run_ngfs_pnas.py`, which computes `retained_stress_clean_arm` (ES stress kept in both arms). Never substitute one for the other.

## What is checked before anything is drawn

1. **Hashes.** Every bundled file must match its sha256 in `figure_inventory.csv`. A missing file or a different hash stops the run.
2. **Figure 2 decomposition.** The two parts must sum to the total for every scenario and year, and 2023 must be zero.
3. **Group table coverage.** The group table must cover every group, scenario and year, with 2023 equal to zero.
4. **Two independently saved world series agree.** Figure 2's world series must equal the 20 October suite's world series exactly. Both hold the same ES20 solve.
5. **Manuscript numbers.** Every number the manuscript text states for Figures 2 to 4 must follow from the plotted values. There are 29 such numbers.
6. **SI tables agree wherever they report the same quantity:**
   - the S.4.4 and S.4.5 global series equals the Figure 2 series;
   - the S.4.3 2050 loss is minus the Figure 2 value;
   - the S.4.3 undiscounted total equals the S.3.4 cumulative sum.
7. **S.4.2 region counts.** The figure must show 19, 12, 11 and 12 regions gaining, out of 50, as stated in its header.

## Each figure

| Figure | How it is made | Source table, generator |
|---|---|---|
| 1 | The manuscript image, copied | No reproducible source: the local `figure1_conceptual.png` has different wording |
| 2 | Drawn | `gdp_decomposition_es10_es20_es30_final.csv`, `plot_decomposition_interpreted_20261104.py` |
| 3 | Drawn | `grouped_gdp.csv` (20 Oct), `reproduce_manuscript_panels.py` regional_income block |
| 4 | Drawn, ES20 only (the manuscript layout) | Same table; ES20 block recovered from the 9 September 2026 analysis log (no saved file) |
| 5 | The manuscript image, copied | No reproducible source: the local `figure8_model_linkage_with_timber.png` has a carbon row the manuscript one lacks |
| S.3.1 | Drawn | Weighted crop and labour input tables, `make_climate_panels_revised.py` |
| S.3.2 | Drawn | `shock_trajectories.csv`, shock_trajectories block |
| S.3.3 | Drawn | Every plotted cell (2050), exported exactly from `selected_shocks.json`, shock_distributions block |
| S.3.4 | Drawn | `cumulative_gdp_losses.csv` and the 20 Oct world series, current_policies_losses block |
| S.3.5 | Drawn | `magpie_native_area_changes.csv`, `compare_magpie.py` plotting block |
| S.3.6 | Drawn (panel B) | Display grid sampled from the two 300 m SEALS maps, `make_land_contrast_layout.py` |
| S.4.1 | Drawn | The Figure 2 table, `plot_decomposition_final.py` (the earlier legend that the SI image shows) |
| S.4.2 | Drawn | `stress_regional_signs_2050.csv`, `plot_stress_comparison.py` |
| S.4.3 to S.4.5 | Drawn | `quick_sensitivity.csv` and `regional_aggregation_timeseries.csv`, `quick_sensitivity.py` |

`figure_inventory.csv` gives the following for each figure:

- the exact source paths and dates;
- the quantity and units;
- the scenarios;
- the identity status.

### Notes on single figures

- **S.3.3.** The figure is a set of boxplots, so it needs every plotted cell, not a summary of them. The 229,950 values are exported in the original order from `selected_shocks.json` (sha256 5929e48b…), gzipped, and read back bit-identical.
- **S.3.5.** The figure is redrawn from the saved table that `compare_magpie.py` produced. The NetCDF aggregation step is not rerun. A second table, `ngfs_direct_land_20261023/ngfs_global_land_change.csv`, holds only GCAM 6.0 and MESSAGEix-GLOBIOM World land cover, with no REMIND-MAgPIE rows, so it cannot be the source of this figure.
- **S.3.6.** This one is a map, so it cannot come from a summary table:
  - `derive_si_s3_6_display_grid.py` samples the two climate-only 2050 SEALS maps once, by hand, where they exist. It uses the same decimated nearest-neighbour reads as the original script. The maps are 263 MB each, and the script refuses any map with a different hash.
  - The result is a 0.7 MB display grid plus a panel table.
  - Drawn from that grid with the current page geometry of `make_land_contrast_layout.py`, the figure is pixel-identical to the archived render of that script (`main_figure5b_cp_vs_nz_roomy_rerun.png`).
  - The manuscript image shows the same maps and windows on an earlier page geometry (larger insets) that was not saved.
  - This is the displayed picture, not 300 m output and not an area estimator.
  - The caption's panel A (GTAP-AEZ land-class change) is not in the manuscript image and is not drawn.
- **S.4.3 table.** The bundled table is the original minus its `source_path` column, which held a local path. Both hashes are in the inventory.
- **Cropping.** The SI images were cropped from the generated pages, so the drawn figures also carry titles and footnotes that the SI images omit.

## Not reproduced

- **Figures 1 and 5.** These are copied images. Their exact sources and the licence of the Earth photograph are unverified.
- **S.3.6 panel A (submitted Figure S6).** It is absent from the manuscript image, in both the 4 November and the submitted SI. A candidate table exists, but its vintage is unverified.
- **SI Tables 1.1, 1.2, 2.1 and 5.1 (submitted Tables S1 to S4).** These are text tables in the SI document, not figures.
- **The upstream tables themselves.** They come from the October and November model runs. The tables are bundled, but the runs that produced them are not reproduced here.
