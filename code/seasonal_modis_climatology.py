
from pathlib import Path
import re
import warnings

import numpy as np
import pandas as pd
import xarray as xr
import matplotlib.pyplot as plt
import rasterio

from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin

warnings.filterwarnings("ignore", category=RuntimeWarning)

# =====================================================
# SETTINGS
# =====================================================

MODIS_ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/modis"
)

# CHANGE THIS to the path of your salinity-regime GeoTIFF
REGIME_RASTER = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/salinity_regimes.tif"
)

OUTPUT_DIR = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/results/seasonal_climatology"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Chesapeake Bay geographic bounds
MIN_LON = -77.8
MAX_LON = -75.5
MIN_LAT = 36.5
MAX_LAT = 40.5

# Expected salinity raster values:
# 1 = Tidal Fresh
# 2 = Oligohaline
# 3 = Mesohaline
# 4 = Polyhaline

REGIME_CODES = {
    1: "Tidal Fresh",
    2: "Oligohaline",
    3: "Mesohaline",
    4: "Polyhaline",
}

SEASONS = {
    "Winter": [12, 1, 2],
    "Spring": [3, 4, 5],
    "Summer": [6, 7, 8],
    "Fall": [9, 10, 11],
}

# =====================================================
# FIND MODIS FILES
# =====================================================

modis_files = sorted(
    MODIS_ROOT.glob(
        "AQUA_MODIS.*.L3m.DAY.CHL.chlor_a.4km.nc"
    )
)

if len(modis_files) == 0:
    raise RuntimeError("No MODIS files found.")

print(f"Found {len(modis_files):,} MODIS files.")

# Extract dates from filenames
file_records = []

for file in modis_files:

    match = re.search(
        r"AQUA_MODIS\.(\d{8})",
        file.name
    )

    if match is None:
        continue

    date = pd.to_datetime(
        match.group(1),
        format="%Y%m%d",
        errors="coerce"
    )

    if pd.isna(date):
        continue

    file_records.append((date, file))

print(f"Valid dated files: {len(file_records):,}")

# =====================================================
# INITIALIZE SEASONAL ARRAYS
# =====================================================

seasonal_sum = {}
seasonal_count = {}

latitude = None
longitude = None
target_transform = None

for season in SEASONS:

    seasonal_sum[season] = None
    seasonal_count[season] = None

# =====================================================
# PROCESS MODIS FILES
# =====================================================

for i, (date, nc_file) in enumerate(file_records, start=1):

    season = next(
        (
            name
            for name, months in SEASONS.items()
            if date.month in months
        ),
        None
    )

    if season is None:
        continue

    try:

        with xr.open_dataset(nc_file) as ds:

            chlor = ds["chlor_a"]

            # Ensure coordinates are consistently ordered
            chlor = chlor.sortby("lat", ascending=False)
            chlor = chlor.sortby("lon")

            # Restrict processing to Chesapeake Bay region
            chlor = chlor.sel(
                lat=slice(MAX_LAT, MIN_LAT),
                lon=slice(MIN_LON, MAX_LON)
            )

            values = chlor.values.astype("float32")

            lat = chlor["lat"].values
            lon = chlor["lon"].values

            if values.size == 0:
                continue

            # Initialize arrays using first valid file
            if latitude is None:

                latitude = lat
                longitude = lon

                dx = float(np.median(np.diff(longitude)))
                dy = float(np.median(np.abs(np.diff(latitude))))

                target_transform = from_origin(
                    longitude[0] - dx / 2,
                    latitude[0] + dy / 2,
                    dx,
                    dy
                )

                shape = values.shape

                for name in SEASONS:

                    seasonal_sum[name] = np.zeros(
                        shape,
                        dtype=np.float64
                    )

                    seasonal_count[name] = np.zeros(
                        shape,
                        dtype=np.uint32
                    )

            # Confirm all files use the same grid
            if (
                values.shape != seasonal_sum[season].shape
                or not np.allclose(lat, latitude)
                or not np.allclose(lon, longitude)
            ):
                print(f"Grid mismatch: {nc_file.name}")
                continue

            # Mask invalid and nonpositive chlorophyll values
            valid = np.isfinite(values) & (values > 0)

            seasonal_sum[season] += np.where(
                valid,
                values,
                0
            )

            seasonal_count[season] += valid.astype(
                np.uint32
            )

    except Exception as e:

        print(f"Error processing {nc_file.name}: {e}")

    if i % 500 == 0:
        print(
            f"Processed {i:,}/{len(file_records):,} files"
        )

# =====================================================
# CALCULATE SEASONAL CLIMATOLOGIES
# =====================================================

climatologies = {}

for season in SEASONS:

    total = seasonal_sum[season]
    count = seasonal_count[season]

    climatology = np.divide(
        total,
        count,
        out=np.full(total.shape, np.nan),
        where=count > 0
    )

    climatologies[season] = climatology

    print(
        f"{season}: "
        f"{np.count_nonzero(count):,} pixels with valid observations"
    )

# =====================================================
# LOAD AND ALIGN SALINITY REGIME RASTER
# =====================================================

if not REGIME_RASTER.exists():
    raise FileNotFoundError(
        f"Salinity raster not found: {REGIME_RASTER}"
    )

with rasterio.open(REGIME_RASTER) as src:

    if src.crs is None:
        raise RuntimeError(
            "Salinity raster has no CRS information."
        )

    regime_grid = np.zeros(
        climatologies["Winter"].shape,
        dtype=np.int16
    )

    reproject(
        source=rasterio.band(src, 1),
        destination=regime_grid,
        src_transform=src.transform,
        src_crs=src.crs,
        src_nodata=src.nodata,
        dst_transform=target_transform,
        dst_crs="EPSG:4326",
        dst_nodata=0,
        resampling=Resampling.nearest
    )

# =====================================================
# CREATE FOUR SEASONAL MAPS
# =====================================================

for season in SEASONS:

    data = climatologies[season]

    fig, ax = plt.subplots(figsize=(9, 8))

    mesh = ax.pcolormesh(
        longitude,
        latitude,
        data,
        shading="auto",
        cmap="viridis",
        vmin=0
    )

    colorbar = plt.colorbar(
        mesh,
        ax=ax,
        shrink=0.8
    )

    colorbar.set_label(
        "Chlorophyll-a (mg/m³)"
    )

    ax.set_title(
        f"Chesapeake Bay Seasonal Chlorophyll-a Climatology\n"
        f"{season} | Full MODIS Record",
        fontsize=13
    )

    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")

    ax.set_xlim(MIN_LON, MAX_LON)
    ax.set_ylim(MIN_LAT, MAX_LAT)

    ax.set_aspect("equal")

    plt.tight_layout()

    output_file = OUTPUT_DIR / (
        f"MODIS_{season}_chlorophyll_climatology.png"
    )

    plt.savefig(
        output_file,
        dpi=300,
        bbox_inches="tight"
    )

    plt.close()

    print(f"Saved: {output_file}")

# =====================================================
# SEASONAL SUMMARY BY SALINITY REGIME
# =====================================================

summary_records = []

for season in SEASONS:

    climatology = climatologies[season]

    for code, regime_name in REGIME_CODES.items():

        mask = (
            (regime_grid == code)
            & np.isfinite(climatology)
        )

        values = climatology[mask]

        if len(values) == 0:
            continue

        summary_records.append({

            "season": season,
            "salinity_regime": regime_name,

            "mean_chlorophyll": np.mean(values),

            "median_chlorophyll": np.median(values),

            "std_chlorophyll": np.std(values),

            "n_pixels": len(values),

        })

summary_df = pd.DataFrame(summary_records)

summary_file = OUTPUT_DIR / (
    "seasonal_chlorophyll_by_salinity_regime.csv"
)

summary_df.to_csv(
    summary_file,
    index=False
)

print("\nSeasonal Chlorophyll Summary\n")

print(
    summary_df.to_string(index=False)
)

print(f"\nSaved summary: {summary_file}")

print("\nStage 4 seasonal climatology processing complete.")
