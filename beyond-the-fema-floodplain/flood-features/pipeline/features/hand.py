"""HAND - height above nearest drainage: for every pixel, its height above the creek it drains to
(water followed downhill along D8 flow directions on the breached DEM); creeks = channels draining
>= 2.59 km2 (1 sq mi, the size FEMA normally studies). Mean of the pixels in the cell."""
import numpy as np
NAME, LABEL, CATEGORY, UNIT = "hand", "Height above nearest drainage (HAND)", "Hydrology", "m"
SOURCE = "USGS 3DEP elevation; WhiteboxTools ElevationAboveStream"
RESOLUTIONS = ["10m", "30m"]
VALID = (0, 500)


def compute(ctx, res):
    return ctx.raster_stat(res, "hand", lambda v: float(np.mean(v)))
