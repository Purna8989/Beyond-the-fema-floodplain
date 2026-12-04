"""Average % of the cell covered by impervious surface (roads, roofs, parking): NLCD fractional
impervious, area-weighted mean of the 30 m pixels (each pixel weighted by its area inside the cell)."""
import numpy as np
NAME, LABEL, CATEGORY, UNIT = "avg_paving", "Average paving", "Land surface", "%"
SOURCE = "NLCD 2016 fractional impervious surface (MRLC)"
RESOLUTIONS = ["30m"]
VALID = (0, 100)


def compute(ctx, res):
    return ctx.weighted(ctx.nlcd("imperv"), lambda v, w: float(np.sum(v * w) / np.sum(w)),
                        valid=lambda v: (v >= 0) & (v <= 100))
