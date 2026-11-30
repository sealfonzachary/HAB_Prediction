"""
Split the big water-quality CSV into one folder per station, one file per year:
    <OUT_DIR>/<STATION>/<STATION>_<YEAR>.csv
Also writes station_index.csv (station, id, lat, lon, rows, first/last date).
Run:  python split_wq_by_station.py
"""
import re, sys
from pathlib import Path
import pandas as pd

# ===================== EDIT THESE (optional) =====================
IN_CSV  = Path("/glade/derecho/scratch/zacharys/HAB_Prediction/data/stations/water_quality_2000_2025.csv")
OUT_DIR = Path("/glade/derecho/scratch/zacharys/HAB_Prediction/data/wq_by_station")
CHUNK_ROWS = 500_000
# =================================================================

if OUT_DIR.exists() and any(OUT_DIR.iterdir()):
    sys.exit(f"{OUT_DIR} already has files. Delete it or pick a new OUT_DIR "
             f"(re-running would append duplicate rows).")
OUT_DIR.mkdir(parents=True, exist_ok=True)

index = {}          # station -> summary row
total = 0
for n, chunk in enumerate(pd.read_csv(IN_CSV, chunksize=CHUNK_ROWS, dtype=str,
                                      keep_default_na=False, low_memory=False), 1):
    chunk.columns = [c.strip() for c in chunk.columns]
    lower = {c.lower(): c for c in chunk.columns}
    st, dt = lower["station"], lower["sampledate"]
    chunk["_station"] = chunk[st].str.replace(r"[^A-Za-z0-9._-]+", "_", regex=True).replace("", "UNKNOWN")
    chunk["_year"] = chunk[dt].str.extract(r"(\d{4})")[0].fillna("unknown")

    for (name, year), g in chunk.groupby(["_station", "_year"]):
        path = OUT_DIR / name / f"{name}_{year}.csv"
        path.parent.mkdir(exist_ok=True)
        g.drop(columns=["_station", "_year"]).to_csv(path, mode="a", index=False,
                                                     header=not path.exists())
        s = index.setdefault(name, {"station": name,
                                    "stationid": g[lower["stationid"]].iloc[0] if "stationid" in lower else "",
                                    "latitude": g[lower["latitude"]].iloc[0] if "latitude" in lower else "",
                                    "longitude": g[lower["longitude"]].iloc[0] if "longitude" in lower else "",
                                    "rows": 0, "first_date": "9999", "last_date": ""})
        s["rows"] += len(g)
        s["first_date"] = min(s["first_date"], g[dt].min())
        s["last_date"] = max(s["last_date"], g[dt].max())
    total += len(chunk)
    print(f"chunk {n}: {total:,} rows processed, {len(index)} stations so far", flush=True)

pd.DataFrame(index.values()).to_csv(OUT_DIR.parent / "station_index.csv", index=False)
print(f"\nDONE. {total:,} rows -> {len(index)} station folders in {OUT_DIR}")