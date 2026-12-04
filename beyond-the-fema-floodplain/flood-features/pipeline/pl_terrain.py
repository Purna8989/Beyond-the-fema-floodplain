"""Raster layers (10 m or 30 m) for one county + 5 km margin, built on demand and cached."""
import math

import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject
from scipy import ndimage

import pl_data
from pl_config import (BREACH_DIST_M, DEM_PRODUCTS, DEPRESSION_MIN_M, FEMA_SIZE_M2, HIDDEN_MIN_M2, MARGIN_M,
                       NEAR_CREEK_M, NODATA, log)

DIAGONAL = (1, 4, 16, 64)


class Terrain:
    def __init__(self, folder, utm, res, county_utm, src_dir, rebuild=False):
        self.dir = folder / f"terrain_{res}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.utm, self.label = utm, res
        self.res = DEM_PRODUCTS[res][0]
        self.county = county_utm
        self.area = county_utm.buffer(MARGIN_M)
        self.src_dir = src_dir
        self.rebuild = rebuild
        self._done = set()
        self._wbt = None

    # --- helpers
    def p(self, name):
        return str((self.dir / f"{name}.tif").resolve())

    @property
    def wbt(self):
        if self._wbt is None:
            import whitebox
            self._wbt = whitebox.WhiteboxTools()
            self._wbt.set_verbose_mode(False)
        return self._wbt

    def read(self, name):
        with rasterio.open(self.p(self.ensure(name))) as src:
            a = src.read(1).astype("float32")
            if src.nodata is not None:
                a[a == src.nodata] = np.nan
            return a, src.transform, src.profile

    def write(self, name, arr, dtype="float32", nodata=NODATA):
        with rasterio.open(self.p("dem")) as ref:
            prof = {"driver": "GTiff", "width": ref.width, "height": ref.height, "crs": ref.crs,
                    "transform": ref.transform}
        prof.update(dtype=dtype, nodata=nodata, count=1, compress="lzw", tiled=True)
        with rasterio.open(self.p(name), "w", **prof) as out:
            out.write(arr.astype(dtype), 1)

    def cells(self, m2):
        return m2 / self.res ** 2

    # --- build on demand
    def ensure(self, name):
        if name in self._done:
            return name
        if self.rebuild or not (self.dir / f"{name}.tif").exists():
            log(f"  building {self.label} layer: {name}")
            getattr(self, f"_build_{name}")()
            if not (self.dir / f"{name}.tif").exists():
                raise RuntimeError(f"layer {name} was not produced")
        self._done.add(name)
        return name

    def _build_dem(self):  # 3DEP elevation resampled (bilinear) to the UTM grid
        import geopandas as gpd
        minx, miny, maxx, maxy = self.area.bounds
        r = self.res
        w, h = int(np.ceil((maxx - minx) / r)), int(np.ceil((maxy - miny) / r))
        tr = rasterio.transform.from_origin(minx, maxy, r, r)
        dst = np.full((h, w), NODATA, "float32")
        ll = gpd.GeoSeries([self.area], crs=self.utm).to_crs(4326).total_bounds
        for i, tile in enumerate(pl_data.dem_tiles(ll, self.label)):
            with rasterio.open(tile) as src:
                reproject(source=rasterio.band(src, 1), destination=dst, src_transform=src.transform,
                          src_crs=src.crs, src_nodata=src.nodata, dst_transform=tr, dst_crs=self.utm,
                          dst_nodata=NODATA, init_dest_nodata=(i == 0), resampling=Resampling.bilinear)
        prof = {"driver": "GTiff", "width": w, "height": h, "crs": self.utm, "transform": tr, "dtype": "float32",
                "nodata": NODATA, "count": 1, "compress": "lzw", "tiled": True}
        with rasterio.open(self.p("dem"), "w", **prof) as out:
            out.write(dst, 1)

    def _build_breached(self):  # breach road embankments over culverts (least-cost, up to 300 m)
        self.ensure("dem")
        self.wbt.breach_depressions_least_cost(dem=self.p("dem"), output=self.p("breached"),
                                               dist=max(1, round(BREACH_DIST_M / self.res)), fill=True)

    def _build_facc(self):  # D8 flow accumulation (cells)
        self.ensure("breached")
        self.wbt.d8_flow_accumulation(i=self.p("breached"), output=self.p("facc"), out_type="cells")

    def _build_pointer(self):  # D8 flow direction (diagonals: 1, 4, 16, 64)
        self.ensure("breached")
        self.wbt.d8_pointer(dem=self.p("breached"), output=self.p("pointer"))

    def _build_streams(self):  # creeks: cells draining >= 2.59 km2
        self.ensure("facc")
        self.wbt.extract_streams(flow_accum=self.p("facc"), output=self.p("streams"),
                                 threshold=self.cells(FEMA_SIZE_M2), zero_background=True)

    def _build_hand(self):  # height above the creek each cell drains to (m)
        self.ensure("streams")
        self.wbt.elevation_above_stream(dem=self.p("breached"), streams=self.p("streams"), output=self.p("hand"))

    def _build_sca(self):  # specific contributing area
        self.ensure("breached")
        self.wbt.d8_flow_accumulation(i=self.p("breached"), output=self.p("sca"), out_type="specific contributing area")

    def _build_slope(self):  # slope (degrees)
        self.ensure("dem")
        self.wbt.slope(dem=self.p("dem"), output=self.p("slope"), units="degrees")

    def _build_twi(self):  # wetness index ln(sca / tan slope)
        self.ensure("sca")
        self.ensure("slope")
        self.wbt.wetness_index(sca=self.p("sca"), slope=self.p("slope"), output=self.p("twi"))

    def _build_filled(self):  # elevation with every depression filled to its spill point
        self.ensure("dem")
        self.wbt.fill_depressions(dem=self.p("dem"), output=self.p("filled"), fix_flats=False)

    def _build_creeks(self):  # mapped creeks (NHD) rasterized
        dem, tr, _ = self.read("dem")
        s = pl_data.creeks(self.area, self.utm, self.src_dir)
        m = np.zeros(dem.shape, "uint8")
        if len(s):
            m = rasterize(((g, 1) for g in s.geometry if g is not None), out_shape=dem.shape, transform=tr,
                          all_touched=True, dtype="uint8")
        self.write("creeks", m, dtype="uint8", nodata=255)

    def _build_depression(self):  # depression depth (m): filled - DEM, >= 0.15 m, bowls touching a creek removed
        dem, _, _ = self.read("dem")
        filled, _, _ = self.read("filled")
        creek, _, _ = self.read("creeks")
        valid = np.isfinite(dem) & np.isfinite(filled)
        depth = np.where(valid, filled - dem, 0).astype("float32")
        depth[depth < DEPRESSION_MIN_M] = 0
        lab, n = ndimage.label(depth > 0, structure=np.ones((3, 3)))
        touching = np.unique(lab[(np.nan_to_num(creek) > 0) & (lab > 0)])
        depth[np.isin(lab, touching)] = 0
        depth[~valid] = NODATA
        self.write("depression", depth)
        log(f"    {n:,} bowls, {len(touching):,} removed (touch a mapped creek)")

    def _build_hidden_len(self):  # hidden drainage length (m): drains 5 ha - 2.59 km2, > 50 m from creeks
        facc, _, _ = self.read("facc")
        streams, _, _ = self.read("streams")
        creek, _, _ = self.read("creeks")
        ptr, _, _ = self.read("pointer")
        near = (np.nan_to_num(streams) > 0) | (np.nan_to_num(creek) > 0)
        near = ndimage.binary_dilation(near, structure=np.ones((3, 3)), iterations=math.ceil(NEAR_CREEK_M / self.res))
        hidden = (facc >= self.cells(HIDDEN_MIN_M2)) & (facc < self.cells(FEMA_SIZE_M2)) & ~near
        step = np.where(np.isin(np.nan_to_num(ptr).astype(int), DIAGONAL), self.res * math.sqrt(2), self.res)
        self.write("hidden_len", np.where(hidden, step, 0).astype("float32"))

    def _build_imperv(self):  # NLCD impervious % on this grid
        dem, tr, _ = self.read("dem")
        path = pl_data.nlcd("imperv", self.county, self.utm, self.src_dir)
        a = np.full(dem.shape, np.nan, "float32")
        with rasterio.open(path) as src:
            reproject(source=rasterio.band(src, 1), destination=a, src_transform=src.transform, src_crs=src.crs,
                      src_nodata=src.nodata, dst_transform=tr, dst_crs=self.utm, dst_nodata=np.nan,
                      resampling=Resampling.nearest)
        a[(a < 0) | (a > 100)] = np.nan
        self.write("imperv", np.nan_to_num(a, nan=0.0))
        self.write("ones", np.ones(dem.shape, "float32"))
        self.write("zeros", np.zeros(dem.shape, "float32"))

    def _build_imperv_accum(self):  # paved m2 draining through each cell
        self.ensure("breached")
        self.ensure("imperv")
        self.wbt.d8_mass_flux(dem=self.p("breached"), loading=self.p("imperv"), efficiency=self.p("ones"),
                              absorption=self.p("zeros"), output=self.p("imperv_accum"))

    def _build_paved_lowspot(self):  # paved area (ha) draining into each low-spot cell
        dep, _, _ = self.read("depression")
        acc, _, _ = self.read("imperv_accum")
        cell_m2 = self.res ** 2
        # imperv % summed over upslope cells x cell area / 100 = paved m2 ; / 1e4 = ha
        val = np.where(np.nan_to_num(dep) > 0, np.nan_to_num(acc) * cell_m2 / 100.0 / 1e4, 0.0).astype("float32")
        val[~np.isfinite(dep)] = NODATA
        self.write("paved_lowspot", val)
