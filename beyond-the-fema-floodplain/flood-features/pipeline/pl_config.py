"""Pipeline settings (raw-data folders come from config.py)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

# --- folders
COUNTY_DATA = ROOT / "data" / "counties"          # per-county downloads + 10/30 m layers
OUT = ROOT / "outputs" / "feature_data"           # per-county, per-grid datasets (19 features)
ONLINE_DIR = C.RAW / "online"                     # statewide downloads shared by all counties

# --- counties
STATE_FIPS = "13"                                 # Georgia
TIGER_YEAR = 2024
TIGER_COUNTY_URL = f"https://www2.census.gov/geo/tiger/TIGER{TIGER_YEAR}/COUNTY/tl_{TIGER_YEAR}_us_county.zip"
TIGER_ROADS_URL = "https://www2.census.gov/geo/tiger/TIGER{y}/ROADS/tl_{y}_{fips}_roads.zip"

# --- grid
GRID_SIZES_KM = {0.5: 0.005, 1: 0.01, 2: 0.02, 5: 0.05}   # km -> degrees (aligned with MRMS 0.01 deg)
WORK_CRS = "EPSG:2240"                            # Georgia West, ft (overlays)
FT2_PER_KM2 = 10.7639e6

# --- elevation (USGS 3DEP)
DEM_PRODUCTS = {                                  # resolution label -> (metres, 3DEP product code)
    "10m": (10, "13"),                            # 1/3 arc-second
    "30m": (30, "1"),                             # 1 arc-second
}
DEM_URL = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/{p}/TIFF/current/{t}/USGS_{p}_{t}.tif"
MARGIN_M = 5000                  # layers built for the county + 5 km, so inflow at the edges is counted
BREACH_DIST_M = C.BREACH_DIST_CELLS * 10         # breach road embankments over culverts up to 300 m
FEMA_SIZE_M2 = C.FEMA_SIZE_KM2 * 1e6             # creeks = channels draining >= 2.59 km2 (1 sq mi)
HIDDEN_MIN_M2 = 5e4                              # hidden drainage lines drain >= 5 ha ...
NEAR_CREEK_M = 50                                # ... and lie > 50 m from a mapped creek
DEPRESSION_MIN_M = C.DEPRESSION_MIN_M            # low spots: depth >= 0.15 m
NODATA = -9999.0

# --- roads
STEP_M = 10.0                                    # road elevation sampled every 10 m
SAG_MIN_M, SAG_MAX_M, SAG_WIN = 0.3, 3.0, 5      # dip: road rises 0.3-3 m on both sides within +-50 m

# --- online sources
FEMA_NFHL_URL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
NHD_URL = "https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer"
MRLC_WCS = "https://www.mrlc.gov/geoserver/mrlc_{layer}/wcs"
MRLC_IMPERV = "Fractional-Impervious-Surface-Native_conus_year_data"
MRLC_LANDCOVER = "Land-Cover-Native_conus_year_data"
NLCD_YEAR = C.NLCD_YEAR                          # 2016
PRISM_URL = "https://services.nacse.org/prism/data/get/us/{res}/ppt/{year}"
PRISM_RES = ["800m", "4km"]
PRISM_YEARS = range(2009, 2024)                  # annual rainfall = mean of 2009-2023
ATLAS14_URL = "https://hdsc.nws.noaa.gov/pub/hdsc/data/se/se{rp}yr60ma.zip"   # units: 1/1000 inch
BUILDINGS_URL = "https://minedbuildings.z5.web.core.windows.net/legacy/usbuildings-v2/Georgia.geojson.zip"
ECOREGION_URL = "https://dmap-prod-oms-edc.s3.us-east-1.amazonaws.com/ORD/Ecoregions/ga/ga_eco_l4.zip"

# --- flood reference columns (NOAA)
FLOOD_TYPES = ["Flood", "Flash Flood"]
FLOOD_YEAR_START, FLOOD_YEAR_END = 2008, 2025
FLOOD_MIN_DECIMALS = 2
SAME_LOCATION_M = 100


def utm_crs(lon):
    """UTM 16N west of 84 W, 17N east of it (Georgia spans both)."""
    return "EPSG:26916" if lon < -84.0 else "EPSG:26917"


def log(msg=""):
    print(msg, flush=True)
