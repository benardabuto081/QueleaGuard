"""Build the Paper 1 release files from the frozen dataset (decision log Entries 036 and 037).

Usage: python src/p1_build_release.py
"""

import shutil
import subprocess
from pathlib import Path

import pandas as pd

DATASET = "data/processed/modelling_dataset_final.csv"
DATASET_BLOB = "60e1fd7654bc20322fdc2c00c32a2ef95d117a87"
LICENCES = "data/processed/record_licences.csv"
GRID = "data/processed/analysis_grid.geojson"
OUT = Path("release/paper1")

KEY = "record_key"
OSM = ["within_scheme_boundary", "dist_to_water_m"]
TERRAIN = ["elevation_m", "slope_deg"]

DICTIONARY = {
    "record_key": ("", "GBIF occurrence key when the data were collected. Some keys no longer resolve."),
    "grid_cell_id": ("", "Analysis grid cell (5.5 km squares, UTM 36S)."),
    "observation_date": ("date", "Date of the GBIF record. Month-only background dates were set to day 01."),
    "presence": ("0/1", "1 = Red-billed Quelea record. 0 = target-group background (another bird species); not an observed absence."),
    "record_type": ("", "presence or pseudo_absence (meaning background)."),
    "latitude": ("degrees, WGS84", "Latitude of the GBIF record."),
    "longitude": ("degrees, WGS84", "Longitude of the GBIF record."),
    "month": ("1-12", "Month of observation_date."),
    "day_of_year": ("1-366", "Day of year of observation_date."),
    "season": ("", "dry_hot (Jan-Feb), long_rains (Mar-May), dry_cool (Jun-Sep), short_rains (Oct-Dec)."),
    "rainfall_7d": ("mm", "CHIRPS 2.0 daily rainfall at the cell centroid, summed over 7 days ending on the observation date."),
    "rainfall_30d": ("mm", "As rainfall_7d, over 30 days."),
    "rainfall_90d": ("mm", "As rainfall_7d, over 91 days (the observation date and the 90 days before it)."),
    "temp_mean_7d": ("degrees C", "Mean of 12:00 UTC ERA5-Land 2 m temperature over 7 days ending on the observation date, at the cell centroid."),
    "dewpoint_mean_7d": ("degrees C", "As temp_mean_7d, for 2 m dewpoint temperature."),
    "wind_mean_7d": ("m/s", "As temp_mean_7d, for 10 m wind speed."),
    "temp_same_day": ("degrees C", "ERA5-Land 2 m temperature at 12:00 UTC on the observation date."),
    "dewpoint_same_day": ("degrees C", "As temp_same_day, for 2 m dewpoint temperature."),
    "wind_same_day": ("m/s", "As temp_same_day, for 10 m wind speed."),
    "ndvi_nearest_composite": ("-1 to 1", "Latest good-quality MOD13Q1.061 NDVI composite starting on or before the observation date, for the grid cell. Composite age is not capped."),
    "ndvi_anomaly": ("-2 to 2", "ndvi_nearest_composite minus the mean good-quality NDVI of that cell for the observation's calendar month, over the whole series."),
    "rice_pct_500m": ("percent", "Share of pixels classed as rice (Jiang et al. 2023 map) within 500 m of the record."),
    "rice_pct_1000m": ("percent", "As rice_pct_500m, within 1000 m."),
    "rice_pct_2000m": ("percent", "As rice_pct_500m, within 2000 m."),
    "dist_to_nearest_rice_m": ("m", "Distance from the record to the nearest rice pixel."),
    "elevation_m": ("m", "CGIAR-CSI SRTM v4.1 elevation at the grid cell centroid."),
    "slope_deg": ("degrees", "Slope at the same pixel."),
    "dist_to_water_m": ("m", "Distance from the grid cell centroid to the nearest HydroRIVERS reach or to Lake Victoria (OpenStreetMap)."),
    "within_scheme_boundary": ("True/False", "Whether the grid cell intersects the OpenStreetMap polygon of the Ahero Irrigation Scheme."),
    "datasetKey": ("", "GBIF dataset the record came from."),
    "license": ("URL", "Licence of the GBIF record."),
    "licence_basis": ("", "record = read from the record; dataset = taken from its dataset because the key no longer resolves."),
}


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def readme(data, licences):
    numeric = data.assign(elevation=data["elevation_m"].astype(float))
    medians = numeric.groupby("presence")["elevation"].median()
    by_licence = licences["license"].value_counts().to_string()
    by_dataset = licences["datasetKey"].value_counts().to_string()
    counts = data["presence"].value_counts()
    return f"""# Red-billed Quelea occurrence dataset, Ahero, Kenya

Version 1.0. Records: {len(data)} ({counts['1']} presence, {counts['0']} target-group background).

## Files

| File | Contents | Licence |
|---|---|---|
| core.csv | Records and features | CC BY-NC 4.0 |
| osm/osm_derived.csv | OpenStreetMap-derived columns | ODbL 1.0 |
| osm/analysis_grid.geojson | Grid cells | ODbL 1.0 |
| terrain/terrain.csv | Elevation and slope | CC BY-NC 4.0, released with permission from CIAT |
| gbif_dataset_counts.csv | Records per GBIF dataset | CC BY-NC 4.0 |
| data_dictionary.csv | Column definitions | CC BY-NC 4.0 |

Join the tables on record_key.

## Read before using

- Presence-only data. Background points are other bird records, so no absence was observed.
- Median elevation is {medians['1']:.0f} m for presences and {medians['0']:.0f} m for background.
  A model can score well by separating low ground from high ground.
- Weather values are single 12:00 UTC readings, not daily means.
- The rice map shows 2023 for records of every year.

## Sources and attribution

- GBIF occurrence records; see the dataset keys and licences below.
- Rainfall: CHIRPS 2.0, Climate Hazards Center (public domain).
- Weather: ERA5-Land, DOI 10.24381/cds.e2161bac. Contains modified Copernicus Climate Change Service information (CC BY 4.0).
- NDVI: MOD13Q1.061, DOI 10.5067/MODIS/MOD13Q1.061, NASA LP DAAC.
- Rice: Jiang et al., DOI 10.5281/zenodo.13729353 (CC BY 4.0).
- Elevation and slope: derived from the CGIAR-CSI SRTM 90m database v4.1 (Jarvis et al. 2008, https://srtm.csi.cgiar.org), with permission from CIAT.
- Rivers: HydroRIVERS (Lehner and Grill 2013, DOI 10.1002/hyp.9740).
- Boundaries and Lake Victoria: (c) OpenStreetMap contributors (ODbL).

## HydroSHEDS statement

This product (dist_to_water_m) incorporates data from the HydroSHEDS version 1 database which is (c) World Wildlife Fund, Inc. (2006-2013) and has been used herein under license. WWF has not evaluated the data as altered and incorporated within this dataset, and therefore gives no warranty regarding its accuracy, completeness, currency or suitability for any particular purpose. Portions of the HydroSHEDS v1 database incorporate data which are the intellectual property rights of (c) USGS (2006-2008), NASA (2000-2005), ESRI (1992-1998), CIAT (2004-2006), UNEP-WCMC (1993), WWF (2004), Commonwealth of Australia (2007), and Her Royal Majesty and the British Crown and are used under license. The HydroSHEDS v1 database and more information are available at https://www.hydrosheds.org. Citation: Lehner, B., Verdin, K., Jarvis, A. (2008). Eos 89(10): 93-94.

## GBIF records by licence

```
{by_licence}
```

## GBIF records by dataset key

```
{by_dataset}
```
"""


def main():
    git("diff", "--quiet", "HEAD", "--", DATASET, LICENCES, GRID)
    if git("rev-parse", f"HEAD:{DATASET}") != DATASET_BLOB:
        raise SystemExit("STOP: the dataset is not the frozen version")

    data = read(DATASET)
    licences = read(LICENCES)
    core = data.drop(columns=OSM + TERRAIN).merge(licences, on=KEY, how="left", validate="one_to_one")
    if core["license"].isna().any() or len(core) != len(data):
        raise SystemExit("STOP: licences do not cover every record exactly once")

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "osm").mkdir(parents=True)
    (OUT / "terrain").mkdir()
    core.to_csv(OUT / "core.csv", index=False)
    data[[KEY] + OSM].to_csv(OUT / "osm" / "osm_derived.csv", index=False)
    data[[KEY] + TERRAIN].to_csv(OUT / "terrain" / "terrain.csv", index=False)
    licences["datasetKey"].value_counts().rename_axis("datasetKey").reset_index(name="count").to_csv(
        OUT / "gbif_dataset_counts.csv", index=False)
    shutil.copy(GRID, OUT / "osm" / "analysis_grid.geojson")

    missing = [c for c in list(data.columns) + list(licences.columns) if c not in DICTIONARY]
    if missing:
        raise SystemExit(f"STOP: columns without a definition: {missing}")
    files = {c: "osm/osm_derived.csv" for c in OSM} | {c: "terrain/terrain.csv" for c in TERRAIN}
    pd.DataFrame(
        [{"column": c, "file": files.get(c, "core.csv"), "unit": u, "definition": d}
         for c, (u, d) in DICTIONARY.items()]
    ).to_csv(OUT / "data_dictionary.csv", index=False)
    (OUT / "README.md").write_text(readme(data, licences), encoding="utf-8")

    joined = read(OUT / "core.csv")
    for path in (OUT / "osm" / "osm_derived.csv", OUT / "terrain" / "terrain.csv"):
        joined = joined.merge(read(path), on=KEY, validate="one_to_one")
    if not joined[list(data.columns)].equals(data):
        raise SystemExit("STOP: the release files do not join back to the frozen dataset")

    print(f"written: {OUT} | records={len(core)} | core columns={core.shape[1]} | rejoin=exact")


if __name__ == "__main__":
    main()
