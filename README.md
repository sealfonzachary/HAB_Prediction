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

**Water quality stations (`data/wq_by_station/`)**
The combined file has about 11 million rows from 1,478 stations and 95 parameters, covering 2000 to 2025. Each station gets its own folder with one CSV per year, and each row is a single measurement (station, date, layer, parameter, value, unit). Chlorophyll-a (`CHLA`, in µg/L) is the only chlorophyll parameter, with about 186,500 measurements from 1,020 stations. Besides chlorophyll, the variables I use are WTEMP, SALINITY, DO, TN, TP, SECCHI, TSS, DIN, NH4F, NO3F and PO4F.

**MODIS (`data/modis/`)**
Daily Aqua chlorophyll-a (`chlor_a`, mg/m3) at 4 km resolution, 2002 to 2025. Files are named like `AQUA_MODIS.20161202.L3m.DAY.CHL.chlor_a.4km.nc`. Cloud cover leaves gaps, so on any given day many pixels are empty.

## Short analysis

### The station data

The 1,478 stations are not one network. They come from several monitoring programs, and the station names show which. Two groups do most of the work:

- **Bay Program tributary codes** (TF, RET, LE, WE, WT, ET, EE): 103 stations.
- **Main-stem stations** (CB): 42 stations.

Almost all of these 145 stations have long chlorophyll records. The top ones have a good chlorophyll year in every year from 2000 to 2025, and together they span the whole length of the Bay, from about 37.9°N to 39.35°N. The other groups are mostly short-record or occasional stations. Of the 1,020 stations with chlorophyll, only 233 have at least 15 years with at least 6 samples, and the rest are a mix of programs that sampled for a few years or in one area.

Chlorophyll sampling has been steady over time at around 6,000 to 8,700 measurements a year, even though the total number of stations rose from 283 in 2000 to over 700 by 2023. Most of the new stations were added for other parameters, not chlorophyll. The one visible dip is 2020, with only 4,611 chlorophyll measurements.

Chlorophyll values are strongly skewed:

| Percentile | Chlorophyll (µg/L) |
|---|---|
| Median | 7.4 |
| 75% | 14.2 |
| 90% | 27.2 |
| 95% | 40.7 |
| 99% | 83.8 |
| Max | 1,340 |

A few extreme values pull the mean up, so I use Spearman correlation and medians where I can. It also means the choice of what counts as a "bloom" matters. A threshold near the median-to-75th-percentile range (the salinity zone thresholds are 4 to 12 µg/L) flags a large share of samples, while a cutoff near the 95th percentile (about 40 µg/L) flags far fewer.

### The satellite data

MODIS covers the whole Bay every day on a regular 4 km grid, from 2002 to 2025. Each pixel is an average over roughly 16 square kilometers, so it works well in the open mainstem but poorly in narrow tributaries, where pixels are mixed with land. It only measures chlorophyll, and only near the surface. Clouds remove a lot of days, so it is a daily product with many holes.

### How they compare

The two datasets are good at different things.

- **Stations** give a direct, lab-measured chlorophyll value together with the nutrients, temperature, salinity and clarity around it. The cost is that it comes from a single point, every few weeks.
- **MODIS** gives full spatial coverage and a chance to see a bloom between station visits. The cost is that chlorophyll is estimated from ocean color, which is known to be less reliable in turbid or high-sediment water like the upper Bay and tributaries.

Comparing them is not apples to apples. A station value is a point sample from a particular depth and time, while a MODIS value is a 4 km surface average from a single afternoon overpass, so some disagreement is expected even if both are right. Agreement should also vary by salinity zone, which is why the validation is the first thing to break down by zone.

### Which to use where

- **Stations** for tributaries and shorelines, the turbid upper Bay, anything involving nutrients, oxygen or salinity, long-term trends, and as ground truth for checking the satellite.
- **MODIS** for spatial patterns across the open Bay, filling in the space between stations, seasonal maps, and catching bloom timing between visits.
- **Both together** for prediction: stations supply the drivers (nutrients, temperature, salinity) and the lag relationships, and MODIS supplies the spatial chlorophyll.

### Notes on using the data

- MODIS starts in 2002, so the station chlorophyll from 2000 and 2001 (about 15,000 measurements) can't be compared with it.
- The validation script currently uses 2020, which has the fewest chlorophyll measurements of any year, so a typical year or several years would be a better test.
- The number of matched station and satellite pairs will be much smaller than the 186,500 station measurements, because a same-day match is needed and clouds remove many days.
- Many stations have chlorophyll for only a few years, so the long-record stations are the ones to use for the correlation and lag analyses.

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

