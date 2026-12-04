"""Shared helpers for the feature modules."""
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import shapely
from rasterio.crs import CRS
from rasterio.mask import mask

import pl_data
import pl_sources
from pl_config import SAG_MAX_M, SAG_MIN_M, SAG_WIN, STEP_M, log


class Context:
    """Lazy access to everything a feature needs for one county and grid."""

    def __init__(self, parts_utm, county_utm, utm, county_row, src_dir, terrain_factory, ga_bounds):
        self.parts = parts_utm.reset_index(drop=True)       # columns cell_id, geometry
        self.area_km2 = self.parts.area / 1e6
        self.county, self.utm, self.row = county_utm, utm, county_row
        self.src_dir = src_dir
        self._terrain_factory = terrain_factory
        self.ga_bounds = ga_bounds
        self._terrain, self._cache = {}, {}

    # --- lazy sources
    def terrain(self, res):
        if res not in self._terrain:
            self._terrain[res] = self._terrain_factory(res)
        return self._terrain[res]

    def cached(self, key, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    def nlcd(self, kind):
        return self.cached(f"nlcd_{kind}", lambda: pl_data.nlcd(kind, self.county, self.utm, self.src_dir))

    def roads(self):
        def load():
            r = pl_data.roads(self.row).to_crs(self.utm).explode(index_parts=False)
            r = r[r.geom_type == "LineString"]
            return r[r.intersects(self.county)].reset_index(drop=True)
        return self.cached("roads", load)

    # --- statistics over each cell
    def raster_stat(self, res, layer, fn):
        """fn(values of the pixels whose centre lies in the cell) for a 10/30 m layer."""
        t = self.terrain(res)
        path = t.p(t.ensure(layer))
        out = pd.Series(np.nan, index=self.parts.index, dtype=float)
        with rasterio.open(path) as src:
            nod = src.nodata
            for i, g in self.parts.geometry.items():
                try:
                    arr, _ = mask(src, [g], crop=True, filled=False)
                except ValueError:
                    continue
                v = np.ma.compressed(arr[0]).astype("float64")
                if nod is not None and np.isfinite(nod):
                    v = v[v != nod]
                v = v[np.isfinite(v)]
                if v.size:
                    out.at[i] = fn(v)
        return out

    def weighted(self, path, fn, crs=None, valid=None):
        """Area-weighted statistic of a raster per cell: each pixel weighted by its area inside the cell."""
        out = pd.Series(np.nan, index=self.parts.index, dtype=float)
        with rasterio.open(path) as src:
            rc = src.crs or CRS.from_user_input(crs or "EPSG:4326")
            geoms = self.parts.to_crs(rc.to_wkt()).geometry
            T = src.transform
            for i, g in geoms.items():
                minx, miny, maxx, maxy = g.bounds
                cs, rs = zip(*[~T * (x, y) for x in (minx, maxx) for y in (miny, maxy)])
                c0, r0 = int(np.floor(min(cs))) - 1, int(np.floor(min(rs))) - 1
                win = rasterio.windows.Window(c0, r0, int(np.ceil(max(cs))) + 1 - c0, int(np.ceil(max(rs))) + 1 - r0)
                a = src.read(1, window=win, boundless=True, fill_value=src.nodata if src.nodata is not None else -9999)
                rr, cc = np.mgrid[0:a.shape[0], 0:a.shape[1]]
                x0, y0 = T * (win.col_off + cc.ravel(), win.row_off + rr.ravel())
                x1, y1 = T * (win.col_off + cc.ravel() + 1, win.row_off + rr.ravel() + 1)
                boxes = shapely.box(np.minimum(x0, x1), np.minimum(y0, y1), np.maximum(x0, x1), np.maximum(y0, y1))
                w = shapely.area(shapely.intersection(boxes, g))
                v = a.ravel().astype("float64")
                ok = (w > 0) & np.isfinite(v)
                if src.nodata is not None:
                    ok &= v != src.nodata
                if valid is not None:
                    ok &= valid(v)
                if ok.any():
                    out.at[i] = fn(v[ok], w[ok])
        return out

    def overlay_area(self, polys):
        """Area (m2) of polygons inside each cell."""
        x = gpd.overlay(self.parts[["cell_id", "geometry"]].reset_index().rename(columns={"index": "i"}),
                        polys[["geometry"]], how="intersection", keep_geom_type=True)
        return (x.area.groupby(x["i"]).sum()).reindex(self.parts.index).fillna(0.0)

    # --- roads
    def road_length_km(self):
        def calc():
            x = gpd.overlay(self.roads()[["geometry"]],
                            self.parts[["geometry"]].reset_index().rename(columns={"index": "i"}),
                            how="intersection", keep_geom_type=True)
            return (x.length.groupby(x["i"]).sum() / 1000.0).reindex(self.parts.index).fillna(0.0)
        return self.cached("road_km", calc)

    def road_dips(self):
        """Dips per cell: road height sampled every 10 m; a low point with a 0.3-3 m rise on both sides within 50 m."""
        def calc():
            r = self.roads()
            L = r.length.to_numpy()
            n = np.maximum(np.floor(L / STEP_M).astype(int), 1) + 1
            seg = np.repeat(np.arange(len(r)), n)
            k = np.concatenate([np.arange(m) for m in n]) if len(n) else np.array([], int)
            d = np.minimum(k * STEP_M, np.repeat(L, n))
            pts = shapely.line_interpolate_point(np.asarray(r.geometry.values, dtype=object)[seg], d)
            xy = shapely.get_coordinates(pts)
            dem, tr, _ = self.terrain("10m").read("dem")
            col = np.floor((xy[:, 0] - tr.c) / tr.a).astype(int)
            row = np.floor((xy[:, 1] - tr.f) / tr.e).astype(int)
            inside = (row >= 0) & (row < dem.shape[0]) & (col >= 0) & (col < dem.shape[1])
            z = np.full(len(xy), np.nan)
            z[inside] = dem[row[inside], col[inside]]
            dip = np.zeros(len(xy), bool)
            starts = np.r_[0, np.cumsum(n)[:-1]]
            for s0, m in zip(starts, n):
                zz = z[s0:s0 + m]
                for i in range(1, m - 1):
                    if not np.isfinite(zz[i]) or not (zz[i] < zz[i - 1] and zz[i] <= zz[i + 1]):
                        continue
                    rise = min(np.nanmax(zz[max(0, i - SAG_WIN):i]), np.nanmax(zz[i + 1:i + 1 + SAG_WIN])) - zz[i]
                    if SAG_MIN_M <= rise <= SAG_MAX_M:
                        dip[s0 + i] = True
            g = gpd.GeoDataFrame(geometry=gpd.points_from_xy(xy[dip, 0], xy[dip, 1]), crs=self.utm)
            j = gpd.sjoin(g, self.parts[["geometry"]], predicate="within", how="inner")
            log(f"    roads: {len(r):,} segments, {len(xy):,} points, {int(dip.sum()):,} dips")
            return j.groupby("index_right").size().reindex(self.parts.index).fillna(0.0)
        return self.cached("road_dips", calc)
