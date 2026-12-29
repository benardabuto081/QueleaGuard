from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd

import cv_audit_common as cc

GRID_PATH = "data/processed/analysis_grid.geojson"
UTM_CRS = "EPSG:32736"
BUFFERS = [0, 2, 5, 10, 20]
CG_ORDER = [5, 4, 6, 8]
BLOCK_SIDES = [10, 20, 40]
BLOCK_FOLDS = 5
SEEDS = list(range(1, 21))
MIN_PRESENCE_CELLS, MIN_BACKGROUND, MAX_BUFFER_COST, MAX_CELL_SHARE = 3, 10, 0.30, 0.5
MIN_SELECTION_BUFFER = 2
FOCAL_CELL, SECOND_CELL = "cell_0080", "cell_0156"


class P2Run(cc.Run):
    def __init__(self, analysis_id: str, scripts: list[str]) -> None:
        self.analysis_id = analysis_id
        self.scripts = scripts
        self.started = cc.utc_now()
        self.head = cc.git("rev-parse", "HEAD")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.before = cc.hash_state()
        self.dir = cc.ROOT / "reports" / "p2_eval" / f"{analysis_id}_{stamp}_{self.head[:7]}"
        self.dir.mkdir(parents=True, exist_ok=False)
        self.assertions: list[dict] = []
        self.parameters: dict = {}


def cell_table(run: cc.Run, frame: pd.DataFrame) -> pd.DataFrame:
    import geopandas as gpd
    grid = gpd.read_file(cc.ROOT / GRID_PATH).to_crs(UTM_CRS)
    centroids = pd.DataFrame({"cell": grid["grid_cell_id"], "x": grid.geometry.centroid.x, "y": grid.geometry.centroid.y})
    stats = frame.groupby("grid_cell_id").agg(presences=("presence", "sum"), records=("record_key", "size")).reset_index().rename(columns={"grid_cell_id": "cell"})
    stats["background"] = stats["records"] - stats["presences"]
    stats["presences"] = stats["presences"].astype(int)
    table = stats.merge(centroids, on="cell", how="left", validate="one_to_one")
    run.check("every_record_cell_has_a_grid_centroid", bool(table["x"].notna().all()), fatal=True)
    return table.sort_values("cell").reset_index(drop=True)


def place(units: pd.DataFrame, k: int, presence_order: list, background_order: list) -> dict:
    pres, pcells, back = [0] * k, [0] * k, [0] * k
    fold = {}
    for unit in presence_order:
        f = min(range(k), key=lambda i: (pres[i], pcells[i], i))
        row = units.loc[unit]
        fold[unit] = f
        pres[f] += int(row["presences"])
        pcells[f] += int(row["pcells"])
        back[f] += int(row["background"])
    for unit in background_order:
        f = min(range(k), key=lambda i: (back[i], i))
        fold[unit] = f
        back[f] += int(units.loc[unit, "background"])
    return fold


def deterministic_orders(units: pd.DataFrame) -> tuple[list, list]:
    with_presence = units[units["presences"] > 0].sort_values(["presences", "sort"], ascending=[False, True])
    without = units[units["presences"] == 0].sort_values("sort")
    return list(with_presence.index), list(without.index)


def cell_units(cells: pd.DataFrame) -> pd.DataFrame:
    units = cells.set_index("cell")[["presences", "background"]].copy()
    units["pcells"] = (units["presences"] > 0).astype(int)
    units["sort"] = units.index
    return units


def block_units(cells: pd.DataFrame, side_km: float) -> tuple[pd.DataFrame, dict]:
    ix = np.floor(cells["x"] / (side_km * 1000)).astype(int)
    iy = np.floor(cells["y"] / (side_km * 1000)).astype(int)
    keys = [f"{a:06d}_{b:06d}" for a, b in zip(ix, iy)]
    mapping = dict(zip(cells["cell"], keys))
    work = cells.assign(block=keys, pcells=(cells["presences"] > 0).astype(int))
    units = work.groupby("block").agg(presences=("presences", "sum"), background=("background", "sum"), pcells=("pcells", "sum"))
    units["sort"] = units.index
    return units, mapping


def cg_assignment(cells: pd.DataFrame, k: int, seed: int | None = None) -> dict:
    units = cell_units(cells)
    presence_order, background_order = deterministic_orders(units)
    if seed is not None:
        base = sorted(presence_order)
        order = np.random.default_rng(seed).permutation(len(base))
        presence_order = [base[i] for i in order]
    return place(units, k, presence_order, background_order)


def sb_assignment(cells: pd.DataFrame, side_km: float) -> tuple[dict, dict]:
    units, mapping = block_units(cells, side_km)
    presence_order, background_order = deterministic_orders(units)
    block_fold = place(units, BLOCK_FOLDS, presence_order, background_order)
    return {cell: block_fold[block] for cell, block in mapping.items()}, mapping


def evaluate(frame: pd.DataFrame, dist: np.ndarray, fold_ids: np.ndarray, buffer_km: float, with_range: bool = True) -> pd.DataFrame:
    x = frame[cc.NUMERIC_PREDICTORS].to_numpy(float)
    presence = frame["presence"].to_numpy()
    cells, coords, dates = frame["grid_cell_id"].to_numpy(), frame["coord"].to_numpy(), frame["observation_date"].to_numpy()
    rows = []
    for fold in sorted(set(fold_ids[fold_ids >= 0])):
        test = fold_ids == fold
        outside = np.flatnonzero(~test)
        if buffer_km > 0:
            nearest = dist[np.ix_(outside, np.flatnonzero(test))].min(axis=1)
            train = outside[nearest > buffer_km]
        else:
            train = outside
        test_presence = test & (presence == 1)
        n_pres = int(test_presence.sum())
        cell_counts = pd.Series(cells[test_presence]).value_counts()
        presences_outside = int(presence[outside].sum())
        retained = int(presence[train].sum())
        out_of_range = np.nan
        if with_range and len(train):
            lo, hi = x[train].min(axis=0), x[train].max(axis=0)
            out_of_range = float(((x[test] < lo) | (x[test] > hi)).any(axis=1).mean())
        rows.append({
            "fold": int(fold), "test_presences": n_pres, "test_background": int((test & (presence == 0)).sum()),
            "presence_cells": int(cell_counts.size), "presence_coords": int(len(set(coords[test_presence]))), "presence_dates": int(len(set(dates[test_presence]))),
            "largest_cell_share": float(cell_counts.iloc[0] / n_pres) if n_pres else np.nan,
            "train_presences_retained": retained, "train_background_retained": int((presence[train] == 0).sum()),
            "presences_outside_test_fold": presences_outside, "buffer_cost": 1 - retained / presences_outside if presences_outside else np.nan,
            "test_outside_training_range_share": out_of_range,
            "contains_focal_cell": bool((cells[test] == FOCAL_CELL).any()), "contains_second_cell": bool((cells[test] == SECOND_CELL).any()),
            "focal_cell_share_of_fold_presences": float((cells[test_presence] == FOCAL_CELL).sum() / n_pres) if n_pres else np.nan,
            "second_cell_share_of_fold_presences": float((cells[test_presence] == SECOND_CELL).sum() / n_pres) if n_pres else np.nan,
        })
    return pd.DataFrame(rows)


def add_criteria(table: pd.DataFrame, loco: bool) -> pd.DataFrame:
    table = table.copy()
    exempt = table["contains_focal_cell"] | loco
    table["F1_presence_cells"] = (table["presence_cells"] >= MIN_PRESENCE_CELLS) | exempt
    table["F2_background"] = table["test_background"] >= MIN_BACKGROUND
    table["F3_buffer_cost"] = table["buffer_cost"] <= MAX_BUFFER_COST
    table["F4_largest_cell_share"] = (table["largest_cell_share"] <= MAX_CELL_SHARE) | exempt
    table["focal_fold_exempt_from_F1_F4"] = table["contains_focal_cell"] & (not loco)
    return table


def verdict(table: pd.DataFrame, loco: bool) -> dict:
    checked = add_criteria(table, loco)
    result = {"F1": bool(checked["F1_presence_cells"].all()), "F3": bool(checked["F3_buffer_cost"].all()), "F4": bool(checked["F4_largest_cell_share"].all())}
    if loco:
        result["F2_strict_per_unit"] = bool(checked["F2_background"].all())
        result["F2_pooled"] = bool(table["test_background"].sum() >= MIN_BACKGROUND)
        result["units_without_background"] = int((table["test_background"] == 0).sum())
        result["feasible_strict"] = result["F1"] and result["F2_strict_per_unit"] and result["F3"] and result["F4"]
        result["feasible"] = result["F1"] and result["F2_pooled"] and result["F3"] and result["F4"]
    else:
        result["F2"] = bool(checked["F2_background"].all())
        result["feasible"] = result["F1"] and result["F2"] and result["F3"] and result["F4"]
    failed = [name for name, ok in (("F1", result["F1"]), ("F2", result.get("F2", result.get("F2_pooled"))), ("F3", result["F3"]), ("F4", result["F4"])) if not ok]
    result["failed_criteria"] = ",".join(failed)
    return result


def select_design(verdicts: pd.DataFrame) -> dict:
    trace = []

    def feasible_buffers(design: str, param: int) -> list[int]:
        part = verdicts[(verdicts["design"] == design) & (verdicts["param"] == param) & verdicts["feasible"]]
        return sorted(int(b) for b in part["buffer_km"])

    for design, params in (("CG", CG_ORDER), ("SB", BLOCK_SIDES)):
        for param in params:
            feasible = feasible_buffers(design, param)
            usable = [b for b in feasible if b >= MIN_SELECTION_BUFFER]
            trace.append({"design": design, "param": param, "feasible_buffers_km": feasible, "usable_buffers_km": usable})
            if usable:
                return {"design": design, "param": param, "buffer_km": max(usable), "reason": "ordered selection rule, Section 7", "trace": trace}
    feasible = feasible_buffers("LOCO", 0)
    trace.append({"design": "LOCO", "param": 0, "feasible_buffers_km": feasible, "usable_buffers_km": feasible})
    if feasible:
        return {"design": "LOCO", "param": 0, "buffer_km": max(feasible), "reason": "fallback: no CG-K or SB-L feasible at a buffer of 2 km or more", "trace": trace}
    return {"design": None, "param": None, "buffer_km": None, "reason": "no design feasible, including the LOCO fallback", "trace": trace}


def main() -> None:
    run = P2Run("F0", ["src/cv_audit_common.py", "src/p2_f0_feasibility.py"])
    run.parameters.update({
        "buffers_km": BUFFERS, "cg_order": CG_ORDER, "block_sides_km": BLOCK_SIDES, "block_folds": BLOCK_FOLDS, "seeds": SEEDS,
        "criteria": {"F1_min_presence_cells": MIN_PRESENCE_CELLS, "F2_min_background": MIN_BACKGROUND, "F3_max_buffer_cost": MAX_BUFFER_COST, "F4_max_cell_share": MAX_CELL_SHARE},
        "min_selection_buffer_km": MIN_SELECTION_BUFFER, "analysis_grid_blob": cc.blob_hash(GRID_PATH),
        "interpretations": ["LOCO F2 is assessed on the pooled test background (the design pools out-of-fold predictions); the strict per-unit result is reported beside it",
                            "seeded replicates start from the presence-bearing cells sorted by identifier and shuffled with numpy default_rng(seed)",
                            "a record is excluded by a buffer when its great-circle distance to any test record is at most B km; B = 0 excludes nothing",
                            "SB-L ties between blocks use fewest presence cells, then lowest fold index; the selection buffer minimum of 2 km applies to SB-L as to CG-K"],
    })
    frame = cc.load_frame(run)
    cells = cell_table(run, frame)
    presence_cells = list(cells.loc[cells["presences"] > 0, "cell"])
    focal = cells.set_index("cell").loc[FOCAL_CELL]
    run.check("twenty_presence_bearing_cells", len(presence_cells) == 20, str(len(presence_cells)))
    run.check("cell_0080_has_60_presences_and_2_background", (int(focal["presences"]), int(focal["background"])) == (60, 2))
    dist = cc.distance_matrix(frame["latitude"], frame["longitude"])
    assign = cells[["cell", "presences", "background", "x", "y"]].copy()
    designs = []
    for k in [4, 5, 6, 8]:
        fold_of_cell = cg_assignment(cells, k)
        assign[f"CG{k}"] = cells["cell"].map(fold_of_cell)
        designs.append(("CG", k, frame["grid_cell_id"].map(fold_of_cell).to_numpy(int)))
    for side in BLOCK_SIDES:
        fold_of_cell, block_of_cell = sb_assignment(cells, side)
        assign[f"block{side}"] = cells["cell"].map(block_of_cell)
        assign[f"SB{side}"] = cells["cell"].map(fold_of_cell)
        designs.append(("SB", side, frame["grid_cell_id"].map(fold_of_cell).to_numpy(int)))
    loco_index = {cell: i for i, cell in enumerate(sorted(presence_cells))}
    loco_vector = frame["grid_cell_id"].map(loco_index).fillna(-1).to_numpy(int)
    assign["LOCO_unit"] = cells["cell"].map(loco_index)
    run.write_csv("cell_assignments.csv", assign)

    counts, verdict_rows = [], []
    for design, param, vector in designs + [("LOCO", 0, loco_vector)]:
        loco = design == "LOCO"
        for buffer_km in BUFFERS:
            table = evaluate(frame, dist, vector, buffer_km)
            if buffer_km == 0 and not loco:
                run.check(f"{design}{param}_test_folds_partition_all_records", int(table["test_presences"].sum()) == 133 and int(table["test_background"].sum()) == 133)
            if buffer_km == 0 and loco:
                run.check("LOCO_units_cover_all_133_presences", int(table["test_presences"].sum()) == 133)
            checked = add_criteria(table, loco)
            counts.append(checked.assign(design=design, param=param, buffer_km=buffer_km))
            verdict_rows.append({"design": design, "param": param, "buffer_km": buffer_km, **verdict(table, loco)})
    fold_counts = pd.concat(counts, ignore_index=True)
    verdicts = pd.DataFrame(verdict_rows)
    run.write_csv("fold_counts.csv", fold_counts)
    run.write_csv("verdicts.csv", verdicts)

    replicate_rows = []
    for k in [4, 5, 6, 8]:
        for seed in SEEDS:
            fold_of_cell = cg_assignment(cells, k, seed)
            vector = frame["grid_cell_id"].map(fold_of_cell).to_numpy(int)
            for buffer_km in BUFFERS:
                replicate_rows.append({"K": k, "seed": seed, "buffer_km": buffer_km, **verdict(evaluate(frame, dist, vector, buffer_km, with_range=False), False)})
    replicates = pd.DataFrame(replicate_rows)
    summary = replicates.groupby(["K", "buffer_km"]).agg(assignments=("feasible", "size"), feasible=("feasible", "sum")).reset_index()
    summary["share_feasible"] = summary["feasible"] / summary["assignments"]
    run.write_csv("replicate_summary.csv", summary)
    run.write_csv("replicate_verdicts.csv", replicates)

    selection = select_design(verdicts)
    run.write_json("selection.json", selection)
    lines = [f"Paper 2 evaluation design, stage F0 run {run.dir.name}", f"HEAD {run.head}", "", "Feasibility (Y = feasible under F1-F4 with the focal-fold exemption; LOCO uses the pooled F2 reading):"]
    matrix = verdicts.assign(mark=np.where(verdicts["feasible"], "Y", "n")).pivot(index=["design", "param"], columns="buffer_km", values="mark")
    lines.append(matrix.to_string())
    strict = verdicts[verdicts["design"] == "LOCO"][["buffer_km", "feasible_strict", "units_without_background", "F3"]]
    lines += ["", "LOCO strict per-unit F2 reading (reported only):", strict.to_string(index=False), "", "Seeded replicates, share of 20 assignments feasible:", summary.pivot(index="K", columns="buffer_km", values="share_feasible").round(2).to_string(), "",
              f"SELECTED: {selection['design']} param={selection['param']} buffer_km={selection['buffer_km']} ({selection['reason']})", "Trace: " + "; ".join(f"{t['design']}{t['param']}: feasible {t['feasible_buffers_km']}" for t in selection["trace"])]
    if selection["design"] is not None:
        d, p, b = selection["design"], selection["param"], selection["buffer_km"]
        chosen = fold_counts[(fold_counts["design"] == d) & (fold_counts["param"] == p) & (fold_counts["buffer_km"] == b)]
        cols = ["fold", "test_presences", "test_background", "presence_cells", "largest_cell_share", "buffer_cost", "test_outside_training_range_share", "contains_focal_cell", "contains_second_cell"]
        lines += ["", "Selected design, per fold:", chosen[cols].round(3).to_string(index=False)]
        vector = loco_vector if d == "LOCO" else dict((f"{x}{y}", v) for x, y, v in designs)[f"{d}{p}"]
        labels = np.where(vector >= 0, vector.astype(str), "training_only")
        run.write_csv("selected_fold_assignment.csv", pd.DataFrame({"record_key": frame["record_key"], "grid_cell_id": frame["grid_cell_id"], "presence": frame["presence"], "fold": labels, "design": d, "param": p, "buffer_km": b}))
    failed = [a["name"] for a in run.assertions if not a["passed"]]
    lines += ["", "Failed non-fatal checks: " + (", ".join(failed) if failed else "none")]
    run.write_text("run_summary.txt", "\n".join(lines))
    unchanged = run.finalize()
    print("\n".join(lines))
    print(f"\nOutput directory: {run.dir}")
    if not unchanged:
        raise SystemExit("STOPPED: protected inputs or existing audit files changed during the run")


if __name__ == "__main__":
    main()
