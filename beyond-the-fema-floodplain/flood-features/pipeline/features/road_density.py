"""Road length per km2: TIGER road centrelines cut exactly at the cell edges.
Divided roads are two lines in TIGER (one per direction), so both directions are counted."""
NAME, LABEL, CATEGORY, UNIT = "road_density", "Road density", "Street", "km/km2"
SOURCE = "US Census TIGER/Line roads"
RESOLUTIONS = ["exact"]
VALID = (0, 100)


def compute(ctx, res):
    return ctx.road_length_km() / ctx.area_km2
