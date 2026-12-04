"""Local website for the flood feature pipeline. Run: streamlit run pipeline/app.py"""
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pl_data  # noqa: E402
from features import ALL as FEATURES, BY_NAME, CATEGORIES  # noqa: E402
from pl_config import GRID_SIZES_KM, OUT, ROOT  # noqa: E402

st.set_page_config(page_title="Georgia Flood Feature Data", layout="wide")
BASE_COLS = ["cell_id", "area_km2", "pct_high", "pct_moderate", "pct_minimal", "pct_other",
             "flood_events", "flood_locations"]
RES_NOTE = {"10m": "10 m (3DEP 1/3 arc-second)", "30m": "30 m", "800m": "about 800 m", "4km": "4 km",
            "exact": "exact (from shapes/lines)", "polygons": "polygons"}


# --- helpers
@st.cache_data(show_spinner="Loading Georgia counties ...")
def county_names():
    return pl_data.georgia_counties()["NAME"].tolist()


def folder(county, size):
    return OUT / county.replace(" ", "_") / f"grid_{size:g}km"


def ready(county, size, name, res):
    f = folder(county, size) / "features"
    return (f / f"{name}__{res}.csv").exists() and (f / f"{name}__{res}.json").exists()


@st.cache_data(show_spinner=False)
def load_cells(path, stamp):
    import geopandas as gpd
    g = gpd.read_file(path).to_crs(4326)
    g["geometry"] = g.geometry.simplify(0.00005, preserve_topology=True)
    return g


@st.cache_data(show_spinner=False)
def load_feature(csv, js, stamp):
    return pd.read_csv(csv), json.loads(Path(js).read_text(encoding="utf-8"))


def run_pipeline(county, size, sel):
    spec = ",".join(f"{n}@{r}" for n, r in sel)
    cmd = [sys.executable, "-u", str(HERE / "pipeline.py"), "--county", county, "--grid", f"{size:g}",
           "--features", spec]
    box, lines = st.empty(), []
    p = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONUNBUFFERED="1"))
    for line in p.stdout:
        lines.append(line.rstrip())
        box.code("\n".join(lines[-30:]), language="text")
    p.wait()
    return "\n".join(lines)


def feature_map(cells, values, f, key):
    import folium
    from branca.colormap import LinearColormap
    from streamlit_folium import st_folium
    g = cells[["cell_id", "flood_events", "geometry"]].copy()
    g["v"] = g["cell_id"].map(dict(zip(values["cell_id"], values[f.NAME])))
    c = g.geometry.union_all().centroid
    m = folium.Map(location=[c.y, c.x], zoom_start=10, tiles="cartodbpositron")
    if f.UNIT == "category":
        classes = sorted(g["v"].dropna().astype(str).unique())
        pal = ["#1C7C8C", "#E8A33D", "#C2523F", "#5B6B73", "#8E6BB0", "#4F9D69", "#B5838D", "#2E86AB"]
        cmap = {k: pal[i % len(pal)] for i, k in enumerate(classes)}
        g["fill"] = g["v"].map(lambda v: cmap.get(str(v), "#dddddd") if pd.notna(v) else "#dddddd")
    else:
        x = pd.to_numeric(g["v"], errors="coerce")
        lo, hi = (np.nanpercentile(x, 2), np.nanpercentile(x, 98)) if x.notna().any() else (0, 1)
        hi = hi if hi > lo else lo + 1e-9
        cm = LinearColormap(["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"], vmin=lo, vmax=hi,
                            caption=f"{f.LABEL} ({f.UNIT})")
        cm.add_to(m)
        g["fill"] = x.map(lambda v: cm(min(max(v, lo), hi)) if pd.notna(v) else "#dddddd")
    g["value"] = g["v"].map(lambda v: v if f.UNIT == "category" or pd.isna(v) else round(float(v), 3)).astype(str)
    folium.GeoJson(
        g[["cell_id", "value", "flood_events", "fill", "geometry"]].to_json(),
        style_function=lambda ft: {"fillColor": ft["properties"]["fill"], "fillOpacity": 0.75,
                                   "color": "white", "weight": 0.3},
        tooltip=folium.GeoJsonTooltip(fields=["cell_id", "value", "flood_events"],
                                      aliases=["Cell", f.LABEL, "Flood events"])).add_to(m)
    st_folium(m, height=480, use_container_width=True, returned_objects=[], key=key)


def histogram(values, f):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    v = values[f.NAME]
    fig, ax = plt.subplots(figsize=(5, 3))
    if f.UNIT == "category":
        v.dropna().astype(str).value_counts().plot.barh(ax=ax, color="#1C7C8C")
        ax.set_xlabel("cells")
    else:
        ax.hist(pd.to_numeric(v, errors="coerce").dropna(), bins=30, color="#1C7C8C", edgecolor="white")
        ax.set_xlabel(f.UNIT)
        ax.set_ylabel("cells")
    ax.set_title(f.LABEL, fontsize=10)
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)


def gpkg_bytes(gdf):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "data.gpkg"
        gdf.to_file(p, driver="GPKG")
        return p.read_bytes()


# --- overview
def overview():
    st.subheader("Features")
    st.write("One value per grid cell (0.5 / 1 / 2 / 5 km cells aligned with the 0.01° NOAA MRMS grid), "
             "computed over the part of the cell inside the county. Every dataset also has reference columns: "
             "% of the cell in FEMA High / Moderate / Minimal flood zones and NOAA flood counts (Flood + Flash Flood, "
             "2008-2025).")
    rows = [{"Category": f.CATEGORY, "Feature": f.LABEL, "Unit": f.UNIT, "Source": f.SOURCE,
             "Available resolutions": ", ".join(RES_NOTE.get(r, r) for r in f.RESOLUTIONS),
             "Definition": " ".join((f.__doc__ or "").split())} for f in FEATURES]
    df = pd.DataFrame(rows)
    for cat in CATEGORIES:
        st.markdown(f"**{cat}**")
        st.dataframe(df[df["Category"] == cat].drop(columns="Category"), use_container_width=True, hide_index=True)
    st.subheader("Reference columns (in every dataset)")
    st.dataframe(pd.DataFrame([
        ["area_km2", "Area of the cell inside the county (km²)"],
        ["pct_high / pct_moderate / pct_minimal / pct_other",
         "% of the cell in FEMA flood classes: High = A, AE, AH, AO, VE; Moderate = shaded X; Minimal = unshaded X; "
         "Other = Zone D, open water, not mapped"],
        ["flood_events", "NOAA Flood + Flash Flood events 2008-2025 in the cell (coordinates with 2+ decimals)"],
        ["flood_locations", "Distinct flood locations (events within 100 m of an earlier one count once)"],
    ], columns=["Column", "Meaning"]), use_container_width=True, hide_index=True)


# --- one category tab
def category_tab(cat, names):
    feats = [f for f in FEATURES if f.CATEGORY == cat]
    c1, c2 = st.columns(2)
    county = c1.selectbox("County", names, index=names.index("Fulton") if "Fulton" in names else 0, key=f"c_{cat}")
    size = c2.selectbox("Grid size", list(GRID_SIZES_KM), index=list(GRID_SIZES_KM).index(1),
                        format_func=lambda s: f"{s:g} km", key=f"g_{cat}")
    chosen = st.multiselect("Features", [f.NAME for f in feats], default=[feats[0].NAME],
                            format_func=lambda n: BY_NAME[n].LABEL, key=f"f_{cat}")
    sel = []
    if chosen:
        cols = st.columns(min(len(chosen), 4))
        for i, n in enumerate(chosen):
            f = BY_NAME[n]
            r = cols[i % len(cols)].selectbox(f"Resolution - {f.LABEL}", f.RESOLUTIONS,
                                              format_func=lambda r: RES_NOTE.get(r, r), key=f"r_{cat}_{n}")
            sel.append((n, r))
    missing = [(n, r) for n, r in sel if not ready(county, size, n, r)]
    label = f"Compute dataset ({len(missing)} to compute)" if missing else "All selected features are ready"
    if st.button(label, type="primary", disabled=not missing, key=f"b_{cat}"):
        st.info("First time for a county can take several minutes (downloads + raster layers). Keep this page open.")
        log = run_pipeline(county, size, missing)
        st.cache_data.clear()
        if any(not ready(county, size, n, r) for n, r in missing):
            st.error("Some features could not be computed - see the log.")
            st.download_button("Download log", log, file_name="pipeline.log", key=f"log_{cat}")

    have = [(n, r) for n, r in sel if ready(county, size, n, r)]
    if not have:
        st.caption("Select features and press Compute dataset.")
        return
    fold = folder(county, size)
    cells = load_cells(str(fold / "cells.gpkg"), (fold / "cells.gpkg").stat().st_mtime)
    base = pd.DataFrame(cells.drop(columns="geometry"))[[c for c in BASE_COLS if c in cells.columns]]

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, r in have:
            csv, js = fold / "features" / f"{n}__{r}.csv", fold / "features" / f"{n}__{r}.json"
            z.writestr(f"{n}__{r}.csv", base.merge(pd.read_csv(csv), on="cell_id").to_csv(index=False))
            z.writestr(f"{n}__{r}_metadata.json", js.read_text(encoding="utf-8"))
    st.download_button(f"Download all selected ({len(have)} features, ZIP)", zbuf.getvalue(),
                       file_name=f"{county}_{size:g}km_{cat.replace(' ', '_')}.zip", key=f"zip_{cat}")

    for n, r in have:
        f = BY_NAME[n]
        csv, js = fold / "features" / f"{n}__{r}.csv", fold / "features" / f"{n}__{r}.json"
        vals, meta = load_feature(str(csv), str(js), csv.stat().st_mtime)
        st.divider()
        st.markdown(f"### {f.LABEL}  ·  {RES_NOTE.get(r, r)}")
        a, b = st.columns([1.1, 1])
        with a:
            st.markdown(f"**Source:** {f.SOURCE}  \n**Resolution:** {RES_NOTE.get(r, r)}  \n**Unit:** {f.UNIT}  \n"
                        f"**How it is computed:** {meta['definition']}  \n"
                        f"**Cell value:** computed over the part of each {size:g} km cell inside {county} County.")
            ck = meta["check"]
            (st.success if ck["status"] == "OK" else st.warning)(
                f"Check: {ck['check']} - {ck['status']}" + (f" ({ck['out_of_range']} cells)" if ck["out_of_range"] else ""))
            stats = {k: v for k, v in meta["stats"].items() if v is not None}
            st.dataframe(pd.DataFrame({"value": list(stats.values())}, index=list(stats)).astype(str),
                         use_container_width=True)
        with b:
            histogram(vals, f)
        feature_map(cells, vals, f, key=f"map_{cat}_{n}_{r}")
        data = base.merge(vals, on="cell_id")
        with st.expander(f"Complete dataset ({len(data):,} cells)"):
            st.dataframe(data.round(4), use_container_width=True, hide_index=True)
        d1, d2 = st.columns(2)
        d1.download_button("Download CSV", data.to_csv(index=False), file_name=f"{county}_{size:g}km_{n}_{r}.csv",
                           key=f"csv_{cat}_{n}_{r}")
        d2.download_button("Download GeoPackage (with cell shapes)",
                           gpkg_bytes(cells.merge(vals, on="cell_id")),
                           file_name=f"{county}_{size:g}km_{n}_{r}.gpkg", key=f"gpkg_{cat}_{n}_{r}")


# --- page
st.title("Georgia Flood Feature Data")
st.caption("Flood-related features for every grid cell of a Georgia county, from public data. "
           "Choose a category, county, features and resolution, compute, and download.")
names = county_names()
tabs = st.tabs(["Overview"] + CATEGORIES)
with tabs[0]:
    overview()
for t, cat in zip(tabs[1:], CATEGORIES):
    with t:
        category_tab(cat, names)
