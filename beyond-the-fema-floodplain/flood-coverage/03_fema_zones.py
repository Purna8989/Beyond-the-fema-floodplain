"""Step 3: FEMA class of every flood location (NFHL web service).
High = A/V zones, Moderate = shaded X, Minimal = unshaded X and Zone D.
Results are cached in data/fema_lookup.csv; re-running retries only failed locations.
"""
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

import config as C
from common import get, log

RANK = ["High", "Moderate", "Minimal", "Other"]


def layer_id(words):
    j = get(C.NFHL_URL, {"f": "json"}).json()
    for lyr in j.get("layers", []):
        if all(w in lyr["name"].lower() for w in words):
            return lyr["id"]
    raise RuntimeError(f"NFHL layer like {words} not found")


def classify(fz, sub, sfha):
    """-> (class, detail)"""
    fz, sub, sfha = str(fz).strip().upper(), str(sub).upper(), str(sfha).upper()
    if "NOT INCLUDED" in fz or fz in ("", "NONE", "NAN"):
        return "Other", "No FEMA map (area not included)"
    if sfha == "T" or re.fullmatch(r"(A|AE|AH|AO|AR|A99|V|VE|A\d+|V\d+|AR/\w+)", fz):
        return "High", fz
    if fz == "X" and "MINIMAL" in sub:
        return "Minimal", "X (unshaded)"
    if fz == "X":
        return "Moderate", f"X (shaded): {sub.title()}"
    if "OPEN WATER" in fz:
        return "Other", "Open water"
    if fz == "D":
        return "Minimal", "Zone D (undetermined, counted as Minimal)"
    return "Other", fz


def lookup(row, lid):
    r = get(f"{C.NFHL_URL}/{lid}/query", {
        "where": "1=1", "geometry": f"{row.lon},{row.lat}", "geometryType": "esriGeometryPoint",
        "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
        "outFields": "FLD_ZONE,ZONE_SUBTY,SFHA_TF", "returnGeometry": "false", "f": "json"})
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"])
    feats = j.get("features", [])
    if not feats:
        return {"location_id": row.location_id, "fema_class": "Other",
                "fema_detail": "No FEMA polygon at the point", "FLD_ZONE": None, "ZONE_SUBTY": None}
    res = []
    for f in feats:
        a = f["attributes"]
        cls, det = classify(a.get("FLD_ZONE"), a.get("ZONE_SUBTY"), a.get("SFHA_TF"))
        res.append((RANK.index(cls), cls, det, a.get("FLD_ZONE"), a.get("ZONE_SUBTY")))
    _, cls, det, fz, sub = min(res, key=lambda t: t[0])
    return {"location_id": row.location_id, "fema_class": cls, "fema_detail": det,
            "FLD_ZONE": fz, "ZONE_SUBTY": sub}


def main():
    fl = pd.read_csv(C.DATA / "flood_locations.csv")
    cache_path = C.DATA / "fema_lookup.csv"
    cache = pd.read_csv(cache_path) if cache_path.exists() else pd.DataFrame(columns=["location_id"])
    todo = fl[~fl["location_id"].isin(cache["location_id"])]
    log(f"Flood locations: {len(fl):,}   already looked up: {len(fl) - len(todo):,}   to do: {len(todo):,}")

    if len(todo):
        lid = layer_id(["flood hazard zones"])
        log(f"FEMA NFHL layer 'Flood Hazard Zones' = {lid}")
        rows, errors = [], 0
        with ThreadPoolExecutor(max_workers=C.WORKERS) as ex:
            futs = {ex.submit(lookup, r, lid): r.location_id for r in todo.itertuples()}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    rows.append(f.result())
                except Exception as e:
                    errors += 1
                    log(f"  location {futs[f]}: {str(e)[:150]}")
                if i % 200 == 0 or i == len(futs):
                    pd.concat([cache, pd.DataFrame(rows)], ignore_index=True).to_csv(cache_path, index=False)
                    log(f"  {i:,}/{len(futs):,} done ({errors} errors)")
        cache = pd.concat([cache, pd.DataFrame(rows)], ignore_index=True)
        cache.to_csv(cache_path, index=False)
        if errors:
            log(f"{errors} locations failed (FEMA busy?) - run this script again to retry only those.")

    # Zone D (flood risk undetermined) is counted as Minimal; also fixes older cached lookups
    zd = cache["FLD_ZONE"].astype(str).str.strip().str.upper().eq("D")
    cache.loc[zd, "fema_class"] = "Minimal"
    cache.loc[zd, "fema_detail"] = "Zone D (undetermined, counted as Minimal)"

    out = fl.merge(cache, on="location_id", how="left")
    out.to_csv(C.DATA / "flood_locations_zones.csv", index=False)
    log(f"\nSaved data/flood_locations_zones.csv")
    log(out["fema_class"].value_counts(dropna=False).to_string())


if __name__ == "__main__":
    main()
