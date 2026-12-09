from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr
import matplotlib.pyplot as plt

from scipy.stats import pearsonr, spearmanr
from sklearn.metrics import mean_absolute_error
from sklearn.metrics import mean_squared_error

# =====================================================
# SETTINGS
# =====================================================

YEAR = 2020

WQ_ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/wq_by_station"
)

MODIS_ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/modis"
)

records = []

for station_dir in WQ_ROOT.iterdir():

    if not station_dir.is_dir():
        continue

    # only mainstem Chesapeake stations
    if not station_dir.name.startswith("CB"):
        continue

    station = station_dir.name

    csv_file = (
        station_dir /
        f"{station}_{YEAR}.csv"
    )

    if not csv_file.exists():
        continue

    try:

        df = pd.read_csv(
            csv_file,
            low_memory=False
        )

        # --------------------------------------
        # CHLA only
        # --------------------------------------

        df = df[
            df["parameter"]
            .astype(str)
            .str.upper()
            .eq("CHLA")
        ]

        # --------------------------------------
        # Surface only
        # --------------------------------------

        df = df[
            df["layer"]
            .astype(str)
            .str.upper()
            .eq("S")
        ]

        if len(df) == 0:
            continue

        temp = df[
            [
                "SampleDate",
                "latitude",
                "longitude",
                "measureValue",
            ]
        ].copy()

        temp.columns = [
            "date",
            "lat",
            "lon",
            "station_chla",
        ]

        temp["station"] = station

        records.append(temp)

    except Exception as e:

        print(
            f"\nError reading {csv_file}"
        )

        print(e)

# ------------------------------------------
# combine
# ------------------------------------------

if len(records) == 0:

    raise RuntimeError(
        "No CHLA surface observations loaded."
    )

station_df = pd.concat(
    records,
    ignore_index=True
)

station_df["date"] = pd.to_datetime(
    station_df["date"]
)

station_df["station_chla"] = pd.to_numeric(
    station_df["station_chla"],
    errors="coerce"
)

station_df = station_df.dropna(
    subset=[
        "station_chla",
        "lat",
        "lon",
    ]
)

print()

print(
    f"{len(station_df):,} surface CHLA observations"
)

print()

print(
    "Stations:"
)

print(
    station_df["station"]
    .nunique()
)

print()

print(
    station_df[
        [
            "station",
            "date",
            "station_chla",
        ]
    ].head()
)

station_df = pd.concat(
    records,
    ignore_index=True
)
print(station_df.head())

print(
    "Stations:",
    station_df["station"].nunique()
)

print(
    "Observations:",
    len(station_df)
)

station_df["date"] = pd.to_datetime(
    station_df["date"]
)

station_df["station_chla"] = pd.to_numeric(
    station_df["station_chla"],
    errors="coerce"
)

station_df = station_df.dropna(
    subset=["station_chla"]
)

print(
    f"{len(station_df):,} station CHLA observations"
)

# =====================================================
# MATCH MODIS
# =====================================================

matches = []

for day, group in station_df.groupby("date"):

    fname = (
        f"AQUA_MODIS.{day:%Y%m%d}.L3m.DAY.CHL.chlor_a.4km.nc"
    )

    nc_file = MODIS_ROOT / fname

    if not nc_file.exists():
        continue

    try:

        ds = xr.open_dataset(
            nc_file
        )

        chlor = ds["chlor_a"]

        for row in group.itertuples():

            try:

                modis_val = (
                    chlor.sel(
                        lat=row.lat,
                        lon=row.lon,
                        method="nearest"
                    )
                    .values
                    .item()
                )

                if np.isfinite(modis_val):

                    matches.append(
                        {
                            "station": row.station,
                            "date": row.date,
                            "station_chla": row.station_chla,
                            "modis_chla": modis_val
                        }
                    )

            except Exception:
                pass

        ds.close()

    except Exception:
        pass

# =====================================================
# RESULTS
# =====================================================

matches = pd.DataFrame(matches)
'''
matches.to_csv(
    f"modis_station_matches_{YEAR}.csv",
    index=False
)
'''
print(
    f"{len(matches):,} MODIS-station matches"
)

if len(matches) < 10:

    raise SystemExit(
        "Too few matches."
    )

# =====================================================
# STATISTICS
# =====================================================

pearson = pearsonr(
    matches["station_chla"],
    matches["modis_chla"]
)[0]

spearman = spearmanr(
    matches["station_chla"],
    matches["modis_chla"]
)[0]

rmse = np.sqrt(
    mean_squared_error(
        matches["station_chla"],
        matches["modis_chla"]
    )
)

mae = mean_absolute_error(
    matches["station_chla"],
    matches["modis_chla"]
)

bias = (
    matches["modis_chla"]
    -
    matches["station_chla"]
).mean()

summary = pd.DataFrame([{
    "year": YEAR,
    "n_matches": len(matches),
    "pearson_r": pearson,
    "spearman_r": spearman,
    "rmse": rmse,
    "mae": mae,
    "bias": bias
}])
'''
summary.to_csv(
    f"modis_validation_summary_{YEAR}.csv",
    index=False
)
'''
print("\nValidation Results\n")
print(summary)

# =====================================================
# SCATTERPLOT
# =====================================================

plt.figure(
    figsize=(6,6)
)

plt.scatter(
    matches["station_chla"],
    matches["modis_chla"],
    s=8,
    alpha=0.3
)

mx = max(
    matches["station_chla"].max(),
    matches["modis_chla"].max()
)

plt.plot(
    [0,mx],
    [0,mx],
    "r--"
)

plt.xlabel(
    "Station CHLA"
)

plt.ylabel(
    "MODIS CHLA"
)

plt.title(
    f"MODIS vs Station Chlorophyll ({YEAR})\n"
    f"Pearson={pearson:.2f}  "
    f"RMSE={rmse:.2f}"
)

plt.tight_layout()

plt.savefig(
    f"modis_validation_scatter_{YEAR}.png",
    dpi=300
)

plt.close()

print(
    f"\nPearson r  = {pearson:.3f}"
)

print(
    f"Spearman r = {spearman:.3f}"
)

print(
    f"RMSE       = {rmse:.3f}"
)

print(
    f"MAE        = {mae:.3f}"
)

print(
    f"Bias       = {bias:.3f}"
)