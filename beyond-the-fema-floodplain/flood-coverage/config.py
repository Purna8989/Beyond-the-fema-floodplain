"""Georgia flood coverage: settings. Change things here, not in the scripts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
NOAA_DIR = DATA / "noaa"
OUT = ROOT / "outputs"
TABLES = OUT / "tables"
FIGS = OUT / "figures"

# ---- flood events (NOAA Storm Events)
NCEI_URL = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
STATE = "GEORGIA"
STATE_FIPS = "13"
EVENT_TYPES = ["Flood", "Flash Flood"]       # the only flood types with coordinates in Georgia
YEAR_START, YEAR_END = 2008, 2025            # full years with good coordinate coverage
MIN_DECIMALS = 2                             # 1-decimal coordinates (~10 km) are excluded and counted

# ---- similar events: flood points within this distance are one flood location (earliest kept)
SAME_LOCATION_M = 100
DIST_CRS = "EPSG:5070"                       # metres (CONUS Albers)

# ---- FEMA National Flood Hazard Layer (web service)
NFHL_URL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
WORKERS = 6                                  # parallel requests to FEMA (be polite)

# ---- county boundaries (for the map)
TIGER_COUNTY_URL = "https://www2.census.gov/geo/tiger/TIGER2024/COUNTY/tl_2024_us_county.zip"
