"""Folder and method settings for the Georgia flood feature pipeline (standalone project)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
NOAA_DIR = RAW / "noaa"          # NOAA Storm Events details files (downloaded automatically)
FEMA_DIR = RAW / "fema"          # optional local FEMA NFHL shapefiles; otherwise the FEMA web service
BOUNDARY_DIR = RAW / "boundary"  # Census county boundaries (downloaded automatically)
STREAMS_DIR = RAW / "streams"    # optional local NHDPlus HR .gdb; otherwise the USGS NHD web service
ROADS_DIR = RAW / "roads"        # Census TIGER roads (downloaded automatically)
NLCD_DIR = RAW / "nlcd"          # optional local NLCD 2016 GeoTIFFs; otherwise the MRLC web service
DEM_DIR = RAW / "dem"            # USGS 3DEP tiles (downloaded automatically)

NLCD_YEAR = 2016
FEMA_SIZE_KM2 = 2.59             # creeks = channels draining >= 2.59 km2 (1 sq mi)
BREACH_DIST_CELLS = 30           # breach road embankments over culverts up to 300 m (30 x 10 m)
DEPRESSION_MIN_M = 0.15          # low spots: depth >= 0.15 m

for d in (NOAA_DIR, FEMA_DIR, BOUNDARY_DIR, STREAMS_DIR, ROADS_DIR, NLCD_DIR, DEM_DIR):
    d.mkdir(parents=True, exist_ok=True)
