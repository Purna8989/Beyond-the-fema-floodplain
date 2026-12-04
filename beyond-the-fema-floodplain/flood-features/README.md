# Georgia Flood Features: an automated data pipeline for flood-prediction features

Part of the M.S. Data Science project **"Beyond the FEMA Floodplain"**
(Purna Chandu Challagulla, Georgia State University; advisor Dr. Chetan Tiwari, committee Dr. Farhan Tanvir).

FEMA's flood maps miss most of the floods recorded in Georgia (86% of flood locations fall in the
minimal-hazard zone), so researchers need predictive models of where floods happen. Those models need
geospatial features from many public sources, at different resolutions, that are hard to build
for a whole state.

This pipeline does the data collection and preprocessing automatically. A researcher picks a
**Georgia county**, a **grid size** and the **features** they want (each at one of its available
resolutions). The pipeline downloads the data, computes one value per grid cell, and returns every
feature as a dataset with statistics, a range check, a map and documentation. The output is the base
data for feature engineering and flood modelling.

## Features (19 in 7 categories)

| Category | Feature (unit) | How it is computed for each grid cell | Source | Resolutions |
|---|---|---|---|---|
| Terrain | `elevation` (m) | mean ground height | USGS 3DEP | 10 m, 30 m |
| Terrain | `slope` (degrees) | mean slope of every pixel | USGS 3DEP | 10 m, 30 m |
| Terrain | `low_spot_depth` (m) | fill closed depressions to their spill point; depth = filled − ground; keep ≥ 0.15 m; drop bowls touching a mapped creek; maximum in the cell | USGS 3DEP, USGS NHD | 10 m |
| Terrain | `low_spot_area` (%) | share of the cell inside such depressions | USGS 3DEP, USGS NHD | 10 m |
| Hydrology | `hand` (m) | height above nearest drainage: D8 flow on the breached elevation to channels draining ≥ 2.59 km²; cell mean | USGS 3DEP | 10 m, 30 m |
| Hydrology | `twi` (index) | ln(a / tan β), a = specific catchment area, β = slope; cell mean | USGS 3DEP | 10 m, 30 m |
| Hydrology | `hidden_drainage` (km/km²) | length of pixels draining 5 ha – 2.59 km² and more than 50 m from mapped creeks (diagonal steps 14.1 m) ÷ cell area | USGS 3DEP, USGS NHD | 10 m |
| Land surface | `avg_paving` (%) | NLCD % impervious, mean weighted by each pixel's area inside the cell | NLCD 2016 | 30 m |
| Land surface | `paved_to_lowspot` (ln(1 + ha)) | impervious area accumulated along D8 flow paths, read where flow enters low spots; maximum in the cell | NLCD 2016, USGS 3DEP | 10 m |
| Land surface | `pct_developed` (%) | area-weighted share of NLCD classes 21–24 | NLCD 2016 | 30 m |
| Land surface | `pct_forest` (%) | area-weighted share of NLCD classes 41–43 | NLCD 2016 | 30 m |
| Land surface | `pct_water` (%) | area-weighted share of NLCD class 11 | NLCD 2016 | 30 m |
| Buildings | `building_density` (%) | footprint area cut exactly at the cell edges ÷ cell area | Microsoft Building Footprints | exact |
| Street | `road_density` (km/km²) | road centreline length cut exactly at the cell edges ÷ cell area | Census TIGER/Line | exact |
| Street | `road_dips` (per road km) | road height sampled every 10 m; dip = low point with a 0.3–3 m rise on both sides within 50 m | Census TIGER/Line, USGS 3DEP | 10 m |
| Climate | `annual_rainfall` (mm/yr) | mean of the yearly grids 2009–2023, area-weighted over the cell | PRISM | 800 m, 4 km |
| Climate | `storm_10yr_1h` (mm) | 1-hour rainfall expected once in 10 years, area-weighted | NOAA Atlas 14 Vol. 9 | ~800 m |
| Climate | `storm_100yr_1h` (mm) | 1-hour rainfall expected once in 100 years, area-weighted | NOAA Atlas 14 Vol. 9 | ~800 m |
| Region | `ecoregion` (category) | EPA Level IV ecoregion covering the largest share of the cell | US EPA | polygons |

### Edge cases handled
- **Roads across creeks:** the elevation is breached (least-cost, up to 300 m) so road embankments over culverts don't create fake ponds.
- **Water from outside the cell:** flow paths are computed on the county plus a 5 km margin.
- **Cells cut by the county line:** every share and density is computed on the part of the cell inside the county.
- **Coarse rasters:** every pixel is weighted by the exact area it shares with the cell.
- **Checks:** every feature is range-checked, and the land-cover shares must add up to at most 100%.

## Setup

Requires Python 3.10+ and internet access (data are downloaded the first time and cached).

```bash
pip install -r requirements.txt
```

`geopandas` and `rasterio` install most easily with conda:
`conda install -c conda-forge geopandas rasterio`.

## Run

**Website** (opens http://localhost:8501):

```bash
streamlit run pipeline/app.py
```

- **Overview** tab: all categories and features, with source and method.
- **One tab per category:** choose a county, grid size, features and resolution, then compute.
  Each feature shows its source, method, statistics, histogram, map and the full dataset, with
  CSV / GeoPackage / ZIP downloads.

**Command line:**

```bash
python pipeline/pipeline.py --county Fulton --grid 1
python pipeline/pipeline.py --county Cobb --grid 2 --features hand@30m,annual_rainfall@4km
```

Options:
- `--recompute`: recompute the selected features.
- `--rebuild-layers`: rebuild the terrain layers.

The first run for a county downloads elevation and builds the terrain layers, which takes the longest.
Later runs reuse them.

## Outputs

```
outputs/feature_data/<County>/grid_<size>km/
    cells.gpkg / cells.csv           every cell: area, % High / Moderate / Minimal / Other FEMA zone,
                                     NOAA flood events and flood locations (2008-2025)
    features/<feature>__<res>.csv    one value per cell
    features/<feature>__<res>.json   source, definition, statistics, range check
```

## Project structure

```
config.py                 data folders and method constants
pipeline/
    pipeline.py           backend: county + grid + features -> datasets
    app.py                Streamlit website
    pl_config.py          grid sizes, resolutions, thresholds, source URLs
    pl_sources.py         downloads from the public web services
    pl_data.py            counties, roads, creeks, FEMA zones, NOAA floods, land cover
    pl_terrain.py         terrain and flow-path layers (WhiteboxTools)
    pl_grid.py            grid cells, FEMA shares, flood counts
    pl_stats.py           statistics and range checks
    features/             one module per feature (definition, source, method, valid range)
```

## Data sources

| Data | Provider |
|---|---|
| Elevation (3DEP) | U.S. Geological Survey |
| Creeks (National Hydrography Dataset) | U.S. Geological Survey |
| Land cover and impervious surface (NLCD 2016) | Multi-Resolution Land Characteristics Consortium |
| Building footprints | Microsoft |
| Roads and county boundaries (TIGER/Line) | U.S. Census Bureau |
| Annual precipitation | PRISM Climate Group, Oregon State University |
| Rainfall frequency (Atlas 14) | NOAA |
| Level IV ecoregions | U.S. EPA |
| Flood zones (National Flood Hazard Layer) | FEMA |
| Flood events (Storm Events Database) | NOAA NCEI |
