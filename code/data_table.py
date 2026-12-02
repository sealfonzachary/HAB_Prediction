from pathlib import Path
import pandas as pd

# =====================================================
# CONFIG
# =====================================================

STATIONS_ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/stations/tidal"
)

METADATA_FILE = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/stations/tidal_stations.csv"
)

OUTFILE = Path(
    "/glade/u/home/zacharys/HAB_Prediction/data/analysis/station_inventory.csv"
)

TARGET_YEARS = set(range(2000, 2026))

# =====================================================
# LOAD METADATA
# =====================================================

meta = pd.read_csv(METADATA_FILE)

meta = meta.rename(
    columns={
        "station": "station_id"
    }
)

meta = meta.set_index("station_id")

# =====================================================
# INVENTORY
# =====================================================

inventory = []

for station_dir in sorted(STATIONS_ROOT.iterdir()):

    if not station_dir.is_dir():
        continue

    station = station_dir.name

    csv_files = sorted(
        station_dir.glob("*.csv")
    )

    years = []
    variables = set()
    total_obs = 0

    for csv_file in csv_files:

        try:

            year = int(
                csv_file.stem.split("_")[-1]
            )

            years.append(year)

        except:
            pass

        try:

            df = pd.read_csv(
                csv_file,
                low_memory=False
            )

            total_obs += len(df)

            if "Parameter" in df.columns:

                variables.update(
                    df["Parameter"]
                    .dropna()
                    .astype(str)
                    .unique()
                )

        except Exception:
            pass

    years = sorted(set(years))

    missing_years = sorted(
        TARGET_YEARS - set(years)
    )

    # metadata
    if station in meta.index:

        lat = meta.loc[
            station,
            "latitude"
        ]

        lon = meta.loc[
            station,
            "longitude"
        ]

        segment = meta.loc[
            station,
            "cbSeg2003Description"
        ]

    else:

        lat = None
        lon = None
        segment = None

    inventory.append(
        {
            "station": station,
            "latitude": lat,
            "longitude": lon,
            "segment": segment,
            "start_year":
                min(years)
                if years else None,
            "end_year":
                max(years)
                if years else None,
            "years_present":
                len(years),
            "years_missing":
                len(missing_years),
            "missing_year_list":
                ";".join(
                    map(str,
                        missing_years)
                ),
            "observation_count":
                total_obs,
            "n_variables":
                len(variables),
            "variables":
                ";".join(
                    sorted(variables)
                )
        }
    )

# =====================================================
# OUTPUT
# =====================================================

inventory = pd.DataFrame(
    inventory
)

inventory = inventory.sort_values(
    [
        "years_present",
        "observation_count"
    ],
    ascending=False
)

inventory.to_csv(
    OUTFILE,
    index=False
)

print()

print(
    f"Stations: {len(inventory)}"
)

print()

print(
    inventory[
        [
            "station",
            "years_present",
            "observation_count",
            "n_variables"
        ]
    ]
    .head(20)
)

print()

print(
    f"Saved:\n{OUTFILE}"
)