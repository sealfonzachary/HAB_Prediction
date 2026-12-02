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
    "PO4F",
]

# =====================================================
# STATIONS TO KEEP
# =====================================================

good_stations = set(
    INVENTORY.loc[
        INVENTORY["years_present"] >= MIN_YEARS,
        "station",
    ]
)

print(
    f"{len(good_stations)} stations with >= {MIN_YEARS} years"
)

# =====================================================
# LOAD DATA
# =====================================================

all_data = []

for station in sorted(good_stations):

    station_dir = WQ_ROOT / station

    if not station_dir.exists():
        continue

    for csv_file in station_dir.glob("*.csv"):

        try:

            df = pd.read_csv(
                csv_file,
                low_memory=False
            )

            df.columns = (
                df.columns
                .str.strip()
                .str.lower()
            )

            needed = {
                "sampledate",
                "parameter",
                "measurevalue",
            }

            if not needed.issubset(
                set(df.columns)
            ):
                continue

            df = df[
                [
                    "sampledate",
                    "parameter",
                    "measurevalue",
                ]
            ]

            df["parameter"] = (
                df["parameter"]
                .astype(str)
                .str.upper()
            )

            df = df[
                df["parameter"]
                .isin(VARIABLES)
            ]

            if len(df):
                df["station"] = station
                all_data.append(df)

        except Exception:
            pass

# =====================================================
# COMBINE
# =====================================================

data = pd.concat(
    all_data,
    ignore_index=True
)

data["measurevalue"] = pd.to_numeric(
    data["measurevalue"],
    errors="coerce"
)

data["sampledate"] = pd.to_datetime(
    data["sampledate"],
    errors="coerce"
)

print(
    f"{len(data):,} measurements loaded"
)

# =====================================================
# PIVOT TO WIDE FORMAT
# =====================================================

wide = (
    data
    .pivot_table(
        index=[
            "station",
            "sampledate"
        ],
        columns="parameter",
        values="measurevalue",
        aggfunc="mean"
    )
    .reset_index()
)

print(
    f"{len(wide):,} station-date records"
)

# =====================================================
# CORRELATION MATRIX
# =====================================================

available = [
    c
    for c in VARIABLES
    if c in wide.columns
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
    vmax=1
)

plt.title(
    "Chesapeake Bay Water Quality Correlation Matrix\n(Spearman)"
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

    print("\nCHLA correlations")

    print(chla)

# =====================================================
# OBSERVATION COUNTS
# =====================================================

counts = pd.DataFrame(
    {
        "variable":
            available,
        "n_observations":
            [
                wide[v]
                .notna()
                .sum()
                for v in available
            ]
    }
)

counts.to_csv(
    "variable_observation_counts.csv",
    index=False
)

print("\nFiles written:")
print("  correlation_matrix.csv")
print("  correlation_heatmap.png")
print("  chla_correlations.csv")
print("  variable_observation_counts.csv")