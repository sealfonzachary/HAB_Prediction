
from pathlib import Path
import re
import warnings

import numpy as np
import pandas as pd
import xarray as xr
import matplotlib.pyplot as plt
import matplotlib.dates as mdates


# ============================================================
# SETTINGS
# ============================================================

MODIS_ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/modis"
)

WQ_ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/wq_by_station"
)

OUTPUT_DIR = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/results/"
    "chla_by_salinity_regime"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

START_DATE = "2002-07-04"
END_DATE = "2025-12-31"

# Maximum number of calendar days to carry a salinity
# measurement forward.
SALINITY_MAX_AGE_DAYS = 30

# Require surface measurements only.
SURFACE_LAYER = "S"

# Rolling average settings.
ROLLING_7_MIN_PERIODS = 4
ROLLING_30_MIN_PERIODS = 15

# ============================================================
# SALINITY REGIMES
# ============================================================

def classify_salinity(salinity):

    if pd.isna(salinity):
        return np.nan

    if salinity < 0.5:
        return "Tidal Fresh"

    elif salinity < 5:
        return "Oligohaline"

    elif salinity <= 18:
        return "Mesohaline"

    else:
        return "Polyhaline"


REGIMES = [
    "Tidal Fresh",
    "Oligohaline",
    "Mesohaline",
    "Polyhaline"
]


# ============================================================
# 1. LOAD CBP SURFACE SALINITY DATA
# ============================================================

print("\nLoading CBP salinity data...")

station_files = sorted(WQ_ROOT.rglob("*.csv"))

if not station_files:
    raise FileNotFoundError(
        f"No CSV files found under {WQ_ROOT}"
    )

salinity_frames = []
station_coordinates = {}

for i, file in enumerate(station_files, start=1):

    try:
        df = pd.read_csv(file, low_memory=False)

        # Normalize column names.
        df.columns = [
            str(c).strip().lower()
            for c in df.columns
        ]

        required = {
            "parameter",
            "sampledate",
            "latitude",
            "longitude",
            "measurevalue"
        }

        if not required.issubset(df.columns):
            continue

        station = file.parent.name

        # Save station coordinates.
        coords = df[
            ["latitude", "longitude"]
        ].apply(pd.to_numeric, errors="coerce").dropna()

        if not coords.empty:
            station_coordinates[station] = (
                coords["latitude"].median(),
                coords["longitude"].median()
            )

        # Only surface salinity observations.
        mask = (
            df["parameter"].astype(str).str.upper().str.strip()
            == "SALINITY"
        )

        if "layer" in df.columns:
            mask &= (
                df["layer"].astype(str).str.upper().str.strip()
                == SURFACE_LAYER
            )
        else:
            raise ValueError(
                f"'layer' column missing in {file}"
            )

        subset = df.loc[
            mask,
            ["sampledate", "measurevalue"]
        ].copy()

        if subset.empty:
            continue

        subset["date"] = pd.to_datetime(
            subset["sampledate"],
            errors="coerce"
        ).dt.normalize()

        subset["salinity"] = pd.to_numeric(
            subset["measurevalue"],
            errors="coerce"
        )

        subset = subset.dropna(
            subset=["date", "salinity"]
        )

        subset = subset[
            (subset["salinity"] >= 0)
            & (subset["date"] >= pd.Timestamp(START_DATE))
            & (subset["date"] <= pd.Timestamp(END_DATE))
        ]

        if not subset.empty:

            subset["station"] = station

            salinity_frames.append(
                subset[["station", "date", "salinity"]]
            )

    except Exception as e:
        print(f"Skipping {file}: {e}")

    if i % 100 == 0:
        print(
            f"Processed {i:,} / {len(station_files):,} "
            "station files"
        )


if not salinity_frames:
    raise RuntimeError(
        "No valid surface salinity observations found. "
        "Check the CSV structure, parameter names, and layer values."
    )

salinity = pd.concat(
    salinity_frames,
    ignore_index=True
)

# Average duplicate measurements at the same station/date.
salinity = (
    salinity.groupby(
        ["station", "date"],
        as_index=False
    )["salinity"]
    .mean()
)

# Keep stations with both salinity data and coordinates.
valid_stations = sorted(
    set(salinity["station"])
    & set(station_coordinates)
)

salinity = salinity[
    salinity["station"].isin(valid_stations)
].copy()

print(f"\nStations with usable salinity: {len(valid_stations)}")
print(f"Salinity observations: {len(salinity):,}")


# ============================================================
# 2. CREATE DAILY SALINITY REGIME ASSIGNMENTS
# ============================================================

print("\nCreating daily salinity classifications...")

all_dates = pd.date_range(
    START_DATE,
    END_DATE,
    freq="D"
)

daily_salinity_frames = []

for station in valid_stations:

    station_data = (
        salinity[salinity["station"] == station]
        .set_index("date")["salinity"]
        .sort_index()
    )

    # Place measurements on daily calendar.
    # Forward-fill only; never use future measurements.
    daily_values = station_data.reindex(all_dates)

    daily_values = daily_values.ffill(
        limit=SALINITY_MAX_AGE_DAYS
    )

    daily = pd.DataFrame({
        "date": all_dates,
        "station": station,
        "salinity": daily_values.values
    })

    daily = daily.dropna(
        subset=["salinity"]
    )

    daily["regime"] = daily["salinity"].apply(
        classify_salinity
    )

    daily_salinity_frames.append(daily)


daily_salinity = pd.concat(
    daily_salinity_frames,
    ignore_index=True
)

daily_salinity = daily_salinity.dropna(
    subset=["regime"]
)

# Save the station/date salinity classifications.
daily_salinity.to_csv(
    OUTPUT_DIR / "station_salinity_regimes.csv",
    index=False
)

print(
    f"Daily station/regime records: "
    f"{len(daily_salinity):,}"
)

# Lookup by date to make MODIS extraction efficient.
salinity_by_date = {
    date: group
    for date, group in daily_salinity.groupby("date")
}


# ============================================================
# 3. FIND MODIS FILES
# ============================================================

print("\nFinding MODIS files...")

modis_files = sorted(
    MODIS_ROOT.glob(
        "AQUA_MODIS.*.L3m.DAY.CHL.chlor_a.4km.nc"
    )
)

if not modis_files:
    raise FileNotFoundError(
        f"No MODIS files found in {MODIS_ROOT}"
    )

file_dates = {}

for file in modis_files:

    match = re.search(
        r"AQUA_MODIS\.(\d{8})",
        file.name
    )

    if match is None:
        continue

    date = pd.to_datetime(
        match.group(1),
        format="%Y%m%d"
    )

    if (
        date >= pd.Timestamp(START_DATE)
        and date <= pd.Timestamp(END_DATE)
    ):
        file_dates[date] = file

print(f"MODIS files found: {len(file_dates):,}")


# ============================================================
# 4. EXTRACT DAILY MODIS CHLOROPHYLL AT CBP STATIONS
# ============================================================

print("\nExtracting MODIS chlorophyll at station locations...")

station_ids = np.array(valid_stations)

station_lats = np.array([
    station_coordinates[s][0]
    for s in station_ids
])

station_lons = np.array([
    station_coordinates[s][1]
    for s in station_ids
])

daily_results = []

for i, (date, file) in enumerate(
    sorted(file_dates.items()),
    start=1
):

    # Only process stations with an available salinity
    # classification on this date.
    day_salinity = salinity_by_date.get(date)

    if day_salinity is None or day_salinity.empty:
        continue

    day_stations = day_salinity["station"].values

    # Map station IDs to their coordinate-array positions.
    station_positions = pd.Index(
        station_ids
    ).get_indexer(day_stations)

    valid_positions = station_positions >= 0

    day_stations = day_stations[valid_positions]
    station_positions = station_positions[valid_positions]

    day_salinity = day_salinity.iloc[
        np.flatnonzero(valid_positions)
    ].copy()

    if len(station_positions) == 0:
        continue

    try:

        with xr.open_dataset(file) as ds:

            if "chlor_a" not in ds:
                continue

            chlor = ds["chlor_a"].squeeze()

            # Match each station to its nearest MODIS pixel.
            extracted = chlor.sel(
                lat=xr.DataArray(
                    station_lats[station_positions],
                    dims="station"
                ),
                lon=xr.DataArray(
                    station_lons[station_positions],
                    dims="station"
                ),
                method="nearest"
            ).values

        extracted = np.asarray(extracted).reshape(-1)

        # Exclude missing and nonpositive chlorophyll.
        valid = (
            np.isfinite(extracted)
            & (extracted > 0)
        )

        if not valid.any():
            continue

        matched = pd.DataFrame({
            "date": date,
            "station": day_stations[valid],
            "regime": day_salinity["regime"].values[valid],
            "salinity": day_salinity["salinity"].values[valid],
            "chlor_a": extracted[valid]
        })

        # One station contributes one value per day.
        # Grouping by regime happens below.
        daily_results.append(matched)

    except Exception as e:
        print(f"Error processing {file.name}: {e}")

    if i % 250 == 0:
        print(
            f"Processed {i:,} / {len(file_dates):,} "
            "MODIS files"
        )


if not daily_results:
    raise RuntimeError(
        "No MODIS station matches were produced. "
        "Check station coordinates and MODIS coordinate names."
    )

matched_data = pd.concat(
    daily_results,
    ignore_index=True
)

matched_data.to_csv(
    OUTPUT_DIR / "daily_station_modis_matches.csv",
    index=False
)

print(
    f"\nValid station-day MODIS matches: "
    f"{len(matched_data):,}"
)


# ============================================================
# 5. CALCULATE DAILY MEANS BY SALINITY REGIME
# ============================================================

print("\nCalculating daily regime statistics...")

daily_stats = (
    matched_data.groupby(
        ["date", "regime"]
    )
    .agg(
        mean_chlorophyll=("chlor_a", "mean"),
        median_chlorophyll=("chlor_a", "median"),
        station_count=("station", "nunique")
    )
    .reset_index()
)

# Number of stations assigned to each regime each day.
assigned_counts = (
    daily_salinity.groupby(
        ["date", "regime"]
    )["station"]
    .nunique()
    .rename("assigned_station_count")
    .reset_index()
)

daily_stats = daily_stats.merge(
    assigned_counts,
    on=["date", "regime"],
    how="left"
)

daily_stats["station_coverage"] = (
    daily_stats["station_count"]
    / daily_stats["assigned_station_count"]
)

# Convert to wide format.
mean_wide = daily_stats.pivot(
    index="date",
    columns="regime",
    values="mean_chlorophyll"
)

median_wide = daily_stats.pivot(
    index="date",
    columns="regime",
    values="median_chlorophyll"
)

count_wide = daily_stats.pivot(
    index="date",
    columns="regime",
    values="station_count"
)

coverage_wide = daily_stats.pivot(
    index="date",
    columns="regime",
    values="station_coverage"
)

# Ensure all four regimes are present.
for regime in REGIMES:

    if regime not in mean_wide.columns:
        mean_wide[regime] = np.nan

    if regime not in median_wide.columns:
        median_wide[regime] = np.nan

    if regime not in count_wide.columns:
        count_wide[regime] = np.nan

    if regime not in coverage_wide.columns:
        coverage_wide[regime] = np.nan


# Reindex to a complete daily calendar.
mean_wide = mean_wide.reindex(all_dates)
median_wide = median_wide.reindex(all_dates)
count_wide = count_wide.reindex(all_dates)
coverage_wide = coverage_wide.reindex(all_dates)

mean_wide = mean_wide[REGIMES]
median_wide = median_wide[REGIMES]
count_wide = count_wide[REGIMES]
coverage_wide = coverage_wide[REGIMES]


# ============================================================
# 6. CALCULATE ROLLING AVERAGES
# ============================================================

rolling_7 = mean_wide.rolling(
    window=7,
    min_periods=ROLLING_7_MIN_PERIODS
).mean()

rolling_30 = mean_wide.rolling(
    window=30,
    min_periods=ROLLING_30_MIN_PERIODS
).mean()


# ============================================================
# 7. CREATE OUTPUT DATAFRAME
# ============================================================

output = pd.DataFrame(index=all_dates)

for regime in REGIMES:

    output[f"{regime}_mean"] = mean_wide[regime]

    output[f"{regime}_median"] = median_wide[regime]

    output[f"{regime}_rolling_7d"] = rolling_7[regime]

    output[f"{regime}_rolling_30d"] = rolling_30[regime]

    output[f"{regime}_station_count"] = count_wide[regime]

    output[f"{regime}_station_coverage"] = coverage_wide[regime]


output.index.name = "date"

output.to_csv(
    OUTPUT_DIR / "daily_chla_regime_rolling.csv"
)

# Also save a compact daily summary.
mean_wide.to_csv(
    OUTPUT_DIR / "daily_chla_by_salinity_regime.csv"
)

print("\nSaved daily CSV files.")


# ============================================================
# 8. PLOT 7-DAY ROLLING AVERAGE
# ============================================================

print("\nCreating figures...")

fig, ax = plt.subplots(figsize=(16, 7))

for regime in REGIMES:

    # Daily mean in background.
    ax.plot(
        mean_wide.index,
        mean_wide[regime],
        alpha=0.13,
        linewidth=0.5
    )

    # Seven-day rolling average.
    ax.plot(
        rolling_7.index,
        rolling_7[regime],
        linewidth=1.5,
        label=regime
    )

ax.set_title(
    "Daily MODIS Chlorophyll-a by Salinity Regime "
    "(7-Day Rolling Average)",
    fontsize=14
)

ax.set_xlabel("Date")
ax.set_ylabel("Chlorophyll-a (mg/m³)")

ax.xaxis.set_major_locator(
    mdates.YearLocator(2)
)

ax.xaxis.set_major_formatter(
    mdates.DateFormatter("%Y")
)

ax.grid(
    True,
    alpha=0.25
)

ax.legend(
    title="Salinity Regime",
    frameon=False
)

fig.tight_layout()

fig.savefig(
    OUTPUT_DIR / "chla_by_salinity_regime_7day.png",
    dpi=300
)

plt.close(fig)


# ============================================================
# 9. PLOT 30-DAY ROLLING AVERAGE
# ============================================================

fig, ax = plt.subplots(figsize=(16, 7))

for regime in REGIMES:

    ax.plot(
        rolling_30.index,
        rolling_30[regime],
        linewidth=1.7,
        label=regime
    )

ax.set_title(
    "Daily MODIS Chlorophyll-a by Salinity Regime "
    "(30-Day Rolling Average)",
    fontsize=14
)

ax.set_xlabel("Date")
ax.set_ylabel("Chlorophyll-a (mg/m³)")

ax.xaxis.set_major_locator(
    mdates.YearLocator(2)
)

ax.xaxis.set_major_formatter(
    mdates.DateFormatter("%Y")
)

ax.grid(
    True,
    alpha=0.25
)

ax.legend(
    title="Salinity Regime",
    frameon=False
)

fig.tight_layout()

fig.savefig(
    OUTPUT_DIR / "chla_by_salinity_regime_30day.png",
    dpi=300
)

plt.close(fig)


# ============================================================
# 10. REPORT RESULTS
# ============================================================

print("\n" + "=" * 60)
print("ANALYSIS COMPLETE")
print("=" * 60)

print("\nOutput directory:")
print(OUTPUT_DIR)

print("\nMean chlorophyll by regime:")

print(
    mean_wide.mean().round(3)
)

print("\nMean station coverage by regime:")

print(
    coverage_wide.mean().round(3)
)

print("\nMean daily station count by regime:")

print(
    count_wide.mean().round(1)
)

print("\nFiles created:")
for file in sorted(OUTPUT_DIR.glob("*")):
    print(file.name)
