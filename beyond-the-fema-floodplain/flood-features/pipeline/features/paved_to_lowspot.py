"""Paved area draining into the cell's most-fed low spot, ln(1 + hectares).
Impervious % is summed along D8 flow paths (= paved area draining through each pixel); the value is
kept only at low-spot pixels (see Deepest low spot); largest value in the cell; log scale."""
import numpy as np
NAME, LABEL, CATEGORY, UNIT = "paved_to_lowspot", "Paved runoff into low spots", "Land surface", "ln(1 + ha)"
SOURCE = "NLCD 2016 impervious + USGS 3DEP 10 m flow paths"
RESOLUTIONS = ["10m"]
VALID = (0, 15)


def compute(ctx, res):
    return np.log1p(ctx.raster_stat(res, "paved_lowspot", lambda v: float(np.max(v))))
