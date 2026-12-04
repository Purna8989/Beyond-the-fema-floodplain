"""Depth of the deepest low spot (bowl) in the cell: bowls filled to their spill point, depth = filled - ground,
depths >= 0.15 m, bowls touching a mapped creek removed; maximum in the cell (0 = no low spot)."""
import numpy as np
NAME, LABEL, CATEGORY, UNIT = "low_spot_depth", "Deepest low spot", "Terrain", "m"
SOURCE = "USGS 3DEP elevation 10 m; NHD creeks"
RESOLUTIONS = ["10m"]
VALID = (0, 50)


def compute(ctx, res):
    return ctx.raster_stat(res, "depression", lambda v: float(np.max(v)))
