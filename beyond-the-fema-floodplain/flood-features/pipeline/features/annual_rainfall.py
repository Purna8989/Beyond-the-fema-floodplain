"""Average yearly rainfall 2009-2023: mean of the 15 PRISM annual precipitation grids, then the
area-weighted mean over the cell (each PRISM pixel weighted by its area inside the cell)."""
import numpy as np
import pl_sources
NAME, LABEL, CATEGORY, UNIT = "annual_rainfall", "Annual rainfall", "Climate", "mm/yr"
SOURCE = "PRISM annual precipitation (Oregon State University)"
RESOLUTIONS = ["800m", "4km"]
VALID = (700, 2600)


def compute(ctx, res):
    path = pl_sources.prism_mean(ctx.ga_bounds, res)
    return ctx.weighted(path, lambda v, w: float(np.sum(v * w) / np.sum(w)), crs="EPSG:4269",
                        valid=lambda v: v >= 0)
