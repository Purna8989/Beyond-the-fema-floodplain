# Beyond the FEMA Floodplain : An automated data pipeline for flood-prediction features across Georgia
<img width="1333" height="94" alt="image" src="https://github.com/user-attachments/assets/325c2820-f640-41a9-b7b8-7dabf369dfb1" />


M.S. Data Science project, Georgia State University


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
