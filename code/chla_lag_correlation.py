from pathlib import Path
import pandas as pd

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

TARGET = "CHLA"

PREDICTORS = [
    "WTEMP", "SALINITY", "DO", "TN", "TP",
    "SECCHI", "TSS", "DIN", "NH4F", "NO3F", "PO4F"
]

# Lags in days. Positive = predictor measured BEFORE chl-a.
# Negative = predictor measured AFTER chl-a.
LAGS = [-30, -14, -7, 0, 7, 14, 21, 30, 45, 60, 90]

TOLERANCE_DAYS = 7     # max gap between target lag date and actual predictor sample
MIN_PAIRS = 100        # skip lags with too few matched pairs

OUTFILE = "chla_lag_correlations.csv"

# =====================================================
# FILTER STATIONS
# =====================================================

good_stations = set(
    INVENTORY.loc[INVENTORY["years_present"] >= MIN_YEARS, "station"]
)
print(f"{len(good_stations)} stations retained")

# =====================================================
# LOAD DATA
# =====================================================

keep_vars = set(PREDICTORS + [TARGET])
records = []

for station in sorted(good_stations):
    station_dir = WQ_ROOT / station
    if not station_dir.exists():
        continue

    for csv_file in station_dir.glob("*.csv"):
        try:
            d = pd.read_csv(csv_file, low_memory=False)
            d.columns = [c.lower() for c in d.columns]
            d = d[["sampledate", "parameter", "measurevalue"]]
            d["parameter"] = d["parameter"].astype(str).str.upper()
            d = d[d["parameter"].isin(keep_vars)]
            if len(d):
                d["station"] = station
                records.append(d)
        except Exception:
            pass

df = pd.concat(records, ignore_index=True)
print(f"{len(df):,} records loaded")

df["sampledate"] = pd.to_datetime(df["sampledate"], errors="coerce")
df["measurevalue"] = pd.to_numeric(df["measurevalue"], errors="coerce")
df = df.dropna(subset=["sampledate", "measurevalue"])

# =====================================================
# DAILY STATION MEANS
# =====================================================

df["date"] = df["sampledate"].dt.normalize()

daily = (
    df.groupby(["station", "parameter", "date"], as_index=False)
      ["measurevalue"].mean()
)

chla = (
    daily[daily["parameter"] == TARGET]
    [["station", "date", "measurevalue"]]
    .rename(columns={"measurevalue": "chla"})
)

# =====================================================
# LAG CORRELATIONS
# =====================================================

tol = pd.Timedelta(days=TOLERANCE_DAYS)
rows = []

for var in PREDICTORS:

    pred = (
        daily[daily["parameter"] == var]
        [["station", "date", "measurevalue"]]
        .rename(columns={"date": "pred_date", "measurevalue": "pred"})
        .sort_values("pred_date")
    )

    if pred.empty:
        continue

    for lag in LAGS:

        target = chla.copy()
        target["lookup_date"] = target["date"] - pd.Timedelta(days=lag)
        target = target.sort_values("lookup_date")

        merged = pd.merge_asof(
            target,
            pred,
            left_on="lookup_date",
            right_on="pred_date",
            by="station",
            tolerance=tol,
            direction="nearest"
        ).dropna(subset=["chla", "pred"])

        n = len(merged)
        if n < MIN_PAIRS:
            continue

        r = merged["chla"].corr(merged["pred"], method="spearman")

        rows.append({
            "variable": var,
            "lag_days": lag,
            "spearman_r": r,
            "n_pairs": n
        })

lag_df = (
    pd.DataFrame(rows)
    .sort_values(["variable", "lag_days"])
)

lag_df.to_csv(OUTFILE, index=False)

# =====================================================
# CONSOLE SUMMARY (nothing extra written)
# =====================================================

print("\nSpearman r (rows = variable, cols = lag in days)")
print(
    lag_df.pivot(index="variable", columns="lag_days", values="spearman_r")
          .round(2)
)

best = (
    lag_df.loc[lag_df.groupby("variable")["spearman_r"]
               .apply(lambda s: s.abs().idxmax())]
    [["variable", "lag_days", "spearman_r", "n_pairs"]]
)
print("\nStrongest |r| per variable")
print(best.to_string(index=False))

print(f"\nWritten: {OUTFILE}")