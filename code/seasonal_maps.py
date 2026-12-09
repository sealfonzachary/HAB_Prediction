
from pathlib import Path
import re

import numpy as np
import pandas as pd
import xarray as xr
import matplotlib.pyplot as plt

# =====================================================
# SETTINGS
# =====================================================

MODIS_ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/modis"
)

OUTPUT_DIR = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/results/modis_seasonal_annual"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Chesapeake Bay bounds
MIN_LON = -77.8
MAX_LON = -75.5
MIN_LAT = 36.5
MAX_LAT = 40.5

# Require at least this many observations
# per pixel before displaying it on seasonal maps
MIN_SEASON_OBS = 10

# =====================================================
# FIND MODIS FILES
# =====================================================

files = sorted(
    MODIS_ROOT.glob(
        "AQUA_MODIS.*.L3m.DAY.CHL.chlor_a.4km.nc"
    )
)

print(f"Found {len(files):,} MODIS files.")

if not files:
    raise RuntimeError("No MODIS files found.")

# =====================================================
# INITIALIZE ARRAYS
# =====================================================

seasons = [
    "Winter",
    "Spring",
    "Summer",
    "Fall"
]

season_sum = {}
season_count = {}

latitude = None
longitude = None

annual_records = []

# =====================================================
# SEASON ASSIGNMENT
# =====================================================

def get_season(month):

    if month in [12, 1, 2]:
        return "Winter"

    elif month in [3, 4, 5]:
        return "Spring"

    elif month in [6, 7, 8]:
        return "Summer"

    else:
        return "Fall"

# =====================================================
# PROCESS MODIS FILES
# =====================================================

for i, file in enumerate(files, start=1):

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

    season = get_season(date.month)

    try:

        with xr.open_dataset(file) as ds:

            chlor = ds["chlor_a"]

            chlor = chlor.sortby(
                "lat",
                ascending=False
            )

            chlor = chlor.sortby("lon")

            chlor = chlor.sel(
                lat=slice(MAX_LAT, MIN_LAT),
                lon=slice(MIN_LON, MAX_LON)
            )

            values = chlor.values.astype(
                np.float32
            )

            lat = chlor["lat"].values
            lon = chlor["lon"].values

            if values.size == 0:
                continue

            # Initialize spatial arrays
            if latitude is None:

                latitude = lat
                longitude = lon

                for s in seasons:

                    season_sum[s] = np.zeros(
                        values.shape,
                        dtype=np.float64
                    )

                    season_count[s] = np.zeros(
                        values.shape,
                        dtype=np.uint32
                    )

            # Verify grid consistency
            if (
                values.shape != season_sum["Winter"].shape
                or not np.allclose(lat, latitude)
                or not np.allclose(lon, longitude)
            ):
                print(f"Grid mismatch: {file.name}")
                continue

            # Valid chlorophyll observations
            valid = (
                np.isfinite(values)
                & (values > 0)
            )

            if not np.any(valid):
                continue

            clean = values[valid]

            # Daily statistics for annual time series
            annual_records.append({

                "date": date,
                "year": date.year,
                "daily_mean": np.mean(clean),
                "daily_median": np.median(clean),
                "valid_pixels": int(np.sum(valid))

            })

            # Accumulate seasonal spatial climatology
            season_sum[season] += np.where(
                valid,
                values,
                0
            )

            season_count[season] += valid.astype(
                np.uint32
            )

    except Exception as e:

        print(f"Error processing {file.name}: {e}")

    if i % 500 == 0:

        print(
            f"Processed {i:,}/{len(files):,} files"
        )

# =====================================================
# CHECK RESULTS
# =====================================================

if not annual_records:
    raise RuntimeError("No valid observations processed.")

daily_df = pd.DataFrame(annual_records)

daily_df = daily_df.sort_values("date")

# =====================================================
# ANNUAL STATISTICS
# =====================================================

annual_df = (
    daily_df.groupby("year")
    .agg(
        mean_chlorophyll=("daily_mean", "mean"),
        median_chlorophyll=("daily_median", "mean"),
        days_observed=("date", "count")
    )
    .reset_index()
)

annual_df.to_csv(
    OUTPUT_DIR / "annual_chlorophyll_statistics.csv",
    index=False
)

# =====================================================
# FIGURE 1: SEASONAL CHLOROPHYLL MAPS
# =====================================================

# Use the same color scale across all four maps
seasonal_means = {}

all_season_values = []

for season in seasons:

    mean_array = np.divide(
        season_sum[season],
        season_count[season],
        out=np.full(
            season_sum[season].shape,
            np.nan,
            dtype=np.float32
        ),
        where=season_count[season] > 0
    )

    # Mask pixels with insufficient observations
    mean_array[
        season_count[season] < MIN_SEASON_OBS
    ] = np.nan

    seasonal_means[season] = mean_array

    valid_values = mean_array[
        np.isfinite(mean_array)
    ]

    if len(valid_values) > 0:
        all_season_values.extend(valid_values)

if not all_season_values:
    raise RuntimeError(
        "No seasonal pixels met the minimum observation threshold."
    )

# Shared color scale for fair comparison
vmax = np.percentile(
    all_season_values,
    98
)

fig, axes = plt.subplots(
    2,
    2,
    figsize=(15, 12)
)

axes = axes.flatten()

for ax, season in zip(axes, seasons):

    mesh = ax.pcolormesh(
        longitude,
        latitude,
        seasonal_means[season],
        shading="auto",
        cmap="viridis",
        vmin=0,
        vmax=vmax
    )

    ax.set_title(
        f"{season} Chlorophyll-a Climatology",
        fontsize=13
    )

    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")

    ax.set_xlim(MIN_LON, MAX_LON)
    ax.set_ylim(MIN_LAT, MAX_LAT)

    ax.grid(
        alpha=0.2
    )

fig.colorbar(
    mesh,
    ax=axes.tolist(),
    label="Chlorophyll-a (mg/m³)",
    shrink=0.85
)

fig.suptitle(
    "Seasonal MODIS Chlorophyll-a Climatology\n"
    "Chesapeake Bay, 2002–2025",
    fontsize=16
)

plt.savefig(
    OUTPUT_DIR / "seasonal_chlorophyll_maps.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close()

# =====================================================
# SEASONAL SPATIAL STATISTICS
# =====================================================

seasonal_records = []

for season in seasons:

    arr = seasonal_means[season]

    valid = np.isfinite(arr)

    seasonal_records.append({

        "season": season,

        "mean_chlorophyll": np.nanmean(arr),

        "median_chlorophyll": np.nanmedian(arr),

        "p90_chlorophyll": np.nanpercentile(
            arr[valid], 90
        ),

        "pixels_observed": int(np.sum(valid)),

        "total_observations": int(
            np.sum(season_count[season])
        )

    })

seasonal_df = pd.DataFrame(seasonal_records)

seasonal_df.to_csv(
    OUTPUT_DIR / "seasonal_chlorophyll_statistics.csv",
    index=False
)

# =====================================================
# FIGURE 2: ANNUAL CHLOROPHYLL TRENDS
# =====================================================

fig, ax = plt.subplots(
    figsize=(12, 6)
)

ax.plot(
    annual_df["year"],
    annual_df["mean_chlorophyll"],
    marker="o",
    linewidth=1.8,
    label="Annual mean"
)

ax.plot(
    annual_df["year"],
    annual_df["median_chlorophyll"],
    marker="s",
    linewidth=1.5,
    label="Annual median"
)

ax.set_xlabel("Year")
ax.set_ylabel("Chlorophyll-a (mg/m³)")

ax.set_title(
    "Annual MODIS Chlorophyll-a Trends\n"
    "Chesapeake Bay, 2002–2025"
)

ax.grid(alpha=0.3)

ax.legend()

ax.set_xticks(
    annual_df["year"]
)

plt.xticks(rotation=45)

plt.tight_layout()

plt.savefig(
    OUTPUT_DIR / "annual_chlorophyll_trends.png",
    dpi=300
)

plt.close()

# =====================================================
# PRINT RESULTS
# =====================================================

print("\n===================================")
print("MODIS SEASONAL AND ANNUAL ANALYSIS")
print("===================================")

print("\nAnnual statistics:")

print(
    annual_df.to_string(index=False)
)

print("\nSeasonal statistics:")

print(
    seasonal_df.to_string(index=False)
)

print("\nOutput directory:")
print(OUTPUT_DIR)

print("\nAnalysis complete.")
