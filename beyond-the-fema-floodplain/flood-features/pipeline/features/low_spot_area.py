"""Share of the cell that lies inside a low spot (bowl >= 0.15 m deep, bowls touching a mapped creek
removed): % of pixels with depth > 0."""
import numpy as np
NAME, LABEL, CATEGORY, UNIT = "low_spot_area", "Low-spot area", "Terrain", "%"
SOURCE = "USGS 3DEP elevation 10 m; NHD creeks"
RESOLUTIONS = ["10m"]
VALID = (0, 100)


def compute(ctx, res):
    return ctx.raster_stat(res, "depression", lambda v: 100.0 * float(np.mean(v > 0)))
