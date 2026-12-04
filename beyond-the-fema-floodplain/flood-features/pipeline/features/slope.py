"""Average ground slope of the cell (WhiteboxTools slope in degrees, mean of the pixels in the cell)."""
import numpy as np
NAME, LABEL, CATEGORY, UNIT = "slope", "Slope", "Terrain", "degrees"
SOURCE = "USGS 3DEP elevation"
RESOLUTIONS = ["10m", "30m"]
VALID = (0, 90)


def compute(ctx, res):
    return ctx.raster_stat(res, "slope", lambda v: float(np.mean(v)))
