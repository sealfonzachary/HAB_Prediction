from pathlib import Path
import xarray as xr
import pandas as pd
import numpy as np
import re

# =====================================================
# SETTINGS
# =====================================================

MODIS_DIR = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/modis"
)

# =====================================================
# FIND FILES
# =====================================================

files = sorted(
    MODIS_DIR.rglob("AQUA_MODIS*.nc")
)

print(f"Files found: {len(files):,}")

# =====================================================
# DATES
# =====================================================

dates = []

for f in files:

    m = re.search(
        r"(\d{8})",
        f.name
    )

    if m:

        dates.append(
            pd.to_datetime(
                m.group(1),
                format="%Y%m%d"
            )
        )

dates = sorted(dates)

print("\nTEMPORAL")

print("Start:", min(dates))
print("End  :", max(dates))

full = pd.date_range(
    min(dates),
    max(dates),
    freq="D"
)

missing = sorted(
    set(full) - set(dates)
)

print(
    "Missing days:",
    len(missing)
)

# =====================================================
# OPEN SAMPLE FILE
# =====================================================

sample = files[0]

print("\nOPENING SAMPLE")

print(sample)

ds = xr.open_dataset(sample)

print("\nDATASET")

print(ds)

# =====================================================
# VARIABLES
# =====================================================

rows = []

for v in ds.data_vars:

    da = ds[v]

    rows.append(
        {
            "variable": v,
            "dtype": str(da.dtype),
            "dimensions": str(da.dims),
            "shape": str(da.shape),
            "units": da.attrs.get("units", ""),
            "long_name": da.attrs.get(
                "long_name", ""
            )
        }
    )

variable_table = pd.DataFrame(rows)

variable_table.to_csv(
    "modis_variables.csv",
    index=False
)

# =====================================================
# COORDINATES
# =====================================================

print("\nCOORDINATES")

for c in ds.coords:

    print(
        c,
        ds[c].shape
    )

# =====================================================
# CHLOROPHYLL VARIABLE
# =====================================================

possible = [
    v
    for v in ds.data_vars
    if "chl" in v.lower()
]

print(
    "\nPossible chlorophyll vars:"
)

print(possible)

# =====================================================
# GRID
# =====================================================

if "lat" in ds.coords:

    lat = ds["lat"]

elif "latitude" in ds.coords:

    lat = ds["latitude"]

else:

    lat = None

if "lon" in ds.coords:

    lon = ds["lon"]

elif "longitude" in ds.coords:

    lon = ds["longitude"]

else:

    lon = None

if lat is not None and lon is not None:

    print("\nGRID")

    print(
        "Latitude range:",
        float(lat.min()),
        float(lat.max())
    )

    print(
        "Longitude range:",
        float(lon.min()),
        float(lon.max())
    )

    print(
        "Latitude size:",
        len(lat)
    )

    print(
        "Longitude size:",
        len(lon)
    )

# =====================================================
# CHLA SUMMARY
# =====================================================

if len(possible):

    chl = ds[possible[0]]

    values = chl.values

    values = values[
        np.isfinite(values)
    ]

    print("\nCHLOROPHYLL")

    print(
        "N valid:",
        len(values)
    )

    print(
        "Min:",
        np.nanmin(values)
    )

    print(
        "Mean:",
        np.nanmean(values)
    )

    print(
        "Median:",
        np.nanmedian(values)
    )

    print(
        "Max:",
        np.nanmax(values)
    )

# =====================================================
# YEARLY COVERAGE
# =====================================================

coverage = pd.DataFrame(
    {
        "date": dates
    }
)

coverage["year"] = (
    coverage["date"]
    .dt.year
)

coverage["month"] = (
    coverage["date"]
    .dt.month
)

years = (
    coverage.groupby("year")
    .size()
    .reset_index(
        name="files"
    )
)

years.to_csv(
    "modis_yearly_coverage.csv",
    index=False
)

# =====================================================
# MISSING DATES
# =====================================================

pd.DataFrame(
    {
        "missing_date": missing
    }
).to_csv(
    "modis_missing_dates.csv",
    index=False
)

# =====================================================
# SAVE DATASET METADATA
# =====================================================

meta = pd.DataFrame(
    {
        "property": [
            "n_files",
            "start_date",
            "end_date",
            "missing_days"
        ],
        "value": [
            len(files),
            min(dates),
            max(dates),
            len(missing)
        ]
    }
)

meta.to_csv(
    "modis_metadata.csv",
    index=False
)

print("\nWRITTEN")

print("modis_metadata.csv")
print("modis_variables.csv")
print("modis_yearly_coverage.csv")
print("modis_missing_dates.csv")