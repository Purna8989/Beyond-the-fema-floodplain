"""Grid cells over a county (aligned to the 0.01° MRMS grid), clipped to the county,
with FEMA class shares and NOAA flood counts per cell.
"""
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import box

from pl_config import FT2_PER_KM2, WORK_CRS, log


def build(county_ft, fema, floods, step):
    lon0, lat0, lon1, lat1 = gpd.GeoSeries([county_ft], crs=WORK_CRS).to_crs(4326).total_bounds
    rows = range(int(np.floor(lat0 / step + 1e-9)), int(np.floor(lat1 / step + 1e-9)) + 1)
    cols = range(int(np.floor(lon0 / step + 1e-9)), int(np.floor(lon1 / step + 1e-9)) + 1)
    cells = gpd.GeoDataFrame([{"cell_id": f"{r}_{c}"} for r in rows for c in cols],
                             geometry=[box(c * step, r * step, (c + 1) * step, (r + 1) * step) for r in rows for c in cols],
                             crs=4326).to_crs(WORK_CRS)
    cells = cells[cells.intersects(county_ft)].copy()
    cells["geometry"] = cells.geometry.intersection(county_ft)
    cells = cells[~cells.geometry.is_empty].reset_index(drop=True)
    cells["area_km2"] = cells.area / FT2_PER_KM2

    # ---- FEMA class shares
    x = gpd.overlay(cells[["cell_id", "geometry"]], fema, how="intersection", keep_geom_type=True)
    x["km2"] = x.area / FT2_PER_KM2
    sh = x.pivot_table(index="cell_id", columns="fema", values="km2", aggfunc="sum", fill_value=0)
    for k in ["High", "Moderate", "Minimal", "Other"]:
        v = cells["cell_id"].map(sh[k]) if k in sh.columns else 0.0
        cells[f"pct_{k.lower()}"] = (100 * pd.Series(v, index=cells.index).fillna(0) / cells["area_km2"]).clip(0, 100).round(2)

    # ---- floods
    area = dict(zip(cells["cell_id"], cells["area_km2"]))

    def cand(v):
        x = round(v / step, 6)
        if abs(x - round(x)) < 1e-6:
            return [int(round(x)) - 1, int(round(x))]
        return [int(np.floor(x))]

    fl = floods.to_crs(4326).copy()
    fl["cell_id"] = [max((f"{r}_{c}" for r in cand(p.y) for c in cand(p.x)), key=lambda k: area.get(k, -1))
                     for p in fl.geometry]
    cells["flood_events"] = cells["cell_id"].map(fl.groupby("cell_id").size()).fillna(0).astype(int)
    first = fl.sort_values("date").groupby("location_id")["cell_id"].first()      # a location counts once
    cells["flood_locations"] = cells["cell_id"].map(first.value_counts()).fillna(0).astype(int)
    log(f"  grid: {len(cells):,} cells; {int((cells['flood_events'] > 0).sum())} with floods "
        f"({int(cells['flood_events'].sum())} events, {int(cells['flood_locations'].sum())} locations)")
    return cells
