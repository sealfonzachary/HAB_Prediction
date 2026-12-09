# HAB_Prediction

This repo is my capstone work on chlorophyll-a in the Chesapeake Bay, as groundwork for predicting harmful algal blooms. I combine daily MODIS Aqua satellite data with the Chesapeake Bay Program's long-term water quality monitoring to see how chlorophyll varies across the Bay and which water quality variables move before it does.

## Data

The data is too large for GitHub, so it lives on the server (NSF Derecho) and is not in this repo.

```
data/
├── modis/                 daily MODIS Aqua chlorophyll-a, 4 km, 2002-2025
├── wq_by_station/         water quality, one folder per station
│   └── <STATION>/
│       └── <STATION>_<YEAR>.csv
├── stations/              original combined water quality CSV and station metadata
├── salinity_regimes.tif   salinity regime raster used for the seasonal summaries
└── analysis/              station inventory, maps and summary tables
```

**MODIS (`data/modis/`)**
Daily Aqua chlorophyll-a (`chlor_a`, mg/m3) at 4 km resolution, 2002 to 2025. Files are named like `AQUA_MODIS.20161202.L3m.DAY.CHL.chlor_a.4km.nc`. Cloud cover leaves gaps, so on any given day many pixels are empty.

**Water quality (`data/wq_by_station/`)**
One folder for every monitoring station, covering both the main Bay and its tributaries. Each folder has one CSV per year, and most stations have every year from 2000 to 2025. Each row is one measurement (station, date, layer, parameter, value, unit). The variables I use are CHLA, WTEMP, SALINITY, DO, TN, TP, SECCHI, TSS, DIN, NH4F, NO3F and PO4F.

## Scripts

**analyze_wq_stations.py**
Reads the big water quality CSV and summarizes every station, parameter and year. It picks out stations with long, regular chlorophyll records and saves every chlorophyll measurement to its own file.

**data_coverage.py**
Builds the station inventory: for each station, which years have data, which are missing, how many observations there are and which variables were measured. It also adds latitude, longitude and Bay segment. Other scripts use this inventory to keep only stations with enough years.

**data_exploration.py**
A quick sanity check that samples 25 stations and 40 MODIS files. It looks for bad dates, negative values, duplicates and gaps in sampling, and checks that the MODIS files open correctly and have the expected variable.

**modis_inventory.py**
Opens a MODIS file and prints its variables, dimensions and attributes, so I know what the satellite data looks like before running anything heavier.

**salinity_chl-a_map.py**
Crops all the daily MODIS files to the Bay and caches them as one stacked file. It then splits the Bay into four salinity zones (tidal fresh, oligohaline, mesohaline, polyhaline) and makes zone maps, time series of chlorophyll by zone, summer composites and daily maps.

**seasonal_modis_climatology.py**
Averages MODIS chlorophyll over the whole record into winter, spring, summer and fall maps. It also summarizes chlorophyll by season and salinity regime.

**map_stations.py**
Maps the stations with at least 10 years of data, split into main-stem and tributary stations. It also colors each station by its average salinity regime.

**variability_matrix.py**
Computes Spearman correlations between all 12 water quality variables at the long-record stations. It saves the matrix, a heatmap and a ranked list of what correlates most with chlorophyll.

**chla_lag_correlation.py**
Compares chlorophyll with each predictor measured days before or after it (from 30 days after to 90 days before) at the same station. It saves the correlation for each variable and lag, and prints the strongest lag for each variable.

**modis_station_correlation.py**
Checks the satellite against the stations. It matches 2020 surface chlorophyll from the main-stem stations to the nearest pixel on the same day in MODIS, then reports correlation, RMSE, MAE and bias, with a scatter plot.

## MODIS vs Stations

The two datasets are good at different things. The stations give reliable chlorophyll along with the conditions around it (nutrients, temperature, salinity, clarity), but only at fixed points. MODIS covers the whole Bay every day, but it only measures chlorophyll and clouds remove many of the days. Most of the scripts here either check how well the two agree or use each for what it is best at.

Salinity is the main way I organize the Bay. Chlorophyll levels and seasonal patterns differ significantly between the fresh water at the head of the Bay and the saltier water near the mouth, so grouping by salinity zone keeps very different areas from being averaged together.

Since most stations have data for 2000 to 2025, I can use the long-record ones for the correlation and lag analysis without losing much to gaps. The lag results show which variables change before chlorophyll does and by how many days, and those are the variables a bloom prediction model would build on.

