from pathlib import Path
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt

# =====================================================
# SETTINGS
# =====================================================

WQ_ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/wq_by_station"
)

INVENTORY = pd.read_csv(
    "/glade/u/home/zacharys/HAB_Prediction/data/analysis/station_inventory.csv"
)

MIN_YEARS = 20

VARIABLES = [
    "CHLA",
    "WTEMP",
    "SALINITY",
    "DO",
    "TN",
    "TP",
    "SECCHI",
    "TSS",
    "DIN",
    "NH4F",
    "NO3F",
    "PO4F"
]

# =====================================================
# FILTER STATIONS
# =====================================================

good_stations = set(
    INVENTORY.loc[
        INVENTORY["years_present"] >= MIN_YEARS,
        "station"
    ]
)

print(
    f"{len(good_stations)} stations retained"
)

# =====================================================
# LOAD DATA
# =====================================================

records = []

for station in sorted(good_stations):

    station_dir = WQ_ROOT / station

    if not station_dir.exists():
        continue

    for csv_file in station_dir.glob("*.csv"):

        try:

            df = pd.read_csv(
                csv_file,
                usecols=[
                    "sampledate",
                    "parameter",
                    "measureValue"
                ],
                low_memory=False
            )

            df["parameter"] = (
                df["parameter"]
                .astype(str)
                .str.upper()
            )

            df = df[
                df["parameter"].isin(
                    VARIABLES
                )
            ]

            if len(df):

                df["station"] = station

                records.append(df)

        except Exception:
            pass

# =====================================================
# COMBINE
# =====================================================
print("Stations examined:", len(good_stations))
print("Dataframes loaded:", len(records))

# inspect one file
test_station = next(iter(good_stations))
print("Example station:", test_station)

from pathlib import Path

station_dir = WQ_ROOT / test_station

for f in station_dir.glob("*.csv"):
    tmp = pd.read_csv(f, nrows=5)
    print(tmp.columns.tolist())
    break

df = pd.concat(
    records,
    ignore_index=True
)

print(
    f"{len(df):,} records loaded"
)

df["sampledate"] = pd.to_datetime(
    df["sampledate"],
    errors="coerce"
)

df["measureValue"] = pd.to_numeric(
    df["measureValue"],
    errors="coerce"
)

# =====================================================
# MONTHLY AGGREGATION
# =====================================================

df["month"] = (
    df["sampledate"]
    .dt.to_period("M")
)

wide = (
    df.pivot_table(
        index=[
            "station",
            "month"
        ],
        columns="parameter",
        values="measureValue",
        aggfunc="mean"
    )
    .reset_index()
)

print(
    f"{len(wide):,} station-month records"
)

# =====================================================
# CORRELATIONS
# =====================================================

available = [
    v for v in VARIABLES
    if v in wide.columns
]

corr = (
    wide[available]
    .corr(
        method="spearman"
    )
)

corr.to_csv(
    "correlation_matrix.csv"
)

# =====================================================
# HEATMAP
# =====================================================

plt.figure(
    figsize=(10,8)
)

sns.heatmap(
    corr,
    annot=True,
    cmap="RdBu_r",
    center=0,
    vmin=-1,
    vmax=1,
    square=True
)

plt.title(
    "Chesapeake Bay Water Quality Correlations\n(Station-Month Means, Spearman)"
)

plt.tight_layout()

plt.savefig(
    "correlation_heatmap.png",
    dpi=300
)

plt.close()

# =====================================================
# CHLA RELATIONSHIPS
# =====================================================

if "CHLA" in corr.columns:

    chla = (
        corr["CHLA"]
        .drop("CHLA")
        .sort_values(
            ascending=False
        )
        .reset_index()
    )

    chla.columns = [
        "variable",
        "spearman_r"
    ]

    chla.to_csv(
        "chla_correlations.csv",
        index=False
    )

    print("\nCHLA Relationships")

    print(chla)

# =====================================================
# SCATTERPLOTS FOR KEY DRIVERS
# =====================================================

for var in [
    "TN",
    "TP",
    "WTEMP",
    "SALINITY",
    "SECCHI"
]:

    if var not in wide.columns:
        continue

    subset = wide[
        ["CHLA", var]
    ].dropna()

    if len(subset) < 100:
        continue

    plt.figure(
        figsize=(5,5)
    )

    plt.scatter(
        subset[var],
        subset["CHLA"],
        s=5,
        alpha=0.3
    )

    r = subset.corr(
        method="spearman"
    ).iloc[0,1]

    plt.title(
        f"CHLA vs {var}\nSpearman r = {r:.2f}"
    )

    plt.xlabel(var)
    plt.ylabel("CHLA")

    plt.tight_layout()

    plt.savefig(
        f"CHLA_vs_{var}.png",
        dpi=300
    )

    plt.close()

print("\nFiles written:")
print("  correlation_matrix.csv")
print("  correlation_heatmap.png")
print("  chla_correlations.csv")
print("  CHLA_vs_TN.png")
print("  CHLA_vs_TP.png")
print("  CHLA_vs_WTEMP.png")
print("  CHLA_vs_SALINITY.png")
print("  CHLA_vs_SECCHI.png")