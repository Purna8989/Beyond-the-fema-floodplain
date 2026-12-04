"""Low points along roads per km of road. Road elevation is read every 10 m on the 10 m DEM;
a point is a dip if it is lower than its neighbours and the road rises 0.3-3 m on both sides within
50 m (> 3 m is usually a bridge over lower ground). Cells without roads have no value."""
import numpy as np
NAME, LABEL, CATEGORY, UNIT = "road_dips", "Road dips", "Street", "per road km"
SOURCE = "US Census TIGER/Line roads + USGS 3DEP 10 m"
RESOLUTIONS = ["10m"]
VALID = (0, 50)


def compute(ctx, res):
    km = ctx.road_length_km()
    return (ctx.road_dips() / km.replace(0, np.nan)).astype(float)
