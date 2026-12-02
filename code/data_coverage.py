from pathlib import Path
import pandas as pd
import re

# ============================================================
# CONFIG
# ============================================================

ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data"
)

STATION_ROOT = ROOT / "stations" / "tidal"

TARGET_YEARS = set(range(2000, 2026))

# ============================================================
# MODIS COVERAGE
# ============================================================

print("\n" + "=" * 60)
print("MODIS COVERAGE")
print("=" * 60)

modis_dates = []

for f in ROOT.rglob("AQUA_MODIS*.nc"):

    m = re.search(
        r"AQUA_MODIS\.(\d{8})",
        f.name
    )

    if m:

        modis_dates.append(
            pd.to_datetime(
                m.group(1),
                format="%Y%m%d"
            )
        )

modis_dates = sorted(modis_dates)

if len(modis_dates) == 0:

    print("No MODIS files found")

else:

    print("Files:", len(modis_dates))
    print("Start:", min(modis_dates))
    print("End  :", max(modis_dates))

    full_range = pd.date_range(
        min(modis_dates),
        max(modis_dates),
        freq="D"
    )

    missing_modis = sorted(
        set(full_range) - set(modis_dates)
    )

    print(
        "Missing MODIS days:",
        len(missing_modis)
    )

    pd.DataFrame(
        {
            "missing_date": [
                d.strftime("%Y-%m-%d")
                for d in missing_modis
            ]
        }
    ).to_csv(
        ROOT / "missing_modis_dates.csv",
        index=False
    )

# ============================================================
# STATION COVERAGE
# ============================================================

print("\n" + "=" * 60)
print("STATION COVERAGE")
print("=" * 60)

records = []
empty_folders = []

station_dirs = sorted(
    [
        d
        for d in STATION_ROOT.iterdir()
        if d.is_dir()
    ]
)

for station_dir in station_dirs:

    station = station_dir.name

    csvs = list(
        station_dir.glob("*.csv")
    )

    if len(csvs) == 0:

        empty_folders.append(station)

        records.append(
            {
                "station": station,
                "start_year": None,
                "end_year": None,
                "nyears": 0,
                "missing_years":
                    ",".join(
                        map(str,
                            sorted(
                                TARGET_YEARS
                            )
                        )
                    )
            }
        )

        continue

    years = []

    for csv in csvs:

        m = re.search(
            r"_(\d{4})\.csv$",
            csv.name
        )

        if m:

            years.append(
                int(
                    m.group(1)
                )
            )

    years = sorted(
        set(years)
    )

    missing = sorted(
        TARGET_YEARS
        - set(years)
    )

    records.append(
        {
            "station": station,
            "start_year":
                min(years),
            "end_year":
                max(years),
            "nyears":
                len(years),
            "missing_years":
                ",".join(
                    map(str, missing)
                )
        }
    )

coverage = pd.DataFrame(records)

coverage.to_csv(
    ROOT / "station_temporal_gaps.csv",
    index=False
)

print(
    "Station folders:",
    len(station_dirs)
)

print(
    "Empty folders:",
    len(empty_folders)
)

print(
    "Stations with observations:",
    len(station_dirs)
    - len(empty_folders)
)

print(
    "Complete stations (26 yrs):",
    (coverage["nyears"] == 26).sum()
)

print(
    "Incomplete stations:",
    (coverage["nyears"] < 26).sum()
)

# ============================================================
# METADATA
# ============================================================

print("\n" + "=" * 60)
print("METADATA")
print("=" * 60)

meta = pd.read_csv(
    ROOT /
    "stations" /
    "tidal_stations.csv"
)

print(
    "Metadata stations:",
    len(meta)
)

print(
    "Missing latitude:",
    meta["latitude"].isna().sum()
)

print(
    "Missing longitude:",
    meta["longitude"].isna().sum()
)

missing_station_dirs = sorted(
    set(meta["station"])
    - set(
        coverage["station"]
    )
)

if len(missing_station_dirs):

    pd.DataFrame(
        {
            "missing_station":
            missing_station_dirs
        }
    ).to_csv(
        ROOT /
        "missing_station_folders.csv",
        index=False
    )

print(
    "Station folders missing:",
    len(missing_station_dirs)
)

# ============================================================
# VARIABLE COVERAGE
# ============================================================

print("\n" + "=" * 60)
print("VARIABLE COVERAGE")
print("=" * 60)

sample_file = None

for station_dir in station_dirs:

    files = list(
        station_dir.glob("*.csv")
    )

    if files:

        sample_file = files[0]

        break

if sample_file is None:

    print(
        "No observation files found."
    )

else:

    print(
        "Sample file:",
        sample_file
    )

    df = pd.read_csv(
        sample_file
    )

    variable_report = pd.DataFrame(
        {
            "variable": df.columns,
            "missing_fraction":
            [
                df[col]
                .isna()
                .mean()
                for col in df.columns
            ]
        }
    )

    variable_report.to_csv(
        ROOT /
        "variable_coverage.csv",
        index=False
    )

    print(variable_report)

# ============================================================
# SAVE EMPTY FOLDERS
# ============================================================

pd.DataFrame(
    {
        "station":
        empty_folders
    }
).to_csv(
    ROOT /
    "empty_station_folders.csv",
    index=False
)

print("\nDone.")

print(
    "\nReports written:"
)

print(
    "  missing_modis_dates.csv"
)

print(
    "  station_temporal_gaps.csv"
)

print(
    "  variable_coverage.csv"
)

print(
    "  empty_station_folders.csv"
)

print(
    "  missing_station_folders.csv"
)