"""Step 2: flood locations from NOAA Flood + Flash Flood events.
Drops 1-decimal coordinates (~10 km); events within 100 m become one location.
"""
import glob

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree

import config as C
from common import log

KEEP = ["EVENT_ID", "EPISODE_ID", "STATE", "YEAR", "EVENT_TYPE", "CZ_NAME",
        "BEGIN_YEARMONTH", "BEGIN_DAY", "BEGIN_LAT", "BEGIN_LON", "BEGIN_LOCATION"]


def decimals(s):
    s = str(s).strip()
    if s in ("", "nan") or "e" in s.lower() or "." not in s:
        return 0
    return len(s.split(".")[1].rstrip("0"))


def main():
    files = sorted(glob.glob(str(C.NOAA_DIR / "StormEvents_details-*.csv.gz")))
    if not files:
        raise SystemExit("Run 01_download_noaa.py first.")
    df = pd.concat([pd.read_csv(f, dtype=str, usecols=lambda c: c in KEEP) for f in files], ignore_index=True)
    counts = []

    def step(label, n, by_type=None):
        row = {"step": label, "count": n}
        if by_type is not None:
            row.update({t: int(by_type.get(t, 0)) for t in C.EVENT_TYPES})
        counts.append(row)
        log(f"  {label:60s} {n:6,}" + ("" if by_type is None else
            "   (" + ", ".join(f"{t}: {int(by_type.get(t, 0)):,}" for t in C.EVENT_TYPES) + ")"))

    df = df[df["STATE"] == C.STATE].drop_duplicates("EVENT_ID")
    yr = pd.to_numeric(df["YEAR"], errors="coerce")
    df = df[(yr >= C.YEAR_START) & (yr <= C.YEAR_END) & df["EVENT_TYPE"].isin(C.EVENT_TYPES)].copy()
    step(f"Flood + Flash Flood events, Georgia {C.YEAR_START}-{C.YEAR_END}", len(df), df["EVENT_TYPE"].value_counts())

    lat = pd.to_numeric(df["BEGIN_LAT"], errors="coerce")
    lon = pd.to_numeric(df["BEGIN_LON"], errors="coerce")
    df = df[lat.notna() & lon.notna() & (lat != 0) & (lon != 0)].copy()
    step("events with coordinates", len(df), df["EVENT_TYPE"].value_counts())

    df["decimals"] = np.minimum(df["BEGIN_LAT"].map(decimals), df["BEGIN_LON"].map(decimals))
    one = df[df["decimals"] < C.MIN_DECIMALS]
    step("  removed: coordinates with only 1 decimal (~10 km)", len(one), one["EVENT_TYPE"].value_counts())
    df = df[df["decimals"] >= C.MIN_DECIMALS].copy()
    step(f"events with {C.MIN_DECIMALS}+ decimal coordinates", len(df), df["EVENT_TYPE"].value_counts())

    # ---- remove similar events (same place within SAME_LOCATION_M)
    df["lat"] = df["BEGIN_LAT"].astype(float)
    df["lon"] = df["BEGIN_LON"].astype(float)
    df["date"] = pd.to_datetime(df["BEGIN_YEARMONTH"] + df["BEGIN_DAY"].str.zfill(2), format="%Y%m%d", errors="coerce")
    df = df.sort_values(["date", "EVENT_ID"]).reset_index(drop=True)
    x, y = Transformer.from_crs(4326, C.DIST_CRS, always_xy=True).transform(df["lon"].to_numpy(), df["lat"].to_numpy())
    tree = cKDTree(np.c_[x, y])
    loc = np.full(len(df), -1)
    for i in range(len(df)):                       # earliest first: it starts a location, neighbours join it
        if loc[i] >= 0:
            continue
        for j in tree.query_ball_point([x[i], y[i]], C.SAME_LOCATION_M):
            if loc[j] < 0:
                loc[j] = i
    df["location_id"] = loc
    agg = df.groupby("location_id").agg(n_events=("EVENT_ID", "size"),
                                        n_flash_flood=("EVENT_TYPE", lambda s: int((s == "Flash Flood").sum())),
                                        n_flood=("EVENT_TYPE", lambda s: int((s == "Flood").sum())),
                                        last_date=("date", "max"))
    locs = df.loc[agg.index].join(agg)            # the earliest event of each location
    step(f"  removed: similar events (within {C.SAME_LOCATION_M} m of an earlier one)", len(df) - len(locs),
         df.loc[~df.index.isin(agg.index), "EVENT_TYPE"].value_counts())
    step("FLOOD LOCATIONS (unique)", len(locs), locs["EVENT_TYPE"].value_counts())
    log(f"  locations with repeated floods: {(locs['n_events'] > 1).sum():,} "
        f"(max {locs['n_events'].max()} events at one location)")

    C.TABLES.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(counts).to_csv(C.TABLES / "01_flood_counts.csv", index=False)
    cols = ["location_id", "EVENT_ID", "EPISODE_ID", "EVENT_TYPE", "date", "last_date", "n_events",
            "n_flood", "n_flash_flood", "lat", "lon", "decimals", "CZ_NAME", "BEGIN_LOCATION"]
    locs[cols].to_csv(C.DATA / "flood_locations.csv", index=False)
    log(f"\nSaved {len(locs):,} flood locations to data/flood_locations.csv")


if __name__ == "__main__":
    main()
