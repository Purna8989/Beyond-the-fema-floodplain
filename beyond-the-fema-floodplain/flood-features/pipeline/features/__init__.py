"""
Finalized features (19). Each module: NAME, LABEL, CATEGORY, UNIT, SOURCE, RESOLUTIONS, VALID,
docstring = definition, compute(ctx, res).
"""
from . import (annual_rainfall, avg_paving, building_density, ecoregion, elevation, hand, hidden_drainage,
               land_cover, low_spot_area, low_spot_depth, paved_to_lowspot, road_density, road_dips, slope,
               storm_depth, twi)

ALL = [
    elevation, slope, low_spot_depth, low_spot_area,                 # Terrain
    hand, twi, hidden_drainage,                                      # Hydrology
    avg_paving, paved_to_lowspot, *land_cover.FEATURES,              # Land surface
    building_density,                                                # Buildings
    road_density, road_dips,                                         # Street
    annual_rainfall, *storm_depth.FEATURES,                          # Climate
    ecoregion,                                                       # Region
]
BY_NAME = {f.NAME: f for f in ALL}
CATEGORIES = list(dict.fromkeys(f.CATEGORY for f in ALL))
