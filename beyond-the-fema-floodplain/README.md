# Beyond the FEMA Floodplain

M.S. Data Science project, Georgia State University
**Purna Chandu Challagulla** · Advisor: Dr. Chetan Tiwari · Committee: Dr. Farhan Tanvir

FEMA's flood maps mark river and coastal flood risk, but most floods recorded in Georgia happen outside
them. This repository has two parts:

| Folder | What it does |
|---|---|
| [`flood-coverage/`](flood-coverage) | Places every recorded flood in Georgia (NOAA, 2008–2025) on FEMA's flood map. **86% of the 1,729 flood locations fall in FEMA's minimal-hazard zone.** |
| [`flood-features/`](flood-features) | An automated data pipeline that computes 19 flood-related features (terrain, hydrology, land surface, buildings, streets, climate, region) for every grid cell of any Georgia county, with statistics and a local website for download. |

Each folder has its own README with the method, how to run it and the data sources.

## Quick start

```bash
# Part 1: FEMA coverage of Georgia floods
cd flood-coverage
pip install -r requirements.txt
python run_all.py

# Part 2: flood feature pipeline
cd ../flood-features
pip install -r requirements.txt
streamlit run pipeline/app.py
```
