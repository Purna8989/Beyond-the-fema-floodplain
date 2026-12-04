"""Step 4: tables (outputs/tables) and map (outputs/figures) of flood locations by FEMA class."""
import pandas as pd

import config as C
from common import log

CLASSES = ["High", "Moderate", "Minimal"]
COLORS = {"High": "#1f4e79", "Moderate": "#5fa8d3", "Minimal": "#e8a33d"}


def main():
    d = pd.read_csv(C.DATA / "flood_locations_zones.csv")
    miss = d["fema_class"].isna().sum()
    if miss:
        log(f"WARNING: {miss} locations have no FEMA lookup yet - run 03_fema_zones.py again")
        d = d[d["fema_class"].notna()]
    zd = d["fema_detail"].astype(str).str.startswith("Zone D")   # older lookups: Zone D -> Minimal
    d.loc[zd, "fema_class"] = "Minimal"
    C.TABLES.mkdir(parents=True, exist_ok=True)
    C.FIGS.mkdir(parents=True, exist_ok=True)

    three = d[d["fema_class"].isin(CLASSES)]
    other = d[~d["fema_class"].isin(CLASSES)]

    t = three.groupby("fema_class").agg(flood_locations=("location_id", "size"),
                                        flood_events=("n_events", "sum")).reindex(CLASSES, fill_value=0)
    t["% of locations"] = (100 * t["flood_locations"] / t["flood_locations"].sum()).round(1)
    t["% of events"] = (100 * t["flood_events"] / t["flood_events"].sum()).round(1)
    t.loc["Total"] = [t["flood_locations"].sum(), t["flood_events"].sum(), 100.0, 100.0]
    t[["flood_locations", "flood_events"]] = t[["flood_locations", "flood_events"]].astype(int)
    t.to_csv(C.TABLES / "02_fema_classes.csv")

    bt = three.pivot_table(index="EVENT_TYPE", columns="fema_class", values="location_id",
                           aggfunc="count", fill_value=0).reindex(columns=CLASSES, fill_value=0)
    bt["total"] = bt.sum(axis=1)
    for c in CLASSES:
        bt[f"% {c}"] = (100 * bt[c] / bt["total"]).round(1)
    bt.to_csv(C.TABLES / "03_fema_classes_by_type.csv")

    ot = other["fema_detail"].value_counts().rename_axis("reason").to_frame("flood_locations")
    ot.to_csv(C.TABLES / "04_other_locations.csv")

    counts = pd.read_csv(C.TABLES / "01_flood_counts.csv")
    log("=== Flood events -> flood locations ===")
    log(counts.to_string(index=False))
    log(f"\n=== Flood locations in the 3 FEMA classes ({len(three):,} locations) ===")
    log(t.to_string())
    log("\n=== By flood type (locations, by the type of the first event at each location) ===")
    log(bt.to_string())
    log(f"\n=== Not in the 3 classes: {len(other):,} locations (left out above) ===")
    log(ot.to_string() if len(ot) else "  none")

    try:
        import geopandas as gpd
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        cz = gpd.read_file(C.DATA / "boundary" / C.TIGER_COUNTY_URL.rsplit("/", 1)[-1])
        cz = cz[cz["STATEFP"] == C.STATE_FIPS].to_crs(4326)
        fig, ax = plt.subplots(figsize=(9, 10))
        cz.boundary.plot(ax=ax, color="#bbbbbb", linewidth=0.4)
        for c in ["Minimal", "Moderate", "High"]:
            s = three[three["fema_class"] == c]
            ax.scatter(s["lon"], s["lat"], s=8, color=COLORS[c], label=f"{c} ({len(s):,})", alpha=0.85)
        ax.legend(loc="lower left", fontsize=9, title="FEMA class")
        ax.set_title(f"Georgia flood locations {C.YEAR_START}-{C.YEAR_END} by FEMA flood class")
        ax.set_axis_off()
        fig.savefig(C.FIGS / "map_flood_locations_by_class.png", dpi=170, bbox_inches="tight")
        plt.close(fig)
        log(f"\nFigure saved to {C.FIGS}")
    except Exception as e:
        log(f"(map not drawn: {e})")
    log(f"Tables saved to {C.TABLES}")


if __name__ == "__main__":
    main()
