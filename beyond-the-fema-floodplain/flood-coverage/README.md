# Georgia Flood Coverage: do FEMA flood maps capture where floods happen?

Part of the M.S. Data Science project **"Beyond the FEMA Floodplain"**
(Purna Chandu Challagulla, Georgia State University; advisor Dr. Chetan Tiwari, committee Dr. Farhan Tanvir).

This project places every recorded flood in Georgia on FEMA's flood map and counts how many fall in
FEMA's high-, moderate- and minimal-hazard zones.

## Result (Georgia, 2008–2025)

| FEMA class | Zones | Flood locations | Share |
|---|---|---:|---:|
| High | A, AE, AH, AO, AR, A99, V, VE | 196 | 11.3% |
| Moderate | shaded X (0.2% annual chance) | 42 | 2.4% |
| Minimal | unshaded X, plus Zone D (undetermined) | 1,491 | 86.2% |
| **Total** | | **1,729** | 100% |

**86% of Georgia's recorded flood locations fall in FEMA's minimal-hazard zone**, so FEMA's map alone
cannot show where floods happen.

## Method

1. **Flood events.** NOAA Storm Events database, Georgia, event types *Flood* and *Flash Flood*
   (the only flood types with coordinates), full years 2008–2025.
2. **Location quality.** Events whose coordinates have only one decimal place (about 10 km precision)
   are removed and counted.
3. **Similar events.** Events within 100 m of each other are one flood location; the earliest event is kept
   and the number of events at each location is recorded.
4. **FEMA class.** Each flood location is looked up in the FEMA National Flood Hazard Layer web service
   ("Flood Hazard Zones" layer). If a point touches several zones, the highest-risk zone is used.
   Zone D (risk undetermined) is counted as Minimal. Open water and areas with no FEMA map are reported
   separately.

| Filtering step | Count |
|---|---:|
| Flood + Flash Flood events with coordinates | 2,006 |
| Removed: 1-decimal coordinates | 165 |
| Removed: within 100 m of an earlier event | 112 |
| **Flood locations** | **1,729** |

## Run

Requires Python 3.10+.

```bash
pip install -r requirements.txt
python run_all.py
```

or step by step:

```bash
python 01_download_noaa.py     # NOAA Storm Events files 2008-2025 + county boundaries
python 02_prepare_floods.py    # filter, remove 1-decimal points and similar events
python 03_fema_zones.py        # FEMA class for every flood location (resumes if stopped)
python 04_results.py           # tables and map
```

If some FEMA requests fail (the service is sometimes busy), run `03_fema_zones.py` again: it retries only
the failed locations.

## Outputs

| File | Content |
|---|---|
| `outputs/tables/01_flood_counts.csv` | events kept and removed at each step |
| `outputs/tables/02_fema_classes.csv` | flood locations and events in High / Moderate / Minimal |
| `outputs/tables/03_fema_classes_by_type.csv` | the same, split into Flood and Flash Flood |
| `outputs/tables/04_other_locations.csv` | locations outside the three classes |
| `outputs/figures/map_flood_locations_by_class.png` | map of all flood locations by FEMA class |
| `data/flood_locations_zones.csv` | every flood location with its FEMA zone |

## Settings

All settings are in `config.py`: years, event types, the decimal-place rule, the 100 m distance
and the number of parallel FEMA requests.

## Data sources

- NOAA NCEI Storm Events Database: https://www.ncei.noaa.gov/stormevents/
- FEMA National Flood Hazard Layer (web service): https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer
- US Census TIGER/Line county boundaries
