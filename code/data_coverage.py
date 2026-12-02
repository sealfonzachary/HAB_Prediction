from pathlib import Path
import pandas as pd
import re

ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data"
)

# =====================================================
# MODIS TEMPORAL COVERAGE
# =====================================================

modis_dir = ROOT

modis_dates = []

for f in (modis_dir / "modis").glob("AQUA_MODIS*.nc"):

    m = re.search(r"AQUA_MODIS\.(\d{8})", f.name)

    if m:
        modis_dates.append(
            pd.to_datetime(
                m.group(1),
                format="%Y%m%d"
            )
        )

modis_dates = sorted(modis_dates)

print("\nMODIS")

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

# =====================================================
# STATION YEAR COVERAGE
# =====================================================

tidal_dir = ROOT / "stations" / "tidal"

records = []

TARGET_YEARS = set(
    range(2000, 2026)
)

for station_dir in tidal_dir.iterdir():

    if not station_dir.is_dir():
        continue

    years = []

    for csv in station_dir.glob("*.csv"):

        m = re.search(
            r"_(\d{4})\.csv$",
            csv.name
        )

        if m:
            years.append(
                int(m.group(1))
            )

    years = sorted(set(years))

    missing = sorted(
        TARGET_YEARS - set(years)
    )

    records.append(
        {
            "station": station_dir.name,
            "start_year":
                min(years) if years else None,
            "end_year":
                max(years) if years else None,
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
    "station_temporal_gaps.csv",
    index=False
)

print("\nSTATIONS")

print(
    "Total stations:",
    len(coverage)
)

print(
    "Complete stations:",
    (coverage["nyears"] == 26).sum()
)

print(
    "Stations missing years:",
    (coverage["nyears"] < 26).sum()
)

# =====================================================
# METADATA COVERAGE
# =====================================================

stations = pd.read_csv(
    ROOT /
    "stations" /
    "tidal_stations.csv"
)

print("\nSPATIAL")

print(
    "Stations with coords:",
    (
        stations["latitude"].notna()
        &
        stations["longitude"].notna()
    ).sum()
)

print(
    "Missing latitude:",
    stations["latitude"]
    .isna()
    .sum()
)

print(
    "Missing longitude:",
    stations["longitude"]
    .isna()
    .sum()
)

# =====================================================
# VARIABLES
# =====================================================

sample_station = next(
    d for d in tidal_dir.iterdir()
    if d.is_dir()
)

sample_file = next(
    sample_station.glob("*.csv")
)

df = pd.read_csv(sample_file)

var_report = pd.DataFrame(
    {
        "variable": df.columns,
        "missing_fraction":
        [
            df[c].isna().mean()
            for c in df.columns
        ]
    }
)

var_report.to_csv(
    "variable_coverage.csv",
    index=False
)

print("\nVARIABLES")

print(var_report)