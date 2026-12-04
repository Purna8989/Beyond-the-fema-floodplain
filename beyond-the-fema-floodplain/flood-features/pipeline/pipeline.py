"""Compute flood features for one Georgia county and grid size.

example: python pipeline/pipeline.py --county Fulton --grid 1 --features hand@30m,annual_rainfall@4km
outputs: outputs/feature_data/<County>/grid_<size>km/ (cells + one CSV/JSON per feature)
"""
import argparse
import difflib
import json
import sys
import time
import traceback

import pandas as pd

import pl_data
import pl_grid
import pl_stats
import pl_terrain
from features import ALL as FEATURES, BY_NAME
from features._common import Context
from pl_config import GRID_SIZES_KM, OUT, WORK_CRS, log, utm_crs


def resolve_county(names, s):
    s = str(s).strip()
    if s.isdigit() and 1 <= int(s) <= len(names):
        return names[int(s) - 1]
    hit = [n for n in names if n.lower() == s.lower().replace(" county", "")]
    if hit:
        return hit[0]
    sug = difflib.get_close_matches(s.title(), names, n=1)
    raise ValueError(f"County '{s}' not found" + (f" - did you mean {sug[0]}?" if sug else ""))


def parse_features(spec):
    """'all' or 'name[@res],name[@res]' -> list of (name, res)."""
    if not spec or spec == "all":
        return [(f.NAME, f.RESOLUTIONS[0]) for f in FEATURES]
    out = []
    for item in spec.split(","):
        name, _, res = item.strip().partition("@")
        if name not in BY_NAME:
            raise ValueError(f"unknown feature '{name}'. Known: {', '.join(BY_NAME)}")
        res = res or BY_NAME[name].RESOLUTIONS[0]
        if res not in BY_NAME[name].RESOLUTIONS:
            raise ValueError(f"{name}: resolution '{res}' not available ({', '.join(BY_NAME[name].RESOLUTIONS)})")
        out.append((name, res))
    return out


def grid_folder(county, size):
    return OUT / county.replace(" ", "_") / f"grid_{size:g}km"


def run(county, size, selections, recompute=False, rebuild_layers=False):
    t0 = time.time()
    counties = pl_data.georgia_counties()
    county = resolve_county(counties["NAME"].tolist(), county)
    step = GRID_SIZES_KM[size]
    sel = counties[counties["NAME"] == county]
    row = sel.iloc[0]
    utm = utm_crs(float(sel.to_crs(4326).geometry.iloc[0].centroid.x))
    county_ft = sel.to_crs(WORK_CRS).geometry.iloc[0]
    county_utm = sel.to_crs(utm).geometry.iloc[0]
    cdir = pl_data.county_dir(county)
    out = grid_folder(county, size)
    (out / "features").mkdir(parents=True, exist_ok=True)
    log(f"=== {county} County, {size:g} km grid ===")

    # ---- cells + reference columns (once per county and grid)
    if not (out / "cells.gpkg").exists():
        log("\n[cells] grid, FEMA flood-class shares, NOAA floods")
        fema = pl_data.fema_zones(county_ft, cdir / "sources")
        floods = pl_data.flood_points(county_ft)
        cells = pl_grid.build(county_ft, fema, floods, step)
        cells.to_file(out / "cells.gpkg", driver="GPKG")
        pd.DataFrame(cells.drop(columns="geometry")).to_csv(out / "cells.csv", index=False)
    import geopandas as gpd
    cells = gpd.read_file(out / "cells.gpkg")
    log(f"  {len(cells):,} cells")

    ctx = Context(cells.to_crs(utm)[["cell_id", "geometry"]], county_utm, utm, row, cdir / "sources",
                  lambda res: pl_terrain.Terrain(cdir, utm, res, county_utm, cdir / "sources", rebuild_layers),
                  tuple(counties.to_crs(4326).total_bounds))

    # ---- features
    log("\n[features]")
    done, failed = [], []
    for name, res in selections:
        f = BY_NAME[name]
        csv = out / "features" / f"{name}__{res}.csv"
        if csv.exists() and not recompute:
            log(f"  {f.LABEL} ({res}): already computed")
            done.append((name, res))
            continue
        log(f"  {f.LABEL} ({res}) ...")
        try:
            vals = f.compute(ctx, res)
            data = pd.DataFrame({"cell_id": ctx.parts["cell_id"].to_numpy(), name: vals.to_numpy()})
            data.to_csv(csv, index=False)
            meta = {"feature": name, "label": f.LABEL, "category": f.CATEGORY, "unit": f.UNIT,
                    "resolution": res, "source": f.SOURCE, "definition": " ".join((f.__doc__ or "").split()),
                    "county": county, "grid_km": size, "cells": len(data),
                    "stats": pl_stats.describe(data[name]), "check": pl_stats.validate(data[name], f.VALID),
                    "computed": time.strftime("%Y-%m-%d %H:%M")}
            (out / "features" / f"{name}__{res}.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            st, ck = meta["stats"], meta["check"]
            log(f"    done: {st['count']} cells with a value, missing {st['missing_pct']}%  |  check: {ck['status']}"
                + (f" ({ck['out_of_range']} out of range)" if ck["status"] != "OK" else ""))
            done.append((name, res))
        except Exception as e:
            failed.append((name, res, f"{e.__class__.__name__}: {e}"))
            log(f"    FAILED: {e.__class__.__name__}: {str(e)[:300]}")
            if "--debug" in sys.argv:
                traceback.print_exc()

    # ---- land-cover consistency check
    lc = [out / "features" / f"{n}__30m.csv" for n in ("pct_developed", "pct_forest", "pct_water")]
    if all(p.exists() for p in lc):
        s = sum(pd.read_csv(p).iloc[:, 1].fillna(0) for p in lc)
        bad = int((s > 100.5).sum())
        log(f"\n  check: % developed + % forest + % water <= 100 in every cell: {'OK' if bad == 0 else f'WARN ({bad} cells)'}")

    log(f"\nDone in {(time.time() - t0) / 60:.1f} min: {len(done)} features ready, {len(failed)} failed")
    for n, r, msg in failed:
        log(f"  failed: {n} ({r}): {msg[:200]}")
    log(f"Saved to {out}")
    return out, failed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county")
    ap.add_argument("--grid", type=float)
    ap.add_argument("--features", default="all")
    ap.add_argument("--recompute", action="store_true")
    ap.add_argument("--rebuild-layers", action="store_true")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()

    county = a.county
    if not county:
        names = pl_data.georgia_counties()["NAME"].tolist()
        w = max(len(n) for n in names) + 8
        for i in range(0, len(names), 4):
            log("".join(f"{j:3d}. {n}".ljust(w) for j, n in enumerate(names[i:i + 4], start=i + 1)))
        while True:
            try:
                county = resolve_county(names, input("\nSelect a county (name or number): "))
                break
            except ValueError as e:
                log(f"  {e}")
    size = a.grid
    if size is None:
        sizes = list(GRID_SIZES_KM)
        for i, s in enumerate(sizes, 1):
            log(f"  {i}. {s:g} km")
        while size is None:
            s = input("Grid size (number): ").strip()
            size = sizes[int(s) - 1] if s.isdigit() and 1 <= int(s) <= len(sizes) else None
    size = int(size) if float(size) == int(size) else float(size)
    if size not in GRID_SIZES_KM:
        sys.exit(f"Grid size must be one of {list(GRID_SIZES_KM)} km")
    _, failed = run(county, size, parse_features(a.features), a.recompute, a.rebuild_layers)
    sys.exit(1 if failed and len(failed) == len(parse_features(a.features)) else 0)


if __name__ == "__main__":
    main()
