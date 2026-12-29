# Assumptions and sensitivity

This page states the assumptions a reviewer needs to judge the results: what the shocks are, how they enter the
economic model, which parameters actually change during a run, and which sensitivity questions remain open. It does
not report sensitivity results. No structural sensitivity experiment described here has been run for this release.

Two specifications appear below. The **current specification** is the one this code computes, set in
`run_ngfs_pnas.py` and `input_template/`. The **submitted specification** is the one behind the archived supplied
tables and the manuscript as submitted; it is named only where it differs. Statements about model behaviour cite the
function or setting that establishes them. Choices that remain scientifically open, and questions that have not been
tested, are said to be so in the text.

## Model, timing and units

The economic model is GTAP-AEZ (`gtapv7-aez-rd`, aggregation `v12-s26-r50`: 26 sectors, 50 regions), solved
recursively. 2023 is the base year (`key_base_year` in `input_template/ngfs_pnas_scenarios.csv`), and each year from
2024 to 2050 starts from the previous year's updated database.

Shocks are percentage changes, and their reference differs by service. Carbon and timber are measured against the
scenario's own 2023 level, pollination against the baseline's retained value over a 2023 denominator, erosion as the
change of a damage level from its 2023 value, and fisheries come from a table keyed on the RCP (see "Service measures
and their limits"). Pollination values are in 2023 US dollars (`pollination_zone_sector_dollar_year`), from 2020
production and 2017 to 2021 prices.

Scenario runs use the pathway closure of the policy CMF family, as `input_template/cmf/policy_noclimate.cmf` shows:
labour productivity `afelabreg` is taken from the baseline, and GDP is free to deviate. The baseline itself was solved
with a different closure that targets income per head, and at the same RCP it differed from a pathway run by far more
than the pathway signal. For that reason the baseline is not the no-climate reference. In the current specification
that reference is the `noclimate` row: the pathway closure with the climate `afeall` block removed, downscaled and
run through the ES models like any pathway.

## Shocks and how they enter

| Channel | GTAP variable | Measure |
|---|---|---|
| Labour productivity (climate) | `afeall` on labour | supplied climate table |
| Crop yield (climate) | `afeall` on land, scaled | supplied climate table |
| Erosion | `afeall` on land, scaled | `damage_area_8pct_v1` |
| Pollination | `aoall`, five sectors (`V_F`, `OSD`, `OCR`, `PFB`, `GRO`) | `retained_value_v1` |
| Timber | `aoall`, forestry | `aboveground_carbon_summed_v1` |
| Fisheries | `aoall` | CWoN table, keyed on the scenario's RCP |
| Terrestrial carbon | not fed to GTAP | valued at the social cost of carbon |

Yield-type land shocks (climate crop yield and erosion) are scaled by the inverse of land's share of primary-factor
payments (`p.land_share_basis = 'primary_factor'`), so that they act on output rather than only on land. The share is
taken from the base year and held fixed, floored at 0.05 (`p.land_share_floor`), and the scaled level is bounded to
[-50 %, +100 %] (`p.land_shock_cap`). Crops aggregate to sectors by harvested area. Primary-factor payments are the chosen
basis; total-cost payments (`'total_cost'`) are a supported alternative whose effect on these results has not been
measured. The scaling is a first-order approximation with no CES calibration.

`afeall` is fed as year-on-year factors (`afeall_feed_mode = 'annual_relative_factor'`), because each year chains
from the previous solution: `c(t) = 100 * ((1 + g(t)/100) / (1 + g(t-1)/100) - 1)` for a cumulative level `g` that is
zero in 2023.

## Service measures and their limits

**Erosion.** A cell is severely eroding when soil loss exceeds 11 t/ha/yr; a cell at exactly 11 is not severe
(`erosion_damage.summarize_damage_areas`). The zone's productivity level is
`-100 * 0.08 * severe_crop_ha / valid_crop_ha` (`erosion_damage.productivity_level`), and the shock is the change of
that level from its 2023 value. The 8 % is a productivity level on the severely eroding share of cropland. It is not
a loss per tonne of soil and not a decrement repeated each year, so the level changes only as the severely eroding
area changes. The model has no established mechanism for damage accumulating over time. The 8 % and the 11 t/ha/yr
threshold are single values transferred from the literature and applied to every region and crop; neither has been
tested for sensitivity.

**Pollination.** The value retained when each year's map is paired with the 2023 map is compared with the
baseline's, over the unpaired 2023 value. The `aoall` shock divides the dollar change, allocated by pollinator-
dependent value, by each sector's full baseline crop output
(`gtap_invest_functions.pollination_retained_output_share`). The denominator is therefore whole-sector output, not
pollinator-dependent output.

**Timber.** Forestry productivity is proxied by the change in living aboveground forest biomass carbon on each
scenario's own forest, as a ratio of summed quantities. This is a proxy for forestry productivity, not a measured
timber yield.

**Fisheries.** Fisheries shocks are not map-based and follow the scenario's RCP.

## ES stress cases (ES10, ES20, ES30)

`input_template/ngfs_pnas_es_stress_specs.csv` cuts provision of `current_policies` to 90 %, 80 % and 70 % retained
from 2030. Ratio services are cut as `f(100 + g) - 100`, and erosion is cut physically.

- **Current specification.** The cuts are applied in both ES passes. In `just_es_clean` the map-based services
  (carbon, pollination, erosion, timber) read the no-climate maps with the same cut (`clean_label`, for example
  `noclimate-es20`). Full minus clean therefore measures the land-mediated difference under the same stress.
- **Submitted specification.** The clean arm read unstressed no-climate terrestrial inputs, while fisheries kept the
  scenario's stress. There, full minus clean for ES10/20/30 also contained the imposed terrestrial stress.

Comparisons between the two specifications must keep this distinction. In both, "clean" refers to the terrestrial
maps only: fisheries keeps the scenario's own RCP shock in both arms, so not every climate influence is removed.
ES10/20/30 are stress cases on ES provision. They are not structural parameter sensitivity and do not substitute for
it.

## Treatments of particular regions and sectors

The cumulative timber shock (`TMBR`) is bounded to [-5 %, +5 %] (`timber_cumulative_bounds`), applied year by year
after the shock is built (`cap_cumulative_shocks`).

ES shocks for Bangladesh are set to zero in both ES passes (`es_shock_zero_regions = [bgd]`), and automatic exclusion
of further regions with singular shocks is switched off (`allow_singular_shock_exclusions = False`). The scientific
reason for the Bangladesh exclusion is not documented in this repository.

## Economic and physical land

GTAP's land-cover change (`LCOV`) is handed to SEALS for downscaling (`extract_lcov_for_seals`). Where a solved year's
updated database carries a negative land-cover cell, `gtappy_file_io.repair_negative_landcover` raises it to a floor
of 0.01 and takes the deficit from the largest cover in the same subtotal (productive or unmanaged), or proportionally
from that subtotal's positive covers when the largest one cannot supply it alone. Each AEZ-region's productive and
unmanaged subtotals are therefore unchanged, to a relative 1e-6, and the repair refuses when a subtotal cannot absorb
its deficit. Every repair is recorded in `repaired_landcover.csv` beside the scenario's solves.

The repaired database replaces the solved one, and the next year solves from it, so a repair carries into every later
year of that chain; a repair in the baseline chain also invalidates the dependent scenario years from that year
(`_repair_and_invalidate_contaminated_years` in `gtap_invest_tasks`). A year with a cell below -1e7 is not accepted as
repaired: it is re-solved through the escalation ladder. The floor is in the native units of the `LCOV` header. The
model source labels land cover as hectares without stating a scale, so the floor is not converted to hectares here.

The repair is a numerical safeguard, not a model of land conversion: the donor is chosen by size within its subtotal,
not by any physical process, and the floor is not a measured quantity. Where a negative cell is large relative to its
AEZ-region's land, the repaired cover split carries no physical meaning; the run logs such cells. Conserved subtotals,
agreement between repeated or refined runs, and the replication's accounting checks show that the computation is
consistent and reproducible. They do not show that the repaired cover splits, or the SEALS maps built from them, are
physically valid. In one 2024 test with finer solver steps the negative cells remained, so that case gave no sign that
they are a step-size artefact.

This replication keeps this land specification, unchanged, so that its results stay comparable with the original
code's. A physically constrained land accounting (for example, non-negative covers with reported unmet demand, or
revised land equations or base data) is a separate scientific revision and is not part of this replication.

The land-supply ceiling is a supplied input (`MAXLAND.har`, header `MAXL`); its unit consistency with the land-cover
data has not been re-verified for this page.

## Elasticities: what actually changes during a run

The yield-response block of the model source (`gtapv7-aez-rd.tab`, "Calibration of yield response") replaces stored
substitution elasticities at each solve's initialisation.

For land-using activities with the `YDON` switch on and a positive land cost share `θ = land cost / total cost`, the
effective `ESUBVA = YDRS × YDET × θ / (1 − θ)`. `ESUBT` is then set equal to that `ESUBVA` wherever `YDON` is on,
including cells where `θ` is zero and the stored `ESUBVA` is kept.

In the supplied parameter file, `YDET = 0.25` and `YDRS = 1`, and `YDON` is on for the eight crop sectors in all 50
regions (400 cells). In the audited historical annual inputs, 375 of those cells had a positive land payment and were
recalibrated; the other 25 kept their stored `ESBV`. `ESBT` was replaced in all 400 cells by the effective `ESUBVA`
(for the 25, the stored `ESBV`). These counts describe the audited historical inputs, not a check of this release's
run, where they follow from the same formula and that run's databases.

Because each year starts from the previous year's database, `θ`, and so the effective `ESUBVA` and `ESUBT`, are
recalculated every year and differ between scenarios. What is held fixed is a yield-response target, not a
substitution elasticity, and the realised yield response is still a general-equilibrium outcome rather than exactly
0.25. Whether the recursive model should recalibrate in each year and scenario, calibrate once from 2023, or share a
common baseline path is not settled. A blanket statement that substitution and transformation elasticities are one
third of standard GTAP values does not describe this behaviour and is not supported by the source.

Headers stored in the parameter file but not read by the model source (`ETFA`, `ETPC`, `ETCR`) do not affect results,
so varying them tests nothing. The broad land transformation `ETRAEL1` defaults to −0.2 and can be overridden by an
optional `ETL1` header, which the supplied parameter file does not contain. `ETRAEL2` is fixed at −0.5 in source.
Trade elasticities are read from `ESBD` and `ESBM`, and investment-return flexibility from `RFLX`.

## Sensitivity questions

None of the cases below has been run. Each row is a design, not a result.

| Question | Effective parameter or path | Existing evidence | Remaining work |
|---|---|---|---|
| Does the yield-response target drive the results? | `YDET` (changes effective `ESUBVA` and `ESUBT` together) | Formula and its annual recalculation, from source | Proposed: low and high `YDET` with `YDON`, `YDRS` unchanged; baseline productivity re-calibrated per variant |
| Does annual, scenario-specific recalibration matter? | Effective `ESUBVA`/`ESUBT` path | Scenario differences in the effective values are reconstructable from the databases | Choose the intended invariant first; then a controlled comparison (calibrate once, or a common baseline path). Switching `YDON` off is not that experiment |
| Trade substitution | `ESBD`, `ESBM`, scaled together cellwise | None for this release | Proposed: lower and higher multiples, reporting the resulting arrays |
| Land allocation | Optional `ETL1` for `ETRAEL1` | Source shows the optional read | Proposed only after verifying the header is read; a full test also needs land demand and maps to respond |
| Capital accumulation | `RFLX` | None | Proposed: targeted lower and higher values, with a closure check |
| Land-shock share basis | `p.land_share_basis` | Both bases implemented | Proposed: total-cost against primary-factor |
| Erosion damage | 0.08 coefficient, 11 t/ha/yr threshold | Coefficient: optional caller setting; threshold fixed in library code | Proposed: two coefficient cases around 0.08 (see below) |
| ES provision stress | ES10/20/30 retained shares | Scenario stress cases | Already a stress case; not a parameter sensitivity |

The erosion coefficient is the narrowest of these cases. The 0.08 is the default of an optional caller setting,
`p.erosion_damage_alpha`, which a variant sets on `p` before `run_project`, in a project of its own
(`create_project(project_name=...)`). The erosion task records it in its signature and labels a non-default table, so
the export and the resume check refuse a mismatch. For fixed severe and valid cropland areas, the unscaled damage
level is linear in the coefficient; that says nothing about how the scaled, annually converted shocks or GDP respond,
which are model outcomes. A coefficient case needs the erosion levels, their export and caps, the combined and annual
shocks, both ES chains, and the extracted results recomputed. Inputs that the coefficient does not touch (the other
services, the maps, the baseline and the climate pass) can be reused once verified unchanged.

The other cases are larger. A different `YDET` changes the model's calibration, so the baseline, the climate pass,
the maps and every ES pass need recomputing. The land-share basis changes the scaled climate crop-yield and erosion
shocks, so the climate pass, the maps, the services and the ES passes need recomputing; whether the baseline solve
changes as well depends on its inputs, which have not been traced for this case. `ESBD`/`ESBM` and `RFLX` enter
every solve.

Any variant needs the same acceptance checks before interpretation: a parameter difference manifest, unchanged
non-target inputs, evidence that the changed header is read, solver and land-cover checks, a common baseline within
each comparison, and numerical precision sufficient for any regional sign claimed.
