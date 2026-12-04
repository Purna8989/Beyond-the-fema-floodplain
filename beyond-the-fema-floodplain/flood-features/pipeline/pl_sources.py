"""Downloads from public web services. County data cached in data/counties/<County>/sources, statewide data in data/raw/online."""
import io
import math
import time
import zipfile

import numpy as np
import pandas as pd
import geopandas as gpd
import requests

from pl_config import (ATLAS14_URL, BUILDINGS_URL, ECOREGION_URL, FEMA_NFHL_URL, MRLC_IMPERV,
                       MRLC_LANDCOVER, MRLC_WCS, NHD_URL, NLCD_YEAR, ONLINE_DIR, PRISM_URL,
                       PRISM_YEARS, log)

UA = {"User-Agent": "Mozilla/5.0 (georgia-flood-feature-pipeline)"}
TIMEOUT = 180


def get(url, params=None, tries=3, **kw):
    last = None
    for k in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=TIMEOUT, **kw)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        except requests.RequestException as e:
            last = e
        time.sleep(3 * (k + 1))
    raise RuntimeError(f"{url} failed after {tries} tries: {last}")


def download(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 0:
        return path
    log(f"  downloading {url}")
    r = get(url, stream=True)
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    tmp.replace(path)
    return path


def tiles(bounds, step):
    x0, y0, x1, y1 = bounds
    for i in range(math.ceil((x1 - x0) / step)):
        for j in range(math.ceil((y1 - y0) / step)):
            yield (x0 + i * step, y0 + j * step, min(x0 + (i + 1) * step, x1), min(y0 + (j + 1) * step, y1))


# --- ArcGIS REST (FEMA, NHD)
def arcgis_layer(service, words):
    j = get(service, {"f": "json"}).json()
    for lyr in j.get("layers", []):
        if all(w in lyr["name"].lower() for w in words):
            return lyr["id"]
    raise RuntimeError(f"no layer named like {words} in {service}")


def _query_tile(service, layer_id, b, fields, page):
    """All features in one tile, in pages. Raises on a server error."""
    frames, offset = [], 0
    while True:
        r = get(f"{service}/{layer_id}/query", {
            "where": "1=1", "geometry": ",".join(f"{v:.6f}" for v in b),
            "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
            "outFields": fields, "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 6,
            "maxAllowableOffset": 0.000005, "f": "geojson",
            "resultOffset": offset, "resultRecordCount": page}, tries=2)
        g = r.json()
        if "error" in g:
            raise RuntimeError(f"{service}/{layer_id}: {g['error']}")
        feats = g.get("features", [])
        if feats:
            frames.append(gpd.GeoDataFrame.from_features(feats, crs=4326))
        more = g.get("exceededTransferLimit") or g.get("properties", {}).get("exceededTransferLimit")
        if not feats or (len(feats) < page and not more):
            return frames
        offset += len(feats)


def arcgis_features(service, layer_id, bounds_ll, fields, step=0.05, page=200, min_step=0.005):
    """All ArcGIS features in a lon/lat box, fetched in paged tiles; failing tiles are split in 4 and retried."""
    frames, todo, n = [], list(tiles(bounds_ll, step)), 0
    while todo:
        b = todo.pop(0)
        try:
            frames += _query_tile(service, layer_id, b, fields, page)
            n += 1
            if n % 25 == 0:
                log(f"    {n} tiles done, {len(todo)} left")
        except RuntimeError as e:
            w = b[2] - b[0]
            if w / 2 < min_step:
                raise RuntimeError(f"server keeps failing even for a small tile {b}: {e}")
            mx, my = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            todo = [(b[0], b[1], mx, my), (mx, b[1], b[2], my), (b[0], my, mx, b[3]), (mx, my, b[2], b[3])] + todo
            log(f"    tile too heavy for the server - splitting ({w / 2:.4f} deg)")
    if not frames:
        return gpd.GeoDataFrame(geometry=[], crs=4326)
    out = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=4326)
    key = next((c for c in out.columns if c.lower() == "objectid"), None)
    return out.drop_duplicates(subset=key) if key else out


def fema_zones(bounds_ll, cache):
    if cache.exists():
        return gpd.read_file(cache)
    log("  FEMA flood zones from the NFHL web service ...")
    lid = arcgis_layer(FEMA_NFHL_URL, ["flood hazard zones"])
    z = arcgis_features(FEMA_NFHL_URL, lid, bounds_ll, "OBJECTID,FLD_ZONE,ZONE_SUBTY,SFHA_TF")
    if z.empty:
        raise RuntimeError("FEMA NFHL returned no flood zones for this county")
    z.columns = [c.upper() if c != "geometry" else c for c in z.columns]
    z.to_file(cache, driver="GPKG")
    log(f"  FEMA: {len(z):,} flood-zone polygons")
    return z


def nhd_flowlines(bounds_ll, cache):
    if cache.exists():
        return gpd.read_file(cache)
    log("  creeks from the USGS NHD web service ...")
    try:
        lid = arcgis_layer(NHD_URL, ["flowline", "large"])
    except RuntimeError:
        lid = arcgis_layer(NHD_URL, ["flowline"])
    s = arcgis_features(NHD_URL, lid, bounds_ll, "OBJECTID,ftype", step=0.1, page=1000)
    if s.empty:
        raise RuntimeError("NHD returned no flowlines")
    s[["geometry"]].to_file(cache, driver="GPKG")
    log(f"  NHD: {len(s):,} flowlines")
    return s


# --- NLCD (MRLC WCS 1.0.0)
def mrlc(layer, year, bounds_5070, path, tile_m=45000):
    """Mosaic of an MRLC NLCD layer (30 m, EPSG:5070) for the bounds; WCS 1.0.0 in tiles."""
    if path.exists():
        return path
    import rasterio
    from rasterio.warp import Resampling, reproject
    x0, y0, x1, y1 = [round(v / 30) * 30 for v in bounds_5070]
    w, h = int((x1 - x0) / 30), int((y1 - y0) / 30)
    tr = rasterio.transform.from_origin(x0, y1, 30, 30)
    dst = np.full((h, w), 255, "uint8")
    url = MRLC_WCS.format(layer=layer)
    t = f"{year}-01-01T00:00:00.000Z"
    for b in tiles((x0, y0, x1, y1), tile_m):
        r = get(url, {"service": "WCS", "version": "1.0.0", "request": "GetCoverage", "coverage": layer,
                      "crs": "EPSG:5070", "bbox": ",".join(f"{v:.0f}" for v in b), "resx": 30, "resy": 30,
                      "format": "GeoTIFF", "time": t})
        if r.content[:4] not in (b"II*\x00", b"MM\x00*"):
            raise RuntimeError(f"MRLC did not return a GeoTIFF: {r.text[:200]}")
        with rasterio.MemoryFile(r.content) as m, m.open() as src:
            reproject(source=rasterio.band(src, 1), destination=dst, src_transform=src.transform,
                      src_crs=src.crs, src_nodata=src.nodata, dst_transform=tr, dst_crs="EPSG:5070",
                      dst_nodata=255, init_dest_nodata=False, resampling=Resampling.nearest)
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", driver="GTiff", width=w, height=h, count=1, dtype="uint8", nodata=255,
                       crs="EPSG:5070", transform=tr, compress="lzw") as out:
        out.write(dst, 1)
    log(f"  NLCD {layer.split('-Native')[0]} {year}: {w} x {h} cells")
    return path


def mrlc_year_check(bounds_5070):
    """Warn if MRLC ignores the year (1985 and NLCD_YEAR identical)."""
    import rasterio
    cx, cy = (bounds_5070[0] + bounds_5070[2]) / 2, (bounds_5070[1] + bounds_5070[3]) / 2
    b = (cx - 3000, cy - 3000, cx + 3000, cy + 3000)
    arrs = []
    for yr in (1985, NLCD_YEAR):
        r = get(MRLC_WCS.format(layer=MRLC_IMPERV), {
            "service": "WCS", "version": "1.0.0", "request": "GetCoverage", "coverage": MRLC_IMPERV,
            "crs": "EPSG:5070", "bbox": ",".join(f"{v:.0f}" for v in b), "resx": 30, "resy": 30,
            "format": "GeoTIFF", "time": f"{yr}-01-01T00:00:00.000Z"})
        with rasterio.MemoryFile(r.content) as m, m.open() as src:
            arrs.append(src.read(1))
    same = np.array_equal(arrs[0], arrs[1])
    log(f"  NLCD year check: 1985 vs {NLCD_YEAR} {'IDENTICAL - the server ignores the year' if same else 'differ (year is used)'}")
    return not same


def nlcd_impervious(bounds_5070, folder):
    return mrlc(MRLC_IMPERV, NLCD_YEAR, bounds_5070, folder / f"nlcd_impervious_{NLCD_YEAR}.tif")


def nlcd_landcover(bounds_5070, folder):
    return mrlc(MRLC_LANDCOVER, NLCD_YEAR, bounds_5070, folder / f"nlcd_landcover_{NLCD_YEAR}.tif")


# --- PRISM annual rainfall
def prism_mean(georgia_bounds_ll, res="800m"):
    """Mean annual rainfall 2009-2023 (mm) at 800m or 4km, clipped to Georgia; built once per resolution."""
    import rasterio
    from rasterio.windows import from_bounds
    out = ONLINE_DIR / "prism" / f"ppt_mean_{min(PRISM_YEARS)}_{max(PRISM_YEARS)}_{res}_GA.tif"
    if out.exists():
        return out
    total, count, prof = None, None, None
    b = (georgia_bounds_ll[0] - 0.2, georgia_bounds_ll[1] - 0.2, georgia_bounds_ll[2] + 0.2, georgia_bounds_ll[3] + 0.2)
    for yr in PRISM_YEARS:
        z = download(PRISM_URL.format(res=res, year=yr), ONLINE_DIR / "prism" / f"prism_ppt_us_{res}_{yr}.zip")
        names = zipfile.ZipFile(z).namelist()
        grid = next((n for n in names if n.lower().endswith((".tif", ".bil"))), None)
        if grid is None:
            raise RuntimeError(f"no raster in {z.name}: {names}")
        with rasterio.open(f"/vsizip/{z.as_posix()}/{grid}") as src:
            win = from_bounds(*b, transform=src.transform).round_offsets().round_lengths()
            a = src.read(1, window=win, masked=True).astype("float64")
            if total is None:
                total, count = np.zeros(a.shape), np.zeros(a.shape)
                prof = src.profile.copy()
                prof.update(driver="GTiff", width=a.shape[1], height=a.shape[0], dtype="float32",
                            nodata=-9999, transform=src.window_transform(win), compress="lzw", count=1)
                if not src.crs:
                    prof["crs"] = "EPSG:4269"
            total += a.filled(0)
            count += ~np.ma.getmaskarray(a)
    mean = np.where(count > 0, total / np.maximum(count, 1), -9999).astype("float32")
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", **prof) as dst:
        dst.write(mean, 1)
    log(f"  PRISM mean annual rainfall {min(PRISM_YEARS)}-{max(PRISM_YEARS)} ({res}) built for Georgia")
    return out


# --- NOAA Atlas 14
def atlas14(rp):
    z = download(ATLAS14_URL.format(rp=rp), ONLINE_DIR / "atlas14" / f"se{rp}yr60ma.zip")
    names = zipfile.ZipFile(z).namelist()
    grid = next((n for n in names if n.lower().endswith((".asc", ".tif"))), None)
    if grid is None:
        raise RuntimeError(f"no grid in {z.name}: {names}")
    return f"/vsizip/{z.as_posix()}/{grid}"


# --- Microsoft buildings
def buildings(bounds_ll, cache):
    if cache.exists():
        return gpd.read_file(cache)
    z = download(BUILDINGS_URL, ONLINE_DIR / "buildings" / "Georgia.geojson.zip")
    names = zipfile.ZipFile(z).namelist()
    inner = next(n for n in names if n.lower().endswith((".geojson", ".json")))
    log("  reading building footprints for the county (first time can take a few minutes) ...")
    b = gpd.read_file(f"/vsizip/{z.as_posix()}/{inner}", bbox=tuple(bounds_ll))
    b = b[["geometry"]]
    b.to_file(cache, driver="GPKG")
    log(f"  buildings: {len(b):,} footprints")
    return b


# --- EPA ecoregions
def ecoregions():
    z = download(ECOREGION_URL, ONLINE_DIR / "ecoregions" / "ga_eco_l4.zip")
    e = gpd.read_file(z)
    name = next((c for c in e.columns if c.upper() in ("US_L4NAME", "L4_KEY", "NA_L4NAME")), None)
    if name is None:
        raise RuntimeError(f"no Level IV name column in ecoregion file: {list(e.columns)}")
    return e.rename(columns={name: "eco_l4"})[["eco_l4", "geometry"]]



# --- NOAA Storm Events
NCEI_URL = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"


def noaa_details(folder, y0, y1):
    """Download the newest NOAA Storm Events 'details' file for each year y0..y1 (once)."""
    import re
    html = get(NCEI_URL).text
    newest = {}
    for name, y in re.findall(r'href="(StormEvents_details-ftp_v1\.0_d(\d{4})_c\d{8}\.csv\.gz)"', html):
        y = int(y)
        if y0 <= y <= y1 and (y not in newest or name > newest[y]):
            newest[y] = name
    for y in sorted(newest):
        if not list(folder.glob(f"StormEvents_details-ftp_v1.0_d{y}_*.csv.gz")):
            download(NCEI_URL + newest[y], folder / newest[y])
    return sorted(folder.glob("StormEvents_details-*.csv.gz"))
