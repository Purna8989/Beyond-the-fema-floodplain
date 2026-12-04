"""Share of the cell in NLCD land-cover groups (area-weighted 30 m pixels):
developed = classes 21-24, forest = 41-43, open water = 11."""
import numpy as np

CATEGORY, UNIT = "Land surface", "%"
SOURCE = "NLCD 2016 land cover (MRLC)"
RESOLUTIONS = ["30m"]
VALID = (0, 100)
GROUPS = {"pct_developed": ("% developed", (21, 22, 23, 24)),
          "pct_forest": ("% forest", (41, 42, 43)),
          "pct_water": ("% open water", (11,))}


def make(name):
    label, codes = GROUPS[name]

    class F:
        pass
    F.NAME, F.LABEL, F.CATEGORY, F.UNIT, F.SOURCE, F.RESOLUTIONS, F.VALID = \
        name, label, CATEGORY, UNIT, SOURCE, RESOLUTIONS, VALID
    F.__doc__ = __doc__

    def compute(ctx, res):
        return ctx.weighted(ctx.nlcd("landcover"),
                            lambda v, w: 100.0 * float(np.sum(w[np.isin(v, codes)]) / np.sum(w)),
                            valid=lambda v: (v >= 11) & (v <= 95))
    F.compute = staticmethod(compute)
    return F


FEATURES = [make(n) for n in GROUPS]
