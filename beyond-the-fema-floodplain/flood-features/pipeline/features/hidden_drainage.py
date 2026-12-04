"""Length of small drainage lines not on any creek map, per km2 of the cell.
Drainage line = pixels draining 5 ha to 2.59 km2; removed if within 50 m of a mapped creek (NHD) or of
a channel draining >= 2.59 km2. Length = 10 m per straight step, 14.1 m per diagonal step."""
import numpy as np
NAME, LABEL, CATEGORY, UNIT = "hidden_drainage", "Hidden drainage paths", "Hydrology", "km/km2"
SOURCE = "USGS 3DEP elevation 10 m; NHD creeks"
RESOLUTIONS = ["10m"]
VALID = (0, 200)


def compute(ctx, res):
    m = ctx.raster_stat(res, "hidden_len", lambda v: float(np.sum(v)))
    return m.fillna(0) / 1000.0 / ctx.area_km2
