"""Topographic wetness index ln(a / tan b) (Beven & Kirkby 1979): a = upslope area per unit contour
width (D8, breached DEM), b = slope. High = flat ground that collects water. Mean of the pixels in the cell."""
import numpy as np
NAME, LABEL, CATEGORY, UNIT = "twi", "Wetness index (TWI)", "Hydrology", "index"
SOURCE = "USGS 3DEP elevation; WhiteboxTools WetnessIndex"
RESOLUTIONS = ["10m", "30m"]
VALID = (-5, 40)


def compute(ctx, res):
    return ctx.raster_stat(res, "twi", lambda v: float(np.mean(v)))
