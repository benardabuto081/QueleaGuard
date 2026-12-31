"""Paper 2 evaluation runner for docs/paper2_evaluation_protocol.md (version 1.1, with Amendment 1).

Usage:
    python src/p2_run_evaluation.py folds
    python src/p2_run_evaluation.py run
"""

import argparse
import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler

DATASET = "data/processed/modelling_dataset_final.csv"
F0_FOLDS = "reports/p2_eval/F0_20261230T110035Z_366995f/selected_fold_assignment.csv"
EXT_FOLDS = "reports/p2_eval/ext_fold_assignment.csv"
PROTOCOL = "docs/paper2_evaluation_protocol.md"
SCRIPT = "src/p2_run_evaluation.py"
PINNED = {
    DATASET: "60e1fd7654bc20322fdc2c00c32a2ef95d117a87",
    F0_FOLDS: "8dd8b7af9b61213703cac8a5ea8e152f66e3008d",
}

SPATIAL = ["latitude", "longitude"]
ENVIRONMENT = [
    "rainfall_30d", "temp_mean_7d", "dewpoint_mean_7d", "wind_mean_7d",
    "ndvi_nearest_composite", "elevation_m", "slope_deg", "dist_to_water_m",
]
RICE = ["rice_pct_1000m", "dist_to_nearest_rice_m"]
SEASONS = ["season_dry_hot", "season_long_rains", "season_short_rains"]
MODELS = {
    "M0": SPATIAL,
    "M1": SPATIAL + ENVIRONMENT,
    "M2": SPATIAL + RICE,
    "M3": SPATIAL + ENVIRONMENT + RICE,
    "M4": SPATIAL + ENVIRONMENT + RICE + SEASONS,
}
ALGORITHMS = ["LR", "RF", "GB"]
GROUPS = {
    "spatial": SPATIAL,
    "weather": ["rainfall_30d", "temp_mean_7d", "dewpoint_mean_7d", "wind_mean_7d"],
    "vegetation": ["ndvi_nearest_composite"],
    "terrain": ["elevation_m", "slope_deg"],
    "water": ["dist_to_water_m"],
    "rice": RICE,
    "season": SEASONS,
}
DOMINANT = ["cell_0080", "cell_0156"]
SEED = 42
REPLICATES = 2000
PERMUTATIONS = 50
MARGIN = 0.05
EARTH_KM = 6371.0088


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def require_committed(path):
    git("ls-files", "--error-unmatch", path)
    git("diff", "--quiet", "HEAD", "--", path)


def check_inputs(paths):
    for path in paths:
        require_committed(path)
    for path, blob in PINNED.items():
        found = git("rev-parse", f"HEAD:{path}")
        if found != blob:
            raise SystemExit(f"STOP: {path} is blob {found}, expected {blob}")


def load_data():
    data = pd.read_csv(DATASET, dtype={"record_key": str})
    for name in SEASONS:
        data[name] = (data["season"] == name.removeprefix("season_")).astype(float)
    return data


def attach_folds(data, path):
    folds = pd.read_csv(path, dtype={"record_key": str, "fold": str})[["record_key", "fold"]]
    merged = data.merge(folds, on="record_key", how="left", validate="one_to_one")
    if merged["fold"].isna().any() or len(merged) != len(data):
        raise SystemExit(f"STOP: {path} does not cover every record exactly once")
    return merged


def distances_km(a, b):
    lat_a = np.radians(a["latitude"].to_numpy())[:, None]
    lon_a = np.radians(a["longitude"].to_numpy())[:, None]
    lat_b = np.radians(b["latitude"].to_numpy())[None, :]
    lon_b = np.radians(b["longitude"].to_numpy())[None, :]
    h = (np.sin((lat_b - lat_a) / 2) ** 2
         + np.cos(lat_a) * np.cos(lat_b) * np.sin((lon_b - lon_a) / 2) ** 2)
    return 2 * EARTH_KM * np.arcsin(np.sqrt(h))


def make_ext_folds(data):
    data = attach_folds(data, F0_FOLDS)
    presence = data[data["presence"] == 1]
    presence_cells = set(presence["grid_cell_id"])
    out = data[["record_key", "grid_cell_id", "presence", "fold"]].copy()
    for cell, rows in data[~data["grid_cell_id"].isin(presence_cells)].groupby("grid_cell_id"):
        nearest = distances_km(rows, presence).min(axis=0)
        best = min(zip(nearest.round(9), presence["fold"].astype(int)))
        out.loc[rows.index, "fold"] = str(best[1])
    if (out["fold"] == "training_only").any():
        raise SystemExit("STOP: some records are still training_only")
    if out.groupby("grid_cell_id")["fold"].nunique().max() != 1:
        raise SystemExit("STOP: a cell is split between folds")
    return out


def estimator(algorithm):
    if algorithm == "LR":
        return LogisticRegression(C=1.0, max_iter=1000, random_state=SEED)
    if algorithm == "RF":
        return RandomForestClassifier(
            n_estimators=500, max_features="sqrt", min_samples_leaf=5,
            random_state=SEED, n_jobs=-1,
        )
    return GradientBoostingClassifier(
        n_estimators=200, learning_rate=0.05, max_depth=2, random_state=SEED,
    )


def fit(train, columns, algorithm, weights):
    matrix = train[columns].to_numpy(dtype=float)
    numeric = [i for i, c in enumerate(columns) if c not in SEASONS]
    scaler = None
    if algorithm == "LR":
        scaler = StandardScaler().fit(matrix[:, numeric])
        matrix[:, numeric] = scaler.transform(matrix[:, numeric])
    model = estimator(algorithm)
    y = train["presence"].to_numpy()
    model.fit(matrix, y, sample_weight=balance(y, weights))

    def predict(values):
        values = np.array(values, dtype=float)
        if scaler is not None:
            values[:, numeric] = scaler.transform(values[:, numeric])
        return model.predict_proba(values)[:, 1]

    return predict


def balance(y, weights):
    weights = np.ones(len(y)) if weights is None else np.asarray(weights, dtype=float)
    totals = np.array([weights[y == 0].sum(), weights[y == 1].sum()])
    return weights * len(y) / (2 * totals[y])


def repeat_weights(train):
    keys = ["latitude", "longitude", "observation_date", "presence"]
    return 1.0 / train.groupby(keys)["record_key"].transform("size").to_numpy()


def folds_of(data):
    return sorted(set(data["fold"]) - {"training_only"}, key=int)


def split(data, fold, buffer_km):
    test = data[data["fold"] == fold]
    train = data[data["fold"] != fold]
    outside = int(train["presence"].sum())
    if buffer_km:
        train = train[distances_km(train, test).min(axis=1) > buffer_km]
    cost = 1 - train["presence"].sum() / outside
    return train, test, cost


def cross_validate(data, columns, algorithm, buffer_km=0, repeats=False, log=None):
    parts = []
    for fold in folds_of(data):
        train, test, cost = split(data, fold, buffer_km)
        counts = train["presence"].value_counts()
        needed = 10 if buffer_km else 1
        skipped = min(counts.get(0, 0), counts.get(1, 0)) < needed
        if log is not None:
            log.append({
                "fold": fold, "buffer_km": buffer_km,
                "test_presences": int(test["presence"].sum()),
                "test_background": int((test["presence"] == 0).sum()),
                "test_cells": ";".join(sorted(set(test["grid_cell_id"]))),
                "train_presences": int(counts.get(1, 0)),
                "train_background": int(counts.get(0, 0)),
                "buffer_cost": round(float(cost), 4),
                "over_cost_limit": bool(cost > 0.30), "skipped": bool(skipped),
            })
        if skipped:
            continue
        weights = repeat_weights(train) if repeats else None
        predict = fit(train, columns, algorithm, weights)
        part = test[["record_key", "grid_cell_id", "presence", "fold"]].copy()
        part["p"] = predict(test[columns])
        parts.append(part)
    return pd.concat(parts).sort_values("record_key").reset_index(drop=True)


def cell_weights(pred):
    presences = pred.groupby("grid_cell_id")["presence"].transform("sum").to_numpy()
    y = pred["presence"].to_numpy()
    return np.where(y == 1, 1.0 / np.maximum(presences, 1), 1.0)


def comparison_matrix(pred):
    y = pred["presence"].to_numpy()
    p = pred["p"].to_numpy()
    diff = p[y == 1][:, None] - p[y == 0][None, :]
    return (diff > 0) + 0.5 * (diff == 0)


def auc(pred, weights):
    y = pred["presence"].to_numpy()
    if (y == 1).sum() == 0 or (y == 0).sum() == 0:
        return np.nan
    positive, negative = weights[y == 1], weights[y == 0]
    return float(positive @ comparison_matrix(pred) @ negative / (positive.sum() * negative.sum()))


def metrics(pred):
    y = pred["presence"].to_numpy()
    called = pred["p"].to_numpy() >= 0.5
    tp = int((called & (y == 1)).sum())
    fp = int((called & (y == 0)).sum())
    fn = int((~called & (y == 1)).sum())
    keep = pred[~pred["grid_cell_id"].isin(DOMINANT)]
    hits = pred.assign(hit=called.astype(float))
    return {
        "n_presence": int((y == 1).sum()),
        "n_background": int((y == 0).sum()),
        "auc_cell_weighted": auc(pred, cell_weights(pred)),
        "auc_unweighted": auc(pred, np.ones(len(pred))),
        "auc_without_dominant": auc(keep, cell_weights(keep)),
        "precision": tp / (tp + fp) if tp + fp else np.nan,
        "recall": tp / (tp + fn) if tp + fn else np.nan,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else np.nan,
        "mean_cell_recall": float(hits[hits["presence"] == 1].groupby("grid_cell_id")["hit"].mean().mean()),
    }


def bootstrap(pred):
    rng = np.random.default_rng(SEED)
    cells, index = np.unique(pred["grid_cell_id"].to_numpy(), return_inverse=True)
    has_presence = pred.groupby("grid_cell_id")["presence"].max().reindex(cells).to_numpy() == 1
    counts = np.zeros((REPLICATES, len(cells)))
    for group in (np.flatnonzero(has_presence), np.flatnonzero(~has_presence)):
        if len(group):
            counts[:, group] = rng.multinomial(len(group), np.full(len(group), 1 / len(group)), size=REPLICATES)
    weights = counts[:, index] * cell_weights(pred)
    y = pred["presence"].to_numpy()
    positive, negative = weights[:, y == 1], weights[:, y == 0]
    total = positive.sum(axis=1) * negative.sum(axis=1)
    top = ((positive @ comparison_matrix(pred)) * negative).sum(axis=1)
    return np.divide(top, total, out=np.full(REPLICATES, np.nan), where=total > 0)


def interval(values):
    low, high = np.nanpercentile(values, [2.5, 97.5])
    return float(low), float(high), int(np.isnan(values).sum())


def verdict(difference, low, high):
    if difference >= MARGIN and low > 0:
        return "improved"
    if high < MARGIN:
        return "not improved"
    return "inconclusive"


def evaluate(variant, data, algorithms, models, store, buffer_km=0, repeats=False, columns_for=None):
    for algorithm in algorithms:
        for name in models:
            columns = columns_for(name) if columns_for else MODELS[name]
            log = []
            pred = cross_validate(data, columns, algorithm, buffer_km, repeats, log)
            draws = bootstrap(pred)
            low, high, dropped = interval(draws)
            key = {"variant": variant, "algorithm": algorithm, "model": name}
            store["metrics"].append({**key, **metrics(pred), "ci_low": low, "ci_high": high, "dropped_replicates": dropped})
            store["folds"].extend({**key, **row} for row in log)
            store["predictions"].append(pred.assign(**key))
            store["draws"][(variant, algorithm, name)] = (draws, metrics(pred)["auc_cell_weighted"])
            print(f"done {variant} {algorithm} {name}", flush=True)


def differences(store):
    pairs = [("M1", "M0"), ("M2", "M0"), ("M3", "M1"), ("M3", "M2"), ("M4", "M3")]
    rows = []
    for (variant, algorithm, name), (draws, value) in store["draws"].items():
        for larger, smaller in pairs:
            if name != larger or (variant, algorithm, smaller) not in store["draws"]:
                continue
            other_draws, other_value = store["draws"][(variant, algorithm, smaller)]
            low, high, dropped = interval(draws - other_draws)
            rows.append({
                "variant": variant, "algorithm": algorithm, "comparison": f"{larger}-{smaller}",
                "difference": value - other_value, "ci_low": low, "ci_high": high,
                "dropped_replicates": dropped,
            })
    return pd.DataFrame(rows)


def verdicts(store, table):
    rows = []
    for variant, role in (("P", "verdict"), ("EXT", "reported beside P")):
        draws, value = store["draws"][(variant, "LR", "M1")]
        low, high, _ = interval(draws)
        rows.append({
            "design": variant, "role": role, "question": "LR M1 better than chance",
            "value": value, "ci_low": low, "ci_high": high,
            "result": "yes" if low > 0.5 else "not shown",
        })
        for comparison in ("M3-M1", "M3-M2"):
            row = table[(table["variant"] == variant) & (table["algorithm"] == "LR")
                        & (table["comparison"] == comparison)].iloc[0]
            rows.append({
                "design": variant, "role": role, "question": f"LR {comparison}",
                "value": row["difference"], "ci_low": row["ci_low"], "ci_high": row["ci_high"],
                "result": verdict(row["difference"], row["ci_low"], row["ci_high"]),
            })
    return pd.DataFrame(rows)


def random_cv(data):
    rows = []
    for algorithm in ALGORITHMS:
        for seed in range(1, 21):
            splitter = StratifiedKFold(n_splits=10, shuffle=True, random_state=seed)
            parts = []
            for train_index, test_index in splitter.split(data, data["presence"]):
                train, test = data.iloc[train_index], data.iloc[test_index]
                predict = fit(train, MODELS["M1"], algorithm, None)
                part = test[["record_key", "grid_cell_id", "presence"]].copy()
                part["p"] = predict(test[MODELS["M1"]])
                parts.append(part)
            rows.append({"algorithm": algorithm, "seed": seed, **metrics(pd.concat(parts))})
        print(f"done random CV {algorithm}", flush=True)
    return pd.DataFrame(rows)


def random_summary(table, main_metrics):
    names = [c for c in table.columns if c not in ("algorithm", "seed", "n_presence", "n_background")]
    rows = []
    for algorithm, group in table.groupby("algorithm"):
        for name in names:
            row = {"algorithm": algorithm, "metric": name, "mean": group[name].mean(),
                   "min": group[name].min(), "max": group[name].max()}
            for design in ("P", "EXT"):
                match = main_metrics[(main_metrics["variant"] == design)
                                     & (main_metrics["algorithm"] == algorithm)
                                     & (main_metrics["model"] == "M1")]
                row[f"mean_minus_{design}"] = row["mean"] - match.iloc[0][name]
            rows.append(row)
    return pd.DataFrame(rows)


def importance(design, data):
    columns = MODELS["M4"]
    tested = data[data["fold"] != "training_only"].reset_index(drop=True)
    n = len(tested)
    rng = np.random.default_rng(SEED)
    donors = [rng.permutation(n) for _ in range(PERMUTATIONS)]
    base_values = tested[columns].to_numpy(dtype=float)
    weights = cell_weights(tested.assign(p=0.0))
    rows = []
    for algorithm in ALGORITHMS:
        base = np.zeros(n)
        shuffled = np.zeros((len(GROUPS), PERMUTATIONS, n))
        for fold in folds_of(data):
            train, _, _ = split(data, fold, 0)
            predict = fit(train, columns, algorithm, None)
            where = np.flatnonzero(tested["fold"].to_numpy() == fold)
            base[where] = predict(base_values[where])
            blocks = []
            for group in GROUPS.values():
                positions = [columns.index(c) for c in group]
                for donor in donors:
                    block = base_values[where].copy()
                    block[:, positions] = base_values[np.ix_(donor[where], positions)]
                    blocks.append(block)
            result = predict(np.vstack(blocks)).reshape(len(GROUPS), PERMUTATIONS, len(where))
            shuffled[:, :, where] = result
        reference = auc(tested.assign(p=base), weights)
        for g, group in enumerate(GROUPS):
            drops = [reference - auc(tested.assign(p=shuffled[g, k]), weights) for k in range(PERMUTATIONS)]
            rows.append({"design": design, "algorithm": algorithm, "group": group,
                         "mean_drop": np.mean(drops), "min_drop": np.min(drops), "max_drop": np.max(drops)})
        print(f"done importance {design} {algorithm}", flush=True)
    return pd.DataFrame(rows)


def run(data):
    primary = attach_folds(data, F0_FOLDS)
    extended = attach_folds(data, EXT_FOLDS)
    expected = make_ext_folds(data).set_index("record_key")["fold"].sort_index()
    if not expected.equals(extended.set_index("record_key")["fold"].sort_index()):
        raise SystemExit("STOP: the committed EXT fold file does not match the protocol rule")

    head = git("rev-parse", "HEAD")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path("reports/p2_eval") / f"P_{stamp}_{head[:7]}"
    out.mkdir(parents=True, exist_ok=False)

    store = {"metrics": [], "folds": [], "predictions": [], "draws": {}}
    recent_year = pd.to_datetime(data["observation_date"]).dt.year >= 2020
    for design, frame in (("P", primary), ("EXT", extended)):
        evaluate(design, frame, ALGORITHMS, MODELS, store)
        evaluate(f"{design}_repeats", frame, ALGORITHMS, MODELS, store, repeats=True)
        for radius in ("500m", "2000m"):
            swapped = lambda name, r=radius: [c if c != "rice_pct_1000m" else f"rice_pct_{r}" for c in MODELS[name]]
            evaluate(f"{design}_rice{radius}", frame, ALGORITHMS, ["M3"], store, columns_for=swapped)
        evaluate(f"{design}_recent", frame[recent_year], ["LR"], MODELS, store)
    for buffer_km in (2, 5, 10, 20):
        evaluate(f"P_buffer{buffer_km}km", primary, ALGORITHMS, MODELS, store, buffer_km=buffer_km)

    main_metrics = pd.DataFrame(store["metrics"])
    table = differences(store)
    decision = verdicts(store, table)
    main_metrics.to_csv(out / "metrics.csv", index=False)
    table.to_csv(out / "differences.csv", index=False)
    decision.to_csv(out / "verdicts.csv", index=False)
    pd.DataFrame(store["folds"]).to_csv(out / "folds.csv", index=False)
    pd.concat(store["predictions"]).to_csv(out / "predictions.csv", index=False)

    repeated = random_cv(data)
    repeated.to_csv(out / "random_cv.csv", index=False)
    random_summary(repeated, main_metrics).to_csv(out / "random_cv_summary.csv", index=False)
    pd.concat([importance("P", primary), importance("EXT", extended)]).to_csv(out / "importance.csv", index=False)

    headline = main_metrics[main_metrics["variant"].isin(["P", "EXT"])][
        ["variant", "algorithm", "model", "auc_cell_weighted", "ci_low", "ci_high", "auc_unweighted", "auc_without_dominant"]
    ]
    summary = (f"HEAD {head}\n\nVERDICTS\n{decision.to_string(index=False)}\n\n"
               f"PRIMARY METRIC\n{headline.to_string(index=False)}\n")
    (out / "run_summary.txt").write_text(summary, encoding="utf-8")
    manifest = {
        "analysis_id": "P2", "head": head, "utc": stamp,
        "blobs": {p: git("rev-parse", f"HEAD:{p}") for p in (DATASET, F0_FOLDS, EXT_FOLDS, PROTOCOL, SCRIPT)},
        "versions": {"python": platform.python_version(), "numpy": np.__version__,
                     "pandas": pd.__version__, "scikit-learn": sklearn.__version__},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(summary)
    print(f"written: {out}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["folds", "run"])
    mode = parser.parse_args().mode
    if mode == "folds":
        check_inputs([DATASET, F0_FOLDS, PROTOCOL])
        out = make_ext_folds(load_data())
        out.to_csv(EXT_FOLDS, index=False, mode="x")
        tested = out.groupby("presence").size().to_dict()
        print(f"written: {EXT_FOLDS} | records={len(out)} | by class={tested} | folds={out['fold'].nunique()}")
    else:
        check_inputs([DATASET, F0_FOLDS, EXT_FOLDS, PROTOCOL, SCRIPT])
        run(load_data())


if __name__ == "__main__":
    main()
