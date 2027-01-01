# QueleaGuard

**Machine-learning modelling of Red-billed Quelea (*Quelea quelea*) occurrence in the Ahero landscape, Kisumu County, Kenya**

QueleaGuard is an independent, open research project. It combines opportunistic occurrence records with environmental, agricultural and geospatial data to study how well machine-learning models can describe where Red-billed Quelea are recorded in and around the Ahero Rice Irrigation Scheme. The work is organised as three empirical papers and a set of open research artefacts (dataset, model, code); a systematic review is planned later.

**Status:** active research. The dataset is published and the Paper 2 evaluation has been run. No final model has been selected.

## What the models estimate, and what they do not

- **Target:** recorded occurrence and habitat suitability. Presences are opportunistic, presence-only GBIF records; background points are other bird records from GBIF (an approximate target-group background, one draw, 1:1). "Absence" is never observed.
- **Not:** confirmed occupancy, infestation probability, crop damage, or operational pest detection or early warning. No result in this repository supports those claims.
- **Scope:** one landscape (the Ahero scheme plus a 50 km buffer, on a regular 5.5 km grid of 328 cells), with records from 2000 to 2026.

## Current status

| Component | Status |
|---|---|
| Integrated dataset | Published: version 1.0, 266 records (133 presences, 133 background), [Zenodo](https://doi.org/10.5281/zenodo.25860576). |
| Baseline spatial cross-validation | Audited. Protocol frozen; stages D, M0, R and M1 and the synthesis are complete (decision log Entries 020-027). |
| Paper 2 evaluation | Run once under a frozen protocol (Entries 032-034). The environment model was not shown to beat chance in the primary design. |
| Final model | None selected. |
| Spatial and ecological analyses (Paper 3) | Research directions only; questions, methods and protocol still to be set. |
| Publications and releases | Dataset published; data descriptor preprint in preparation. Nothing submitted to a journal. |

## What the audit found

The audit asked what the baseline evaluation can and cannot support. Every statement below is traced to its evidence in [`docs/cv_audit_synthesis.md`](docs/cv_audit_synthesis.md).

- The baseline's per-fold results are exactly reproducible from the committed code and data.
- Presences are concentrated: two grid cells hold 87 of 133 presences, and 47 records repeat another record's coordinate and date.
- Single sites dominate individual folds and strongly shape the fitted predictions: removing one 7-record site from training changes one fold's recall from 0.833 to 0.028.
- The folds are spatial, not temporal, and are not independent in the sense of training-composition influence.
- The baseline results therefore cannot support claims of generalisation across spatially separated areas, site-level generality, temporal or early-warning skill, or a reliable ranking of models or predictors. A cross-fold average is not a meaningful summary.

## Research programme

| Output | Planned destination | Status |
|---|---|---|
| Paper 1: dataset and data infrastructure | Zenodo preprint, then Data in Brief | Dataset published; preprint in preparation |
| Paper 2: machine learning for occurrence modelling, spatial generalisation and environmental drivers | Ecological Informatics | Evaluation run; manuscript not yet written |
| Paper 3: spatial and ecological analysis of occurrence | African Journal of Ecology | Planned; research questions not yet set |
| Systematic review of AI for avian pest monitoring in Africa | Ecological Informatics or Computers and Electronics in Agriculture | Deferred |
| Research dataset and archived software releases | Zenodo | Dataset v1.0 published; software release not yet archived |
| Model weights and model card | Hugging Face Model Hub | Planned; no model selected |
| Code and experiments | GitHub (this repository) | Active |

These are target destinations, not confirmed acceptances. The dataset release is not waiting for the modelling work to finish.

## Data

The dataset integrates occurrence records (GBIF), rainfall (CHIRPS), meteorology (ERA5-Land), vegetation (MODIS NDVI through AppEEARS), terrain (SRTM), hydrology (HydroSHEDS), rice distribution (Jiang et al. 2025) and OpenStreetMap scheme boundaries, with an AFCD cropland check. Per-source details, assumptions and known limits are in [`docs/dataset_feasibility_study.md`](docs/dataset_feasibility_study.md) and the decision log. The target is occurrence and habitat suitability.

**Licensing and redistribution.** The source code is MIT-licensed (see `LICENSE`). Files under `data/` are not covered by that licence. The published dataset is CC BY-NC 4.0, with OpenStreetMap-derived columns and grid under ODbL 1.0. Elevation and slope derive from CGIAR-CSI SRTM and are published with permission from CIAT. Distance to water incorporates HydroSHEDS data. GBIF records keep their own licences (`data/processed/record_licences.csv` covers the modelling records). Large external rasters and caches are git-ignored and must be regenerated from their sources.

## Repository layout

```
README.md, LICENSE, CITATION.cff, requirements.txt
docs/        research protocols, the decision log, the audit synthesis and dataset studies (see below)
data/        raw/ (GBIF-derived extracts), external/ (source data, large caches git-ignored),
             processed/ (the modelling dataset, folds and feature tables)
src/         data acquisition, extraction, assembly and diagnostic scripts, and the audit scripts cv_audit_*.py
reports/     milestone summaries and figures; reports/cv_audit/ holds the write-once audit outputs
publications/ one folder per paper
```

## Reproducing the audit

The audit scripts read the committed dataset, folds and baseline artefacts, verify their git blob IDs, and write each run to a new directory under `reports/cv_audit/` with a manifest. Run them in this order from the repository root:

```
python src/cv_audit_d.py
python src/cv_audit_m0.py
python src/cv_audit_r.py
python src/cv_audit_m1.py
```

The committed runs used Python 3.14.3, numpy 2.5.1, pandas 3.0.5, scikit-learn 1.9.0 and scipy 1.18.0; each manifest records the exact versions. The R and M1 scripts are pinned to the committed M0 run directory. Because line endings differ across platforms, compare files by git blob ID and not by file hash. `requirements.txt` is an environment snapshot; a minimal pinned specification is still to be written.

## Documentation

- [`docs/research_protocol_v2.md`](docs/research_protocol_v2.md): the research architecture and questions.
- [`docs/assumptions_and_decision_log.md`](docs/assumptions_and_decision_log.md): the decision record (Entries 001 onward).
- [`docs/cv_audit_protocol_v1_2.md`](docs/cv_audit_protocol_v1_2.md): the frozen audit protocol.
- [`docs/cv_audit_synthesis.md`](docs/cv_audit_synthesis.md): what the baseline evaluation can and cannot support.
- [`docs/dataset_feasibility_study.md`](docs/dataset_feasibility_study.md), [`docs/level2_agricultural_datagap_analysis.md`](docs/level2_agricultural_datagap_analysis.md) and [`docs/local_ecological_knowledge_and_hypotheses.md`](docs/local_ecological_knowledge_and_hypotheses.md): data and domain studies.
- The project charter, specification, technical architecture, methodology, roadmap and first research protocol are historical planning documents, marked as such and kept because the research record cites them.

## Known limitations

Presence-only and opportunistic records, a target-group background, a small number of occupied sites, one landscape and period, and a single baseline model family. The audit synthesis lists the limitations of the evaluation and of the audit itself.

## Licence, citation and contact

Code: MIT (`LICENSE`). Cite the code through `CITATION.cff`. Questions and issues: https://github.com/benardabuto081/QueleaGuard/issues

**Dataset:** Abuto, B. (2027). An integrated geospatial dataset for modelling Red-billed Quelea occurrence in Ahero, Kenya (Version 1.0). Zenodo. https://doi.org/10.5281/zenodo.25860576

**Occurrence records:** GBIF derived dataset, https://doi.org/10.15468/dd.abqxmb
