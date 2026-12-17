# Paper 2 Evaluation Design: Stage F0 Pre-Specification

**Project:** QueleaGuard
**Status:** Pre-specification, version 1.0, frozen when committed
**Document date:** 2026-11-28 (the Git commit timestamp is the verifiable record)
**Prepared by:** Project owner
**Relates to:** `docs/cv_audit_synthesis.md`, `docs/research_protocol_v2.md` (L1-RQ4, L1-RQ6 and the Level 3 model family), decision log Entries 024-029

---

## 1. Purpose

The baseline audit showed that the five-fold spatial cross-validation cannot support claims of generalisation: two cells hold 87 of 133 presences, single sites dominate individual folds, and single training sites reshape other folds' predictions (synthesis ledger L2, L9, L10, L13). The research protocol v2 makes spatial cross-validation mandatory for every Paper 2 model and records the fold design as an open task. Stage F0 decides which site-aware validation design is feasible with 133 presences in 20 grid cells, using counts only, before any model is fitted under it, so that the design cannot be tuned to model results.

## 2. What F0 does not do

F0 fits no model, computes no performance metric, selects no model, and does not reopen the frozen baseline, the dataset or the existing fold file `data/processed/spatial_cv_folds.csv`. It reads the committed modelling dataset and the analysis grid only. It does not fix the primary metric, the improvement threshold, the model families or the bootstrap scheme; those are specified in the Paper 2 evaluation protocol that follows F0 (Section 9).

## 3. Inputs and identity gates

Inputs: `data/processed/modelling_dataset_final.csv` (blob 60e1fd7654bc20322fdc2c00c32a2ef95d117a87), `data/processed/analysis_grid.geojson`, and the audit helper `src/cv_audit_common.py` (blob fe650f301938dd58ee3dc3cb615c2275a5569c4e). The run reuses the audit's write-once conventions: the same identity gates on the dataset, a manifest with HEAD, script blobs and library versions, exclusive file creation, and before and after hashes of protected files. Any gate failure stops the run.

## 4. Candidate designs

All designs treat the analysis grid cell as an indivisible unit: every record of a cell is in the same fold. Distances are great-circle distances between record coordinates (Earth radius 6371.0088 km). A cell's block membership uses the cell centroid computed in EPSG:32736, as in the audit's D4 analysis.

- **CG-K, cell-grouped K-fold** with K in 4, 5, 6, 8. Assignment is deterministic. Presence-bearing cells are sorted by number of presence records (descending, ties by cell identifier) and each is placed in the fold currently holding the fewest presence records (ties: fewest presence cells, then lowest fold index). Cells without presences are then sorted by identifier and placed in the fold holding the fewest background records (ties: lowest fold index). Sensitivity: 20 further assignments for each K use seeds 1-20, shuffling the order of the presence-bearing cells with `numpy.random.default_rng(seed)` before the same placement rule.
- **SB-L, square spatial blocks** of side L km in EPSG:32736, with L in 10, 20, 40. Blocks are aligned to the origin of the projected coordinate system, each cell belongs to the block containing its centroid, and blocks are placed in K = 5 folds with the same deterministic rule applied to blocks.
- **LOCO, leave-one-presence-cell-out.** Each of the 20 presence-bearing cells is a test unit together with its background records.
- **Buffers.** For CG-K, SB-L and LOCO, with B in 0, 2, 5, 10, 20 km, training excludes every record within B km of any record of the test unit. The buffer widths bracket the distances over which several predictors are autocorrelated (2-20 km, Entry 024) and the observed distances from held-out presences to the nearest training record (3.8-29.7 km, Entry 024).

## 5. Counts reported

For every design, buffer and test fold (or LOCO unit): test presences, test background, presence cells, presence coordinates, distinct dates; the share of the fold's presences supplied by its largest cell; the training presences and background retained after the buffer, and the buffer cost (1 minus retained training presences divided by the presences outside the test fold); the share of test records outside the training minimum-maximum range on at least one of the ten baseline predictors (the audit's D6 definition, applied to the buffered training set); and the folds that contain `cell_0080` and `cell_0156`, with those cells' shares of their folds. For the seeded replicates, the share of the 20 assignments that satisfy the criteria below.

## 6. Feasibility criteria (predeclared operational thresholds, not statistical standards)

A design-and-buffer combination is feasible if, in every test fold:

- **F1:** the test fold has at least 3 presence cells;
- **F2:** the test fold has at least 10 background records;
- **F3:** the buffer cost is at most 0.30;
- **F4:** no single cell supplies more than half of the fold's presences.

The fold containing `cell_0080` (60 presences, 45 percent of all presences) is the focal fold. It is exempt from F1 and F4, which it cannot satisfy by construction, is subject to F2 and F3, and is always reported separately from the remaining folds. LOCO units satisfy F1 and F4 trivially and are assessed on F2 and F3 only, with units that have no background records listed.

## 7. Selection rule and fallback

The design for Paper 2 is chosen by this ordered rule, fixed now. Take CG-K with K = 5 and the largest buffer in 0, 2, 5, 10, 20 km that is feasible. If CG-5 is feasible at no buffer of 2 km or more, try K = 4, then 6, then 8, in that order. If no CG-K is feasible at a buffer of 2 km or more, try SB-L for L = 10, 20, 40 in that order. If none is feasible, adopt LOCO with pooled out-of-fold evaluation and the largest feasible buffer. The seeded replicates are reported as sensitivity and do not enter the rule. If the deterministic assignment fails a criterion that some replicates satisfy, the deterministic assignment still decides.

## 8. Outputs and execution

The run writes a new directory `reports/p2_eval/F0_<UTC timestamp>_<short HEAD>/` with exclusive file creation: the per-design, per-buffer and per-fold count tables, the replicate summary, the feasibility verdict per combination, the selected design under Section 7, the fold assignment of the selected design, `manifest.json` and `run_summary.txt`. The script `src/p2_f0_feasibility.py` is committed before it is run, so the manifest records its blob. Results are logged in a new decision log entry before any further step.

## 9. After F0

Before any model is fitted under the selected design, a Paper 2 evaluation protocol is pre-specified and frozen. It will fix: the selected fold design and its committed fold file; the primary and secondary metrics and their site weighting; the cluster bootstrap by cell; the pre-specified improvement threshold required by the research protocol v2; the model families and the nested family M0-M4, with one fold assignment shared by all models; the comparison with naive random cross-validation (L1-RQ6); the treatment of exact-repeat records; the full-N and subset-matched versions of the nested models; and the handling of correlated predictors before any importance analysis, computed within cross-validation. None of these is decided by F0.

## 10. Limitations

F0 uses counts only and is conditional on the analysis grid, on great-circle distances between record coordinates and on one dataset of 133 presences. The thresholds in Section 6 are operational and chosen before F0 is run. F0 may find no feasible grouped design, in which case the Section 7 fallback applies. A feasible design does not by itself make the evaluation independent of the sampling process; the audit's limits on what presence-background data can support remain.
