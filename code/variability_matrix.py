from pathlib import Path
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt

ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/wq_by_station"
)

TARGET_VARS = [
    "CHLA",
    "WTEMP",
    "SALINITY",
    "DO",
    "TN",
    "TP",
    "DIN",
    "NH4F",
    "NO3F",
    "PO4F",
    "SECCHI",
    "TSS",
    "DOC",
    "CDOM_440",
    "PH"
]
inventory = pd.read_csv(
    "/glade/u/home/zacharys/HAB_Prediction/data/analysis/station_inventory.csv"
)

GOOD_STATIONS = set(
    inventory.loc[
        inventory["years_present"] >= 20,
        "station"
    ]
)

print(
    f"{len(GOOD_STATIONS)} stations with >=20 years of data"
)
# =====================================================
# BUILD MATRIX
# =====================================================

records = []

for station_dir in sorted(ROOT.iterdir()):

    if not station_dir.is_dir():
        continue

    station = station_dir.name

    if station not in GOOD_STATIONS:
        continue

    counts = {
        var: 0
        for var in TARGET_VARS
    }

    for csv_file in station_dir.glob("*.csv"):

        try:

            df = pd.read_csv(
                csv_file,
                usecols=["parameter"],
                low_memory=False
            )

        except Exception:
            continue

        params = (
            df["parameter"]
            .astype(str)
            .str.upper()
        )

        vc = params.value_counts()

        for var in TARGET_VARS:

            if var in vc.index:
                counts[var] += int(
                    vc[var]
                )

    row = {
        "station": station
    }

    for var in TARGET_VARS:

        row[var] = int(
            counts[var] > 0
        )

        row[f"{var}_count"] = (
            counts[var]
        )

    row["n_variables"] = sum(
        row[var]
        for var in TARGET_VARS
    )

    records.append(row)

matrix = pd.DataFrame(records)

# =====================================================
# SAVE MATRIX
# =====================================================

matrix.to_csv(
    "station_variable_matrix.csv",
    index=False
)

print(
    f"Saved station_variable_matrix.csv"
)

# =====================================================
# AVAILABILITY SUMMARY
# =====================================================

summary = []

for var in TARGET_VARS:

    summary.append(
        {
            "variable": var,
            "stations_with_variable":
                matrix[var].sum(),
            "total_observations":
                matrix[
                    f"{var}_count"
                ].sum()
        }
    )

summary = pd.DataFrame(summary)

summary = summary.sort_values(
    "stations_with_variable",
    ascending=False
)

summary.to_csv(
    "variable_availability_summary.csv",
    index=False
)

print(
    "\nVariable availability:"
)

print(summary)

binary = matrix[
    ["station"]
    + TARGET_VARS
].set_index("station")

co = binary.T.dot(binary)

co.to_csv(
    "variable_cooccurrence.csv"
)

plt.figure(
    figsize=(10, 14)
)

sns.heatmap(
    binary,
    cmap="viridis",
    cbar=False
)

plt.title(
    "Variable Availability by Station"
)

plt.tight_layout()

plt.savefig(
    "station_variable_heatmap.png",
    dpi=300
)

plt.close()

plt.figure(
    figsize=(10, 8)
)

sns.heatmap(
    co,
    annot=True,
    fmt="d",
    cmap="Blues"
)

plt.title(
    "Variable Co-occurrence Matrix"
)

plt.tight_layout()

plt.savefig(
    "variable_cooccurrence_heatmap.png",
    dpi=300
)

plt.close()


print("\n")

print(
    "Most common variable:"
)

print(
    summary.iloc[0]
)

print("\n")

print(
    "Least common variable:"
)

print(
    summary.iloc[-1]
)

print("\nDone.")