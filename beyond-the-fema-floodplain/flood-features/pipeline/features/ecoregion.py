"""EPA Level IV ecoregion covering the largest area of the cell (a category)."""
import geopandas as gpd
import pl_sources
NAME, LABEL, CATEGORY, UNIT = "ecoregion", "Ecoregion (EPA Level IV)", "Region", "category"
SOURCE = "US EPA Level IV ecoregions of Georgia"
RESOLUTIONS = ["polygons"]
VALID = None


def compute(ctx, res):
    eco = pl_sources.ecoregions().to_crs(ctx.utm)
    parts = ctx.parts.reset_index().rename(columns={"index": "i"})
    x = gpd.overlay(parts[["i", "geometry"]], eco, how="intersection", keep_geom_type=True)
    x["a"] = x.area
    top = x.sort_values("a").groupby("i").tail(1).set_index("i")["eco_l4"]
    return top.reindex(ctx.parts.index)
