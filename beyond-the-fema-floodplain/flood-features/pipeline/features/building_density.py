"""% of the cell covered by building footprints, computed exactly from the footprint polygons
(footprint area inside the cell / cell area)."""
import pl_sources
NAME, LABEL, CATEGORY, UNIT = "building_density", "Building density", "Buildings", "%"
SOURCE = "Microsoft US Building Footprints (Georgia)"
RESOLUTIONS = ["exact"]
VALID = (0, 100)


def compute(ctx, res):
    import geopandas as gpd
    ll = tuple(gpd.GeoSeries([ctx.county], crs=ctx.utm).to_crs(4326).total_bounds)
    b = pl_sources.buildings(ll, ctx.src_dir / "buildings.gpkg").to_crs(ctx.utm)
    b["geometry"] = b.geometry.buffer(0)             # repair invalid footprints
    return 100.0 * ctx.overlay_area(b) / (ctx.area_km2 * 1e6)
