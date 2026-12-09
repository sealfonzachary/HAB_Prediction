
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
    "/glade/derecho/scratch/zacharys/HAB_Prediction/results/modis_analysis"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Chesapeake Bay bounds
MIN_LON = -77.8
MAX_LON = -75.5
MIN_LAT = 36.5
MAX_LAT = 40.5

# =====================================================
# FIND MODIS FILES
# =====================================================

files = sorted(
    MODIS_ROOT.glob(
        "AQUA_MODIS.*.L3m.DAY.CHL.chlor_a.4km.nc"
    )
)

print(f"Found {len(files):,} MODIS files.")

if len(files) == 0:
    raise RuntimeError("No MODIS files found.")

# =====================================================
# INITIALIZE ANALYSIS
# =====================================================

daily_records = []

pixel_sum = None
pixel_count = None

latitude = None
longitude = None

# =====================================================
# PROCESS DAILY MODIS DATA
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
            if pixel_sum is None:

                latitude = lat
                longitude = lon

                pixel_sum = np.zeros(
                    values.shape,
                    dtype=np.float64
                )

                pixel_count = np.zeros(
                    values.shape,
                    dtype=np.uint32
                )

            # Check consistent spatial grid
            if (
                values.shape != pixel_sum.shape
                or not np.allclose(lat, latitude)
                or not np.allclose(lon, longitude)
            ):
                print(f"Grid mismatch: {file.name}")
                continue

            # Remove invalid values
            valid = (
                np.isfinite(values)
                & (values > 0)
            )

            if not np.any(valid):
                continue

            clean = values[valid]

            # Daily spatial statistics
            daily_mean = np.mean(clean)
            daily_median = np.median(clean)
            daily_p90 = np.percentile(clean, 90)

            valid_pixels = len(clean)

            total_pixels = values.size

            coverage = (
                valid_pixels / total_pixels
            )

            daily_records.append({

                "date": date,

                "year": date.year,

                "month": date.month,

                "daily_mean": daily_mean,

                "daily_median": daily_median,

                "daily_p90": daily_p90,

                "valid_pixels": valid_pixels,

                "coverage": coverage

            })

            # Accumulate pixel-level climatology
            pixel_sum += np.where(
                valid,
                values,
                0
            )

            pixel_count += valid.astype(
                np.uint32
            )

    except Exception as e:

        print(f"Error processing {file.name}: {e}")

    if i % 500 == 0:

        print(
            f"Processed {i:,}/{len(files):,} files"
        )

# =====================================================
# COMBINE DAILY RESULTS
# =====================================================

daily_df = pd.DataFrame(daily_records)

if daily_df.empty:
    raise RuntimeError("No valid MODIS observations found.")

daily_df = daily_df.sort_values("date")

daily_df.to_csv(
    OUTPUT_DIR / "modis_daily_statistics.csv",
    index=False
)

print("\nDaily observations:", len(daily_df))

# =====================================================
# MONTHLY TIME SERIES
# =====================================================

daily_df["year_month"] = (
    daily_df["date"].dt.to_period("M")
)

monthly_df = (
    daily_df.groupby("year_month")
    .agg(
        mean_chlorophyll=("daily_mean", "mean"),
        median_chlorophyll=("daily_median", "mean"),
        mean_p90=("daily_p90", "mean"),
        mean_coverage=("coverage", "mean"),
        days_observed=("date", "count")
    )
    .reset_index()
)

monthly_df["date"] = (
    monthly_df["year_month"]
    .dt.to_timestamp()
)

monthly_df.to_csv(
    OUTPUT_DIR / "modis_monthly_statistics.csv",
    index=False
)

# =====================================================
# ANNUAL TIME SERIES
# =====================================================

annual_df = (
    daily_df.groupby("year")
    .agg(
        mean_chlorophyll=("daily_mean", "mean"),
        median_chlorophyll=("daily_median", "mean"),
        mean_p90=("daily_p90", "mean"),
        mean_coverage=("coverage", "mean"),
        days_observed=("date", "count")
    )
    .reset_index()
)

annual_df.to_csv(
    OUTPUT_DIR / "modis_annual_statistics.csv",
    index=False
)

# =====================================================
# MONTH-OF-YEAR CLIMATOLOGY
# =====================================================

month_climatology = (
    daily_df.groupby("month")
    .agg(
        mean_chlorophyll=("daily_mean", "mean"),
        median_chlorophyll=("daily_median", "mean"),
        mean_p90=("daily_p90", "mean")
    )
    .reset_index()
)

month_climatology.to_csv(
    OUTPUT_DIR / "modis_monthly_climatology.csv",
    index=False
)

# =====================================================
# LONG-TERM SPATIAL CLIMATOLOGY
# =====================================================

spatial_mean = np.divide(
    pixel_sum,
    pixel_count,
    out=np.full(
        pixel_sum.shape,
        np.nan,
        dtype=np.float64
    ),
    where=pixel_count > 0
)

# =====================================================
# IDENTIFY PERSISTENT HIGH-CHLOROPHYLL PIXELS
# =====================================================

valid_spatial = np.isfinite(spatial_mean)

threshold = np.percentile(
    spatial_mean[valid_spatial],
    90
)

hotspot_mask = (
    valid_spatial
    & (spatial_mean >= threshold)
)

hotspot_lat, hotspot_lon = np.where(
    hotspot_mask
)

hotspot_df = pd.DataFrame({

    "latitude": latitude[hotspot_lat],

    "longitude": longitude[hotspot_lon],

    "mean_chlorophyll": spatial_mean[
        hotspot_lat,
        hotspot_lon
    ],

    "days_observed": pixel_count[
        hotspot_lat,
        hotspot_lon
    ]

})

hotspot_df.to_csv(
    OUTPUT_DIR / "persistent_chlorophyll_hotspots.csv",
    index=False
)

# =====================================================
# FIGURE 1: MONTHLY CHLOROPHYLL TIME SERIES
# =====================================================

plt.figure(figsize=(13, 5))

plt.plot(
    monthly_df["date"],
    monthly_df["mean_chlorophyll"],
    linewidth=0.8
)

plt.xlabel("Year")
plt.ylabel("Mean Chlorophyll-a (mg/m³)")

plt.title(
    "Monthly Chesapeake Bay Chlorophyll-a"
)

plt.grid(alpha=0.3)

plt.tight_layout()

plt.savefig(
    OUTPUT_DIR / "monthly_chlorophyll_timeseries.png",
    dpi=300
)

plt.close()

# =====================================================
# FIGURE 2: ANNUAL CHLOROPHYLL TIME SERIES
# =====================================================

plt.figure(figsize=(10, 5))

plt.plot(
    annual_df["year"],
    annual_df["mean_chlorophyll"],
    marker="o"
)

plt.xlabel("Year")
plt.ylabel("Mean Chlorophyll-a (mg/m³)")

plt.title(
    "Annual Chesapeake Bay Chlorophyll-a"
)

plt.grid(alpha=0.3)

plt.tight_layout()

plt.savefig(
    OUTPUT_DIR / "annual_chlorophyll_timeseries.png",
    dpi=300
)

plt.close()

# =====================================================
# FIGURE 3: SEASONALITY BY CALENDAR MONTH
# =====================================================

plt.figure(figsize=(9, 5))

plt.plot(
    month_climatology["month"],
    month_climatology["mean_chlorophyll"],
    marker="o"
)

plt.xticks(
    range(1, 13),
    [
        "Jan", "Feb", "Mar", "Apr",
        "May", "Jun", "Jul", "Aug",
        "Sep", "Oct", "Nov", "Dec"
    ]
)

plt.xlabel("Month")
plt.ylabel("Mean Chlorophyll-a (mg/m³)")

plt.title(
    "Long-Term Monthly Chlorophyll-a Climatology"
)

plt.grid(alpha=0.3)

plt.tight_layout()

plt.savefig(
    OUTPUT_DIR / "chlorophyll_monthly_climatology.png",
    dpi=300
)

plt.close()

# =====================================================
# FIGURE 4: SPATIAL CHLOROPHYLL CLIMATOLOGY
# =====================================================

plt.figure(figsize=(9, 8))

vmax = np.nanpercentile(
    spatial_mean,
    98
)

mesh = plt.pcolormesh(
    longitude,
    latitude,
    spatial_mean,
    shading="auto",
    cmap="viridis",
    vmin=0,
    vmax=vmax
)

plt.colorbar(
    mesh,
    label="Chlorophyll-a (mg/m³)"
)

plt.xlabel("Longitude")
plt.ylabel("Latitude")

plt.title(
    "Long-Term MODIS Chlorophyll-a Climatology\n"
    "Chesapeake Bay, 2002–2025"
)

plt.xlim(MIN_LON, MAX_LON)
plt.ylim(MIN_LAT, MAX_LAT)

plt.tight_layout()

plt.savefig(
    OUTPUT_DIR / "longterm_chlorophyll_spatial_map.png",
    dpi=300
)

plt.close()

# =====================================================
# RESULTS
# =====================================================

print("\n===================================")
print("MODIS ANALYSIS RESULTS")
print("===================================")

print("\nAnnual averages:")

print(
    annual_df.to_string(index=False)
)

print("\nMonthly climatology:")

print(
    month_climatology.to_string(index=False)
)

print("\nPersistent hotspot threshold:")

print(
    f"Top 10% threshold: {threshold:.3f} mg/m³"
)

print(
    f"Hotspot pixels: {len(hotspot_df):,}"
)

print("\nOutput directory:")

print(OUTPUT_DIR)

print("\nAnalysis complete.")
