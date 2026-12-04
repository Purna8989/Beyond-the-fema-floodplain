"""Average ground elevation of the cell (mean of the elevation pixels inside the cell)."""
import numpy as np
NAME, LABEL, CATEGORY, UNIT = "elevation", "Elevation", "Terrain", "m"
SOURCE = "USGS 3DEP elevation (1/3 arc-second for 10 m, 1 arc-second for 30 m)"
RESOLUTIONS = ["10m", "30m"]
VALID = (-10, 1500)


def compute(ctx, res):
    return ctx.raster_stat(res, "dem", lambda v: float(np.mean(v)))
