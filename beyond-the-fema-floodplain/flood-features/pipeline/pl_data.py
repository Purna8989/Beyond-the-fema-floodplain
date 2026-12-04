"""County inputs: boundary, roads, elevation tiles, creeks, FEMA zones, NOAA floods, NLCD.
Local files are used when they cover the county; otherwise the online sources.
"""
import glob
import math
import re

import geopandas as gpd
import numpy as np
import pandas as pd

import pl_sources
from pl_config import (C, COUNTY_DATA, DEM_PRODUCTS, DEM_URL, FLOOD_MIN_DECIMALS, FLOOD_TYPES,
                       FLOOD_YEAR_END, FLOOD_YEAR_START, SAME_LOCATION_M, STATE_FIPS, TIGER_COUNTY_URL,
                       TIGER_ROADS_URL, TIGER_YEAR, WORK_CRS, log)

download = pl_sources.download


# --- counties
def georgia_counties():
    path = download(TIGER_COUNTY_URL, C.BOUNDARY_DIR / f"tl_{TIGER_YEAR}_us_county.zip")
    g = gpd.read_file(path)
    g = g[g["STATEFP"] == STATE_FIPS][["NAME", "GEOID", "geometry"]]
    return g.sort_values("NAME").reset_index(drop=True)


def county_dir(name):
    d = COUNTY_DATA / name.replace(" ", "_")
    (d / "sources").mkdir(parents=True, exist_ok=True)
    return d


# --- roads
def roads(county_row):
    fips = county_row["GEOID"]
    files = sorted(C.ROADS_DIR.glob(f"tl_*_{fips}_roads*.zip"))
    path = files[0] if files else download(TIGER_ROADS_URL.format(y=TIGER_YEAR, fips=fips),
                                           C.ROADS_DIR / f"tl_{TIGER_YEAR}_{fips}_roads.zip")
    log(f"  roads: {path.name}")
    return gpd.read_file(path)[["geometry"]]


# --- elevation tiles
def dem_tiles(bounds_ll, res):
    """3DEP 1x1 degree tiles covering lon/lat bounds (named by NW corner) for 10m or 30m."""
    _, p = DEM_PRODUCTS[res]
    lon0, lat0, lon1, lat1 = bounds_ll
    paths = []
    for lat in range(math.floor(lat0), math.floor(lat1) + 1):
        for lon in range(math.floor(lon0), math.floor(lon1) + 1):
            t = f"n{lat + 1:02d}w{abs(lon):03d}"
            have = sorted(C.DEM_DIR.rglob(f"USGS_{p}_{t}*.tif"))
            paths.append(have[0] if have else download(DEM_URL.format(p=p, t=t), C.DEM_DIR / f"USGS_{p}_{t}.tif"))
    log(f"  elevation tiles ({res}): {', '.join(x.name for x in paths)}")
    return paths


# --- local NLCD file (if any)
def nlcd_local(kind):
    """kind = 'imperv' or 'landcover' -> local NLCD GeoTIFF for NLCD_YEAR, or None."""
    files = [p for ext in ("*.tif", "*.tiff") for p in C.NLCD_DIR.rglob(ext)]
    year = [p for p in files if str(C.NLCD_YEAR) in p.name]
    if kind == "imperv":
        hit = [p for p in year if re.search(r"imp|fctimp", p.name, re.I)]
    else:
        hit = [p for p in year if re.search(r"land.?cover|lndcov|_lc_|lndcov", p.name, re.I)]
    return sorted(hit)[0] if hit else None


# --- creeks
def creeks(area_utm, utm, cache_dir):
    import pyogrio
    ll = tuple(float(v) for v in gpd.GeoSeries([area_utm], crs=utm).to_crs(4326).total_bounds)
    frames = []
    for gdb in C.STREAMS_DIR.rglob("*.gdb"):
        try:
            if "NHDFlowline" in [l[0] for l in pyogrio.list_layers(gdb)]:
                frames.append(gpd.read_file(gdb, layer="NHDFlowline", bbox=ll).to_crs(utm))
        except Exception as e:
            log(f"  could not read {gdb.name}: {e}")
    cover = 0.0
    if frames:
        s = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=utm)
        s = s.set_geometry(s.geometry.force_2d())
        s = s[s.intersects(area_utm)][["geometry"]]
        cover = s.union_all().envelope.intersection(area_utm).area / area_utm.area if len(s) else 0.0
    if cover >= 0.8:
        log(f"  creeks: local NHDPlus HR ({len(s):,} flowlines)")
        return s
    s = pl_sources.nhd_flowlines(ll, cache_dir / "nhd_flowlines.gpkg").to_crs(utm)
    s = s.set_geometry(s.geometry.force_2d())
    return s[s.intersects(area_utm)][["geometry"]]


# --- FEMA zones -> 3 classes
def fema_class(fz, sub, sfha):
    fz, sub, sfha = str(fz).strip().upper(), str(sub).upper(), str(sfha).upper()
    if "NOT INCLUDED" in fz or fz in ("", "NONE", "NAN"):
        return "Other"
    if sfha == "T" or re.fullmatch(r"(A|AE|AH|AO|AR|A99|V|VE|A\d+|V\d+|AR/\w+)", fz):
        return "High"
    if fz == "X" and "MINIMAL" in sub:
        return "Minimal"
    if fz == "X":
        return "Moderate"
    if fz == "D":                        # flood risk undetermined: counted as Minimal (as in the study)
        return "Minimal"
    return "Other"                       # open water, area not included, ...


def fema_zones(county_ft, cache_dir):
    """FEMA flood-zone polygons for the county with a 'fema' class column (High/Moderate/Minimal/Other)."""
    files, seen = [], set()
    for f in glob.glob(str(C.FEMA_DIR / "**" / "*.shp"), recursive=True):
        if f.lower().endswith("s_fld_haz_ar.shp") and f.lower() not in seen:
            seen.add(f.lower())
            files.append(f)
    parts = []
    for shp in files:
        g = gpd.read_file(shp)
        g.columns = [c.upper() if c != "geometry" else c for c in g.columns]
        g = g.to_crs(WORK_CRS)
        g = g[g.intersects(county_ft)]
        if len(g):
            parts.append(g)
    z = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=WORK_CRS) if parts else None
    cover = (z.geometry.union_all().intersection(county_ft).area / county_ft.area) if z is not None else 0.0
    if cover >= 0.9:
        log(f"  FEMA flood zones: local NFHL files ({cover:.0%} of the county)")
    else:
        ll = tuple(gpd.GeoSeries([county_ft], crs=WORK_CRS).to_crs(4326).total_bounds)
        z = pl_sources.fema_zones(ll, cache_dir / "fema_zones.gpkg").to_crs(WORK_CRS)
        z = z[z.intersects(county_ft)]
    z = z.copy()
    z["fema"] = [fema_class(a, b, c) for a, b, c in
                 zip(z["FLD_ZONE"], z.get("ZONE_SUBTY", ""), z.get("SFHA_TF", ""))]
    z["geometry"] = z.geometry.buffer(0)
    out = z[["fema", "geometry"]].dissolve(by="fema").reset_index()
    out["geometry"] = out.geometry.intersection(county_ft)
    return out


# --- NOAA flood points
def decimals(s):
    s = str(s).strip()
    if s in ("", "nan") or "e" in s.lower() or "." not in s:
        return 0
    return len(s.split(".")[1].rstrip("0"))


def flood_points(county_ft):
    """Flood/Flash Flood points (2008-2025, ≥ 2 decimals) in the county; events within 100 m share a location_id."""
    from scipy.spatial import cKDTree
    have = {int(m.group(1)) for p in C.NOAA_DIR.glob("StormEvents_details-*.csv.gz")
            if (m := re.search(r"_d(\d{4})_c", p.name))}
    if not set(range(FLOOD_YEAR_START, FLOOD_YEAR_END + 1)) <= have:
        log("  downloading NOAA Storm Events files (first time only) ...")
        pl_sources.noaa_details(C.NOAA_DIR, FLOOD_YEAR_START, FLOOD_YEAR_END)
    files = sorted(C.NOAA_DIR.glob("StormEvents_details-*.csv.gz"))
    keep = ["EVENT_ID", "STATE", "YEAR", "EVENT_TYPE", "BEGIN_YEARMONTH", "BEGIN_DAY", "BEGIN_LAT", "BEGIN_LON"]
    df = pd.concat([pd.read_csv(f, dtype=str, usecols=lambda c: c in keep) for f in files], ignore_index=True)
    df = df[(df["STATE"] == "GEORGIA") & df["EVENT_TYPE"].isin(FLOOD_TYPES)].drop_duplicates("EVENT_ID")
    yr = pd.to_numeric(df["YEAR"], errors="coerce")
    df = df[(yr >= FLOOD_YEAR_START) & (yr <= FLOOD_YEAR_END)]
    lat, lon = pd.to_numeric(df["BEGIN_LAT"], errors="coerce"), pd.to_numeric(df["BEGIN_LON"], errors="coerce")
    df = df[lat.notna() & lon.notna() & (lat != 0) & (lon != 0)].copy()
    df["dec"] = np.minimum(df["BEGIN_LAT"].map(decimals), df["BEGIN_LON"].map(decimals))
    df = df[df["dec"] >= FLOOD_MIN_DECIMALS]
    pts = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df["BEGIN_LON"].astype(float),
                                                            df["BEGIN_LAT"].astype(float)), crs=4326)
    pts = pts[pts.to_crs(WORK_CRS).within(county_ft)].copy()
    pts["date"] = pd.to_datetime(pts["BEGIN_YEARMONTH"] + pts["BEGIN_DAY"].str.zfill(2), format="%Y%m%d", errors="coerce")
    pts = pts.sort_values(["date", "EVENT_ID"]).reset_index(drop=True)
    xy = pts.to_crs(5070).geometry
    xy = np.c_[xy.x, xy.y] if len(pts) else np.zeros((0, 2))
    loc = np.full(len(pts), -1)
    if len(pts):
        tree = cKDTree(xy)
        for i in range(len(pts)):
            if loc[i] < 0:
                for j in tree.query_ball_point(xy[i], SAME_LOCATION_M):
                    if loc[j] < 0:
                        loc[j] = i
    pts["location_id"] = loc
    log(f"  NOAA floods in county ({FLOOD_YEAR_START}-{FLOOD_YEAR_END}, {FLOOD_MIN_DECIMALS}+ decimals): "
        f"{len(pts)} events at {pts['location_id'].nunique()} locations")
    return pts[["EVENT_ID", "EVENT_TYPE", "date", "location_id", "geometry"]]


# --- NLCD (local file if it covers the county, else MRLC)
def nlcd(kind, county_utm, utm, src_dir):
    """Path to an NLCD GeoTIFF ('imperv' or 'landcover') for the county; raises if the year cannot be verified."""
    import rasterio
    from rasterio.mask import mask
    local = nlcd_local(kind)
    if local is not None:
        with rasterio.open(local) as src:
            g = gpd.GeoSeries([county_utm], crs=utm).to_crs(src.crs).iloc[0]
            try:
                arr, _ = mask(src, [g], crop=True, filled=False)
                a = arr[0]
                valid = (~np.ma.getmaskarray(a)) & (a.filled(0) != (src.nodata if src.nodata is not None else -1))
                inside = ~np.ma.getmaskarray(a)
                cov = float(valid.sum() / max(inside.sum(), 1)) if inside.any() else 0.0
                # cells outside the raster are not returned by mask: compare with the county area
                px = abs(src.transform.a * src.transform.e)
                cov = min(cov, valid.sum() * px / gpd.GeoSeries([g], crs=src.crs).area.iloc[0])
            except ValueError:
                cov = 0.0
        if cov >= 0.9:
            log(f"  NLCD {kind}: local file {local.name} ({cov:.0%} of the county)")
            return local
    b5070 = tuple(gpd.GeoSeries([county_utm.buffer(1000)], crs=utm).to_crs(5070).total_bounds)
    if not pl_sources.mrlc_year_check(b5070):
        raise RuntimeError(f"MRLC online service ignores the year, so NLCD {C.NLCD_YEAR} cannot be confirmed")
    path = (pl_sources.nlcd_impervious if kind == "imperv" else pl_sources.nlcd_landcover)(b5070, src_dir)
    log(f"  NLCD {kind}: MRLC online ({path.name})")
    return path
