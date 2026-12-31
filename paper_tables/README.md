# Paper tables

This folder reproduces the tables in the paper and its Supplemental Information (SI), plus calculated summary tables of the numerical claims reported in the main text and SI Section 4, using only the bundled tables in this repository.

`run_paper_tables.py` writes them with `p.paper_data_source = 'supplied'` into the project's `intermediate/paper_tables/supplied/`, as CSV and Markdown, with `manifest.json` recording all input and output SHA256 hashes and validation checks. With `'computed'`, and in the full run `run_ngfs_pnas.py`, the three calculated tables come from this project's own results; the authored tables transcribe the SI text and are written only from the supplied files.

## Scope and specification provenance

The main manuscript (`manuscript_20261104q.docx`, sha256 `a6b9cd9b4d4b032c5958676a653a8d1f86ba5091015bb8bd7f56a2df329716d5`) contains zero tables. The SI (`si_20261104q.docx`, sha256 `85ddae643ad585f74a60c155c248fbe779c85d83d6ea177dc08268f8c4443674`) contains four authored tables (`Table 1.1`, `Table 1.2`, `Table 2.1`, and `Table 5.1`). In the SI as submitted on 18 November 2026 they are Tables S1, S2, S3 and S4. Their cell content is unchanged except that Table S3 drops the inline draft query and Table S4 updates its cross-references, both described below. The rendered titles use the submitted numbering; the item IDs (`si_table_1_1` and so on) keep the 4 November numbering as stable names. Submitted Table S4 updates its cross-references to the new numbering, and `si_table_5_1` carries those updated references; its user prose is unchanged.

The supplied calculated summary tables reflect `unstressed_clean_arm`: ±5% cumulative timber cap, suites `cdx_cap5_orig_20261020` and `cdx_esmag_20261102`, and the unstressed terrestrial clean arm. They are not outputs of `run_ngfs_pnas.py`, which computes `retained_stress_clean_arm` (ES stress retained in both arms).

## Authored tables vs calculated tables

- **Authored tables (`paper_tables/authored/`, rendered as transcribed, not recalculated):**
  - `si_table_1_1` (Scenario configuration): transcribed from SI Table 1.1 (submitted Table S1), with scenario labels and RCP pathways cross-checked against `input_template/ngfs_pnas_scenarios.csv`.
  - `si_table_1_2` (Comparison with Johnson et al. 2023): transcribed from SI Table 1.2 (submitted Table S2). The cited 3.8% mean climate amplification across the seven NGFS scenarios is independently checked against `paper_figures/data/fig2_gdp_decomposition.csv`.
  - `si_table_2_1` (Dependency pathways overview): transcribed from SI Table 2.1 (submitted Table S3). An inline draft query in the 4 November DOCX asking to list the five pollination HAR headers (`PLVF`, `PLOS`, `PLOC`, `PLPF`, `PLGR`) is omitted from the rendered cell and recorded in `table_inventory.csv`; the submitted Table S3 also omits it.
  - `si_table_5_1` (Potential users of the results): transcribed from SI Table 5.1 (submitted Table S4), with its SI cross-references in the submitted numbering.
- **Additional calculated summary tables (not Word tables of the SI; recomputed from `paper_figures/data/`, zero duplicated CSVs):**
  - `calc_table_global_gdp_2050`: 2050 global GDP gaps, reference/additional decomposition, climate-amplification percentage, and 1.4% discounted cumulative losses (from `fig2_gdp_decomposition.csv` and `si_s4_3_quick_sensitivity.csv`).
  - `calc_table_regional_income_2050`: 2050 World Bank regional and income-group GDP gaps across the seven NGFS scenarios (min to max) and ES20 (from `fig3_fig4_grouped_gdp.csv`).
  - `calc_table_si_s4_sensitivities`: SI Section 4 discount-rate sensitivity (0%, 1.4%, 3%, 5%) and 2050 regional-weighting comparison (GDP-weighted, equal-region mean, median region) from `si_s4_3_quick_sensitivity.csv` and `si_s4_4_s4_5_regional_aggregation_timeseries.csv`.
