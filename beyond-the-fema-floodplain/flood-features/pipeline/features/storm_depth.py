"""1-hour rainfall depth with a 10-year / 100-year return period (NOAA Atlas 14 Volume 9).
Grids are in 1/1000 inch (converted to mm); area-weighted mean over the cell."""
import numpy as np
import pl_sources

CATEGORY, UNIT = "Climate", "mm"
SOURCE = "NOAA Atlas 14, Volume 9 (Southeastern States), 30 arc-second grids"
RESOLUTIONS = ["800m"]


def make(rp, valid):
    class F:
        pass
    F.NAME, F.LABEL, F.CATEGORY, F.UNIT, F.SOURCE, F.RESOLUTIONS, F.VALID = \
        f"storm_{rp}yr_1h", f"{rp}-year 1-hour rainfall", CATEGORY, UNIT, SOURCE, RESOLUTIONS, valid
    F.__doc__ = __doc__

    def compute(ctx, res):
        return ctx.weighted(pl_sources.atlas14(rp), lambda v, w: float(np.sum(v * w) / np.sum(w)) / 1000 * 25.4,
                            crs="EPSG:4269", valid=lambda v: v > 0)
    F.compute = staticmethod(compute)
    return F


FEATURES = [make(10, (30, 150)), make(100, (50, 250))]
