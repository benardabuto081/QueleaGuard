"""Post hoc analysis for Paper 2 (not pre-specified; decision log Entry 034).

Scores the committed EXT predictions separately against the background records
tested under design P and against those added by EXT. Fits no model.

Usage: python src/p2_posthoc.py
"""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

RUN = Path("reports/p2_eval/P_20261231T191723Z_33e3113")
DATASET = "data/processed/modelling_dataset_final.csv"


def cell_weighted_auc(frame):
    presences = frame.groupby("grid_cell_id")["presence"].transform("sum").to_numpy()
    weights = np.where(frame["presence"] == 1, 1.0 / np.maximum(presences, 1), 1.0)
    return roc_auc_score(frame["presence"], frame["p"], sample_weight=weights)


def main():
    predictions = pd.read_csv(RUN / "predictions.csv", dtype={"record_key": str, "fold": str})
    primary = predictions[(predictions["variant"] == "P") & (predictions["presence"] == 0)]
    tested = set(primary["record_key"])

    rows = []
    for (algorithm, model), group in predictions[predictions["variant"] == "EXT"].groupby(["algorithm", "model"]):
        in_p = group["record_key"].isin(tested)
        presence = group["presence"] == 1
        rows.append({
            "algorithm": algorithm,
            "model": model,
            "auc_against_tested_in_p": cell_weighted_auc(group[presence | in_p]),
            "auc_against_added": cell_weighted_auc(group[presence | ~in_p]),
        })
    split = pd.DataFrame(rows)
    split.to_csv(RUN / "posthoc_ext_background_split.csv", index=False)

    data = pd.read_csv(DATASET, dtype={"record_key": str})
    data["group"] = np.where(
        data["presence"] == 1, "presence",
        np.where(data["record_key"].isin(tested), "background_tested_in_p", "background_added"),
    )
    elevation = data.groupby("group")["elevation_m"].agg(["count", "median"])
    elevation.to_csv(RUN / "posthoc_elevation_by_group.csv")

    print(split.round(3).to_string(index=False))
    print(elevation.round(0).to_string())


if __name__ == "__main__":
    main()
