# Paper 2 Evaluation Protocol

**Project:** QueleaGuard
**Status:** Version 1.0, frozen when committed
**Document date:** 2026-12-31 (the Git commit timestamp is the verifiable record)
**Prepared by:** Project owner
**Relates to:** `docs/paper2_evaluation_f0_prespecification.md` (Section 9), decision log Entries 015-017 and 027-031, `docs/research_protocol.md` (model family M0-M4), `docs/research_protocol_v2.md`

## 0. What was known when this was written

This protocol is not blind to the data. The five-fold baseline results, the audit and the F0 counts had been seen. No model had been fitted under leave-one-presence-cell-out.

## 1. Data and target

- Dataset: `data/processed/modelling_dataset_final.csv`, blob `60e1fd7654bc20322fdc2c00c32a2ef95d117a87` (266 records, 133 presence, 133 background).
- Fold file: `reports/p2_eval/F0_20261230T110035Z_366995f/selected_fold_assignment.csv`, blob `8dd8b7af9b61213703cac8a5ea8e152f66e3008d`.
- Target: recorded occurrence against target-group background. Not occupancy, abundance, infestation or damage.

## 2. Evaluation designs

**Primary (P).** The F0 design unchanged: 20 leave-one-presence-cell-out folds at 0 km, predictions pooled. It tests 133 presences and 15 background records from 8 cells. The other 118 background records are only ever trained on.

**Secondary (EXT).** Added after F0 because P tests so few background records. Each background-only cell joins the fold of the presence cell holding the record nearest to any of its records (great-circle distance; ties to the lowest fold index). Cells stay indivisible, and all 266 records are tested exactly once. The EXT fold file is generated and committed before any model is fitted.

P is the basis for all verdicts. EXT is reported beside it, and any disagreement is stated.

**Buffer sensitivity.** P at 2, 5, 10 and 20 km: training excludes records within that distance of any test record. Units with buffer cost above 0.30 are flagged. A fold with fewer than 10 training records in either class is skipped and reported.

## 3. Predictors and models

| Group | Columns |
|---|---|
| S (spatial) | `latitude`, `longitude` |
| E (environment) | `rainfall_30d`, `temp_mean_7d`, `dewpoint_mean_7d`, `wind_mean_7d`, `ndvi_nearest_composite`, `elevation_m`, `slope_deg`, `dist_to_water_m` |
| R (rice) | `rice_pct_1000m`, `dist_to_nearest_rice_m` |
| T (season) | indicator columns for `season`, first category dropped |

Nested family: M0 = S; M1 = S+E; M2 = S+R; M3 = S+E+R; M4 = S+E+R+T.

Three algorithms, each fitted to all five models with fixed settings (scikit-learn, `random_state=42`):

- Logistic regression (LR): L2 penalty, `C=1.0`, `max_iter=1000`; numeric predictors standardised on the training fold only.
- Random forest (RF): 500 trees, `max_features="sqrt"`, `min_samples_leaf=5`.
- Gradient boosting (GB): `GradientBoostingClassifier`, 200 trees, `learning_rate=0.05`, `max_depth=2`.

There is no hyperparameter search and no class weighting: the data are too few for nested tuning. This departs from the nested cross-validation planned in research protocol v2.

## 4. Metrics

**Primary metric: cell-weighted pooled ROC-AUC.** Each presence record has weight 1 divided by the number of presence records in its cell, so every presence cell counts equally. Each background record has weight 1.

Secondary: unweighted pooled ROC-AUC; cell-weighted ROC-AUC without `cell_0080` and `cell_0156`; precision, recall and F1 at 0.5; mean per-cell presence recall; per-fold composition and predictions.

Pooled scores come from 20 separately fitted models and are not strictly comparable. Precision and F1 depend on the test class ratio and are not prevalence estimates.

## 5. Uncertainty

Cluster bootstrap by grid cell, 2,000 replicates, seed 42, 95% percentile intervals. Cells containing test presences and cells containing only test background are resampled separately, with all their records. Model differences use the same resamples. Predictions are held fixed (no refitting), so intervals understate the total uncertainty.

## 6. Decision rules

**Predictability (L1-RQ4).** LR M1 discriminates better than chance only if the lower bound of its primary-metric interval exceeds 0.5.

**Rice (primary question).** The confirmatory comparisons are LR M3 against M1 and LR M3 against M2. For each:

- **Improved:** the difference is at least 0.05 and its interval lies above 0.
- **Not improved:** the interval's upper bound is below 0.05.
- **Inconclusive:** anything else.

The 0.05 margin is an operational choice, not a statistical standard. All other comparisons, including every RF and GB result, are exploratory and carry no verdict. No model is declared best on the basis of these scores.

## 7. Pre-specified sensitivity analyses

1. **Naive random cross-validation (L1-RQ6):** stratified 10-fold, seeds 1-20, M1 with all three algorithms; report the mean and range of the same metrics and the difference from P and EXT.
2. **Exact repeats:** in training, weight each record by 1 divided by the number of records sharing its coordinate, date and class.
3. **Rice radius:** M3 with `rice_pct_500m` and with `rice_pct_2000m` in place of `rice_pct_1000m`.
4. **Recent records:** all five LR models refitted and evaluated on 2020-2026 only (100 presences in 15 cells, 65 background, of which 11 are tested under P). Research protocol v2 proposed this restriction for rice models. Entry 017 later accepted the 2023 rice map for all records, so the full dataset is primary.

## 8. Variable importance

Computed within cross-validation for M4 with all three algorithms. Predictors are permuted in groups to limit the effect of correlation: spatial; weather (rainfall, temperature, dewpoint, wind); vegetation; terrain (elevation, slope); water; rice; season. Each held-out record's group values are replaced with those of a record drawn by permuting the pooled test set, and the fold's model is re-applied. Report the mean and range of the drop in the primary metric over 50 permutations (seed 42). This describes the models, not ecological causation.

## 9. Reporting and execution

All models, algorithms and sensitivity analyses are reported, whatever the result. The runner is committed before it is run, writes to a new directory, and records HEAD, input blobs, library versions and a manifest. A change after results are seen is logged as an amendment, and the original result is kept.

## 10. Limitations

At 0 km, neighbouring cells remain in training, so results can be optimistic about spatially separate areas. P rests on 15 background records, so intervals are expected to be wide and verdicts may be inconclusive. Two cells hold 87 of 133 presences. All folds lie in one landscape and share years, so nothing here supports transfer or forecasting.

## Amendment 1 (version 1.1): class balance within training folds

**Made:** 2026-12-31, after the runner was tested on random predictors and before any model was fitted on the real predictors.

**Problem:** holding out a cell changes the presence share of the training set, so held-out presences from presence-rich cells receive systematically lower scores. With noise predictors and the real labels and cells, mean unweighted pooled AUC for logistic regression was 0.36 under P and 0.28 under EXT instead of about 0.5.

**Change:** every training fit, in all designs and sensitivity analyses, weights records so that the two classes have equal total weight. With exact-repeat weighting, balancing is applied after it. This replaces "no class weighting" in Section 3. Nothing else changes.

**Effect on noise predictors:** mean cell-weighted AUC was 0.49 (P) and 0.49 (EXT) for logistic regression (100 draws) and 0.49 and 0.51 for random forest (5 draws, 50 trees). Unweighted AUC was 0.49 and 0.48 for logistic regression and 0.44 and 0.43 for random forest. A downward bias therefore remains for tree models, mainly in unweighted AUC.
