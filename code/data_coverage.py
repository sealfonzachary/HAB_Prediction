"""
Data validity / coverage audit: Chesapeake Bay station water quality + MODIS chl-a.

Writes one text report (report.txt) and a handful of CSVs into OUTDIR.
Sections:
  A. Station WQ data
     A1 load + file problems          A5 per-station coverage
     A2 per-variable quality          A6 station x variable coverage
     A3 cleaning accounting           A7 year / month coverage
     A4 duplicates + qualifiers/layer A8 CHLA sampling interval
                                      A9 lag feasibility (can each lag be matched?)
  B. MODIS
     B1 file inventory + dates        B4 per-pixel valid-day frequency
     B2 per-scene validity (clouds)   B5 values at stations
     B3 value distribution            B6 MODIS vs in situ matchups

MODIS ASSUMPTIONS (edit in SETTINGS if wrong):
  - one file per day, each a 2-D (lat, lon) field of CHL in mg m-3 (= ug/L)
  - date is in the filename as YYYYMMDD (else falls back to time_coverage_start attr)
  - station lat/lon come from the WQ csvs (latitude/longitude cols) or the inventory
"""

import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# =====================================================
# SETTINGS
# =====================================================

WQ_ROOT = Path("/glade/derecho/scratch/zacharys/HAB_Prediction/data/wq_by_station")
INVENTORY_CSV = "/glade/u/home/zacharys/HAB_Prediction/data/analysis/station_inventory.csv"
MIN_YEARS = 20
OUTDIR = Path("data_validity")

VARIABLES = ["CHLA", "WTEMP", "SALINITY", "DO", "TN", "TP",
             "SECCHI", "TSS", "DIN", "NH4F", "NO3F", "PO4F"]

# Rough physical limits (adjust to your units). Values outside are flagged AND dropped.
PLAUSIBLE = {
    "CHLA": (0, 500),   "WTEMP": (-2, 40),  "SALINITY": (0, 40), "DO": (0, 20),
    "TN": (0, 20),      "TP": (0, 5),       "SECCHI": (0, 15),   "TSS": (0, 1000),
    "DIN": (0, 10),     "NH4F": (0, 5),     "NO3F": (0, 10),     "PO4F": (0, 2),
}

# If the WQ csvs have a LAYER column, set e.g. ["S", "AS"] to keep surface only for CHLA.
# None = keep everything (the report will show what layers exist).
CHLA_LAYER_FILTER = None

LAGS = [-30, -14, -7, 0, 7, 14, 21, 30, 45, 60, 90]
LAG_TOLERANCE_DAYS = 3

# --- MODIS ---
MODIS_DIR = Path("/glade/derecho/scratch/zacharys/HAB_Prediction/data/modis")  # EDIT
MODIS_GLOB = "**/*.nc"
MODIS_VAR = "chlor_a"
MODIS_LAT, MODIS_LON = "lat", "lon"
MODIS_VALID_RANGE = (0.01, 100.0)      # mg m-3, values outside = suspect
BBOX_MARGIN_DEG = 0.1                  # crop MODIS to station bbox + margin
STATION_BOX_HALF = 1                   # 1 -> 3x3 pixel box around each station
MATCH_WINDOWS_DAYS = [0, 1, 3]

# =====================================================
# HELPERS
# =====================================================

OUTDIR.mkdir(exist_ok=True)
REPORT = []


def out(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    REPORT.append(s)


def section(t):
    out("\n" + "=" * 78)
    out(t)
    out("=" * 78)


def save(df, name, index=True):
    df.to_csv(OUTDIR / name, index=index)
    out(f"  [saved {OUTDIR / name}]")


def show(df, **kw):
    with pd.option_context("display.max_rows", 200, "display.max_columns", 50,
                           "display.width", 200):
        out(df.to_string(**kw))


def longest_gap_days(dates):
    d = np.sort(pd.unique(dates))
    if len(d) < 2:
        return np.nan
    return float(np.max(np.diff(d)) / np.timedelta64(1, "D"))


# =====================================================
# A1. LOAD STATION DATA
# =====================================================

section("A1. LOAD STATION WATER-QUALITY DATA")

inv = pd.read_csv(INVENTORY_CSV)
good = sorted(set(inv.loc[inv["years_present"] >= MIN_YEARS, "station"]))
out(f"Inventory stations: {inv['station'].nunique()}  |  with >= {MIN_YEARS} years: {len(good)}")

REQUIRED = ["sampledate", "parameter", "measurevalue"]
OPTIONAL = ["unit", "latitude", "longitude", "layer", "depth",
            "qualifier", "problem", "source"]

recs, load_errors, missing_dirs, n_files = [], [], [], 0
param_counts = pd.Series(dtype=float)

for st in good:
    sdir = WQ_ROOT / st
    if not sdir.exists():
        missing_dirs.append(st)
        continue
    for f in sorted(sdir.glob("*.csv")):
        n_files += 1
        try:
            d = pd.read_csv(f, low_memory=False)
        except Exception as e:
            load_errors.append((str(f), repr(e)))
            continue
        d.columns = [c.lower() for c in d.columns]
        if not set(REQUIRED).issubset(d.columns):
            load_errors.append((str(f), f"missing columns; has {list(d.columns)[:8]}"))
            continue
        d["parameter"] = d["parameter"].astype(str).str.upper().str.strip()
        param_counts = param_counts.add(d["parameter"].value_counts(), fill_value=0)
        d = d[d["parameter"].isin(VARIABLES)]
        if d.empty:
            continue
        d = d[REQUIRED + [c for c in OPTIONAL if c in d.columns]].copy()
        d["station"] = st
        recs.append(d)

raw = pd.concat(recs, ignore_index=True)
out(f"Files read: {n_files}  |  files failed: {len(load_errors)}  |  "
    f"station dirs missing: {len(missing_dirs)}")
for fpath, err in load_errors[:15]:
    out(f"  FAILED {fpath}: {err}")
if missing_dirs:
    out(f"  Missing dirs (first 15): {missing_dirs[:15]}")
out(f"Rows for target variables: {len(raw):,}")
out("\nTop 25 parameter names in files (before filtering) - check for variants/typos of your variables:")
show(param_counts.sort_values(ascending=False).head(25).astype(int).to_frame("rows"))
out(f"Optional columns found: {[c for c in OPTIONAL if c in raw.columns]}")

raw["date"] = pd.to_datetime(raw["sampledate"], errors="coerce")
raw["value"] = pd.to_numeric(raw["measurevalue"], errors="coerce")

# =====================================================
# A2. PER-VARIABLE QUALITY
# =====================================================

section("A2. PER-VARIABLE DATA QUALITY (raw rows)")

key = ["station", "date"] + [c for c in ("layer", "depth") if c in raw.columns]
qrows = []
for var in VARIABLES:
    g = raw[raw["parameter"] == var]
    if g.empty:
        qrows.append({"variable": var, "n_rows": 0})
        continue
    v = g["value"]
    lo, hi = PLAUSIBLE[var]
    vv = v.dropna()
    med = vv.median()
    mad = (vv - med).abs().median()
    robust_out = ((vv - med).abs() > 5 * 1.4826 * mad).sum() if mad > 0 else 0
    dup = g.duplicated(key + ["value"]).sum()
    conflict = (g.groupby(key)["value"].nunique() > 1).sum()
    q = vv.quantile([.01, .05, .25, .5, .75, .95, .99])
    qrows.append({
        "variable": var,
        "n_rows": len(g),
        "n_stations": g["station"].nunique(),
        "first_date": g["date"].min(),
        "last_date": g["date"].max(),
        "span_years": round((g["date"].max() - g["date"].min()).days / 365.25, 1),
        "bad_date": int(g["date"].isna().sum()),
        "value_missing": int(g["measurevalue"].isna().sum()),
        "value_nonnumeric": int((g["measurevalue"].notna() & v.isna()).sum()),
        "zeros": int((v == 0).sum()),
        "negative": int((v < 0).sum()),
        "out_of_range": int(((v < lo) | (v > hi)).sum()),
        "robust_outliers_5MAD": int(robust_out),
        "exact_dup_rows": int(dup),
        "conflicting_dups": int(conflict),
        "mean": vv.mean(), "std": vv.std(), "min": vv.min(),
        "p01": q[.01], "p05": q[.05], "p25": q[.25], "median": q[.5],
        "p75": q[.75], "p95": q[.95], "p99": q[.99], "max": vv.max(),
        "units": ",".join(sorted(g["unit"].dropna().astype(str).unique()))
                 if "unit" in g.columns else "n/a",
    })
qtab = pd.DataFrame(qrows).set_index("variable")
show(qtab.T)
save(qtab, "variable_quality.csv")
out("\nNote: >1 unit string for a variable, or conflicting_dups > 0, needs resolving before analysis.")

# =====================================================
# A3. CLEANING ACCOUNTING
# =====================================================

section("A3. CLEANING ACCOUNTING")

ok = raw["date"].notna() & raw["value"].notna()
lo_hi = raw["parameter"].map(PLAUSIBLE)
in_range = pd.Series(
    [(a <= v <= b) if pd.notna(v) else False
     for v, (a, b) in zip(raw["value"], lo_hi)], index=raw.index)
keep = ok & in_range
if CHLA_LAYER_FILTER and "layer" in raw.columns:
    drop_layer = (raw["parameter"] == "CHLA") & ~raw["layer"].isin(CHLA_LAYER_FILTER)
    out(f"CHLA rows dropped by layer filter: {int(drop_layer.sum()):,}")
    keep &= ~drop_layer
out(f"Raw rows: {len(raw):,}")
out(f"  dropped (bad date or non-numeric value): {int((~ok).sum()):,}")
out(f"  dropped (outside plausible range):       {int((ok & ~in_range).sum()):,}")
out(f"  kept: {int(keep.sum()):,}  ({keep.mean():.1%})")
clean = raw[keep].copy()

daily = (clean.groupby(["station", "parameter", "date"], as_index=False)["value"].mean())
daily["year"] = daily["date"].dt.year
daily["month"] = daily["date"].dt.month
out(f"Daily station means (station x parameter x date): {len(daily):,}")
out(f"  rows averaged into a daily mean (multiple samples same day): "
    f"{len(clean) - len(daily):,}")

# =====================================================
# A4. QUALIFIERS / LAYERS / DEPTHS
# =====================================================

section("A4. QUALIFIERS, PROBLEM FLAGS, LAYERS, DEPTHS")

for col in ("qualifier", "problem", "layer", "source"):
    if col in raw.columns:
        out(f"\n{col.upper()} counts (top 15, all target variables):")
        show(raw[col].fillna("<blank>").value_counts().head(15).to_frame("rows"))
        if col == "layer":
            out("  CHLA by layer:")
            show(raw.loc[raw["parameter"] == "CHLA", "layer"]
                 .fillna("<blank>").value_counts().head(15).to_frame("rows"))
    else:
        out(f"\n(no '{col}' column in data)")
if "depth" in raw.columns:
    dd = pd.to_numeric(raw["depth"], errors="coerce")
    out("\nDEPTH (m) summary, all rows:")
    show(dd.describe().to_frame("depth"))
    out("Mixing surface and bottom samples in one daily mean can bias results; "
        "consider filtering by layer/depth.")

# =====================================================
# A5. PER-STATION COVERAGE
# =====================================================

section("A5. PER-STATION COVERAGE")

sd = daily.drop_duplicates(["station", "date"])
srows = []
for st, g in sd.groupby("station"):
    dts = np.sort(g["date"].values)
    gaps = np.diff(dts) / np.timedelta64(1, "D") if len(dts) > 1 else np.array([np.nan])
    dd_st = daily[daily["station"] == st]
    srows.append({
        "station": st,
        "n_sample_days": len(g),
        "first": g["date"].min(), "last": g["date"].max(),
        "span_years": round((g["date"].max() - g["date"].min()).days / 365.25, 1),
        "years_with_data": g["year"].nunique(),
        "median_interval_d": np.nanmedian(gaps),
        "longest_gap_d": np.nanmax(gaps),
        "n_variables": dd_st["parameter"].nunique(),
        "chla_days": int((dd_st["parameter"] == "CHLA").sum()),
    })
stn = pd.DataFrame(srows).set_index("station")
for c in ("latitude", "longitude"):
    if c in raw.columns:
        stn[c] = raw.groupby("station")[c].apply(
            lambda s: pd.to_numeric(s, errors="coerce").median())
out(f"Stations with any usable data: {len(stn)}")
show(stn.describe(include="all").T)
out("\nStations with fewest CHLA days (bottom 15):")
show(stn.sort_values("chla_days").head(15)[["chla_days", "span_years", "years_with_data"]])
save(stn, "station_summary.csv")

# =====================================================
# A6. STATION x VARIABLE COVERAGE
# =====================================================

section("A6. STATION x VARIABLE COVERAGE")

sv = (daily.groupby(["station", "parameter"])
      .agg(n_days=("date", "size"), first=("date", "min"), last=("date", "max"),
           n_years=("year", "nunique"))
      .reset_index())
sv["longest_gap_d"] = [
    longest_gap_days(daily.loc[(daily["station"] == s) & (daily["parameter"] == p), "date"])
    for s, p in zip(sv["station"], sv["parameter"])]
save(sv, "station_variable_coverage.csv", index=False)

piv = sv.pivot(index="station", columns="parameter", values="n_days").reindex(columns=VARIABLES)
out("Stations having each variable, and median days per station:")
show(pd.DataFrame({
    "n_stations": piv.notna().sum(),
    "median_days": piv.median(),
    "min_days": piv.min(), "max_days": piv.max(),
    "total_days": piv.sum()}))
has_chla = piv["CHLA"].notna()
out(f"\nStations with CHLA: {int(has_chla.sum())} of {len(piv)}")
out("Of those, stations ALSO having each predictor:")
show(piv.loc[has_chla].notna().sum().to_frame("stations_with_CHLA_and_var"))

# =====================================================
# A7. YEAR / MONTH COVERAGE
# =====================================================

section("A7. TEMPORAL COVERAGE (station-days)")

ymat = daily.groupby(["year", "parameter"]).size().unstack().reindex(columns=VARIABLES).fillna(0).astype(int)
ymat["n_stations_any"] = daily.groupby("year")["station"].nunique()
out("Station-days per year x variable:")
show(ymat)
save(ymat, "coverage_by_year.csv")

mmat = daily.groupby(["month", "parameter"]).size().unstack().reindex(columns=VARIABLES).fillna(0).astype(int)
out("\nStation-days per calendar month x variable (seasonal bias check):")
show(mmat)
save(mmat, "coverage_by_month.csv")

# =====================================================
# A8. CHLA SAMPLING INTERVAL
# =====================================================

section("A8. CHLA SAMPLING INTERVAL (determines which lags are resolvable)")

chla = daily[daily["parameter"] == "CHLA"][["station", "date", "value"]].rename(columns={"value": "chla"})
ivals = []
for st, g in chla.groupby("station"):
    d = np.sort(g["date"].values)
    if len(d) > 1:
        ivals.append(pd.Series(np.diff(d) / np.timedelta64(1, "D")))
iv = pd.concat(ivals, ignore_index=True)
out("Days between consecutive CHLA samples at the same station (pooled):")
show(iv.describe(percentiles=[.05, .25, .5, .75, .95]).to_frame("days"))
bins = [0, 1, 7, 10, 16, 31, 62, 366, np.inf]
labels = ["<=1", "2-7", "8-10", "11-16", "17-31", "32-62", "63-366", ">366"]
out("\nInterval distribution:")
show(pd.cut(iv, bins=bins, labels=labels).value_counts(normalize=True).reindex(labels)
     .mul(100).round(1).to_frame("percent"))

# =====================================================
# A9. LAG FEASIBILITY
# =====================================================

section(f"A9. LAG FEASIBILITY: % of CHLA station-days with a predictor sample "
        f"within +/-{LAG_TOLERANCE_DAYS} d of (date - lag)")

tol = pd.Timedelta(days=LAG_TOLERANCE_DAYS)
feas = {}
for var in VARIABLES:
    if var == "CHLA":
        continue
    pred = (daily[daily["parameter"] == var][["station", "date"]]
            .rename(columns={"date": "pred_date"}).assign(pred=1)
            .sort_values("pred_date"))
    if pred.empty:
        continue
    row = {}
    for lag in LAGS:
        t = chla.copy()
        t["lookup"] = t["date"] - pd.Timedelta(days=lag)
        t = t.sort_values("lookup")
        m = pd.merge_asof(t, pred, left_on="lookup", right_on="pred_date",
                          by="station", tolerance=tol, direction="nearest")
        row[lag] = 100 * m["pred"].notna().mean()
    feas[var] = row
feas = pd.DataFrame(feas).T.round(1)
feas.columns.name = "lag_days"
show(feas)
save(feas, "lag_feasibility.csv")
out("Low percentages = that lag can't be tested well with this tolerance.")

# =====================================================
# B. MODIS
# =====================================================

section("B1. MODIS FILE INVENTORY")

try:
    import xarray as xr
except ImportError:
    xr = None

files = sorted(MODIS_DIR.glob(MODIS_GLOB)) if MODIS_DIR.exists() else []
if xr is None or not files:
    out(f"Skipping MODIS: xarray installed={xr is not None}, files found={len(files)} "
        f"in {MODIS_DIR} (glob {MODIS_GLOB})")
else:
    def parse_date(path, ds):
        for m in re.finditer(r"(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})(?!\d)", path.name):
            try:
                return pd.Timestamp(int(m[1]), int(m[2]), int(m[3]))
            except ValueError:
                continue
        t = ds.attrs.get("time_coverage_start")
        return pd.Timestamp(t).normalize().tz_localize(None) if t else pd.NaT

    # station lat/lon
    if {"latitude", "longitude"}.issubset(stn.columns):
        sxy = stn[["latitude", "longitude"]].dropna()
    elif {"latitude", "longitude"}.issubset(inv.columns):
        sxy = inv.set_index("station")[["latitude", "longitude"]].dropna()
    elif {"lat", "lon"}.issubset(inv.columns):
        sxy = inv.set_index("station")[["lat", "lon"]].dropna()
        sxy.columns = ["latitude", "longitude"]
    else:
        sxy = pd.DataFrame(columns=["latitude", "longitude"])
    out(f"Stations with coordinates: {len(sxy)} of {len(stn)}")

    if len(sxy):
        lat0, lat1 = sxy["latitude"].min() - BBOX_MARGIN_DEG, sxy["latitude"].max() + BBOX_MARGIN_DEG
        lon0, lon1 = sxy["longitude"].min() - BBOX_MARGIN_DEG, sxy["longitude"].max() + BBOX_MARGIN_DEG
        out(f"Crop bbox: lat {lat0:.2f}..{lat1:.2f}, lon {lon0:.2f}..{lon1:.2f}")
    else:
        lat0 = lon0 = -np.inf
        lat1 = lon1 = np.inf
        out("No station coordinates -> no cropping, no station extraction/matchups.")

    scene_rows, stn_rows, bad_files = [], [], []
    vcount = None
    grid_lat = grid_lon = None
    sample_vals = []
    rng = np.random.default_rng(0)

    for f in files:
        try:
            with xr.open_dataset(f) as ds:
                date = parse_date(f, ds)
                da = ds[MODIS_VAR].squeeze(drop=True)
                la, lo = ds[MODIS_LAT].values, ds[MODIS_LON].values
                if grid_lat is None:
                    mlat = (la >= lat0) & (la <= lat1)
                    mlon = (lo >= lon0) & (lo <= lon1)
                    grid_lat, grid_lon = la[mlat], lo[mlon]
                    out(f"First file {f.name}: full grid {da.shape}, cropped "
                        f"{(len(grid_lat), len(grid_lon))}")
                    ilat, ilon = np.where(mlat)[0], np.where(mlon)[0]
                    vcount = np.zeros((len(grid_lat), len(grid_lon)), dtype=np.int32)
                    sidx = {}
                    for s, r in sxy.iterrows():
                        i = int(np.abs(grid_lat - r["latitude"]).argmin())
                        j = int(np.abs(grid_lon - r["longitude"]).argmin())
                        inside = (grid_lat.min() <= r["latitude"] <= grid_lat.max()
                                  and grid_lon.min() <= r["longitude"] <= grid_lon.max())
                        if inside:
                            sidx[s] = (i, j)
                arr = da.values[np.ix_(ilat, ilon)].astype("float64")
        except Exception as e:
            bad_files.append((f.name, repr(e)))
            continue
        if arr.shape != vcount.shape:
            bad_files.append((f.name, f"grid mismatch {arr.shape}"))
            continue

        finite = np.isfinite(arr)
        inrng = finite & (arr >= MODIS_VALID_RANGE[0]) & (arr <= MODIS_VALID_RANGE[1])
        vcount += inrng
        v = arr[finite]
        if v.size:
            sample_vals.append(rng.choice(v, size=min(2000, v.size), replace=False))
        scene_rows.append({
            "file": f.name, "date": date, "n_pixels": arr.size,
            "n_finite": int(finite.sum()), "n_in_range": int(inrng.sum()),
            "n_below_min": int((finite & (arr < MODIS_VALID_RANGE[0])).sum()),
            "n_above_max": int((finite & (arr > MODIS_VALID_RANGE[1])).sum()),
            "valid_frac": inrng.mean(),
            "scene_median": np.nanmedian(arr[inrng]) if inrng.any() else np.nan,
        })
        for s, (i, j) in sidx.items():
            box = arr[max(i - STATION_BOX_HALF, 0): i + STATION_BOX_HALF + 1,
                      max(j - STATION_BOX_HALF, 0): j + STATION_BOX_HALF + 1]
            b = box[np.isfinite(box) & (box >= MODIS_VALID_RANGE[0]) & (box <= MODIS_VALID_RANGE[1])]
            stn_rows.append({"station": s, "date": date, "n_box_valid": b.size,
                             "box_size": box.size,
                             "modis": np.median(b) if b.size else np.nan})

    scenes = pd.DataFrame(scene_rows)
    out(f"\nFiles found: {len(files)}  |  read OK: {len(scenes)}  |  failed: {len(bad_files)}")
    for fn, err in bad_files[:10]:
        out(f"  FAILED {fn}: {err}")
    out(f"Files with unparseable date: {int(scenes['date'].isna().sum())}")
    scenes = scenes.dropna(subset=["date"]).sort_values("date")
    out(f"Date range: {scenes['date'].min().date()} -> {scenes['date'].max().date()}  "
        f"({(scenes['date'].max() - scenes['date'].min()).days / 365.25:.1f} yr)")
    dup_dates = int(scenes["date"].duplicated().sum())
    out(f"Duplicate dates (multiple files same day): {dup_dates}")
    allday = pd.date_range(scenes["date"].min(), scenes["date"].max(), freq="D")
    missing_days = allday.difference(scenes["date"])
    out(f"Calendar days in range: {len(allday)}  |  days with no file: {len(missing_days)} "
        f"({len(missing_days) / len(allday):.1%})")

    # ---------- B2
    section("B2. MODIS PER-SCENE VALIDITY (cloud / mask loss)")
    scenes["year"] = scenes["date"].dt.year
    scenes["month"] = scenes["date"].dt.month
    out("Valid-pixel fraction per scene (cropped region):")
    show(scenes["valid_frac"].describe(percentiles=[.05, .25, .5, .75, .95]).to_frame("valid_frac"))
    for thr in (0.01, 0.1, 0.25, 0.5):
        out(f"  scenes with valid_frac >= {thr:>4}: {(scenes['valid_frac'] >= thr).mean():.1%}")
    byy = scenes.groupby("year").agg(
        n_files=("file", "size"), mean_valid_frac=("valid_frac", "mean"),
        scenes_ge_10pct=("valid_frac", lambda s: (s >= 0.1).sum()))
    out("\nBy year:")
    show(byy.round(3))
    bym = scenes.groupby("month").agg(
        n_files=("file", "size"), mean_valid_frac=("valid_frac", "mean"),
        scenes_ge_10pct=("valid_frac", lambda s: (s >= 0.1).sum()))
    out("\nBy calendar month (winter cloud/ice and summer coverage):")
    show(bym.round(3))
    save(scenes.drop(columns=["year", "month"]), "modis_scene_summary.csv", index=False)

    # ---------- B3
    section("B3. MODIS VALUE DISTRIBUTION (sampled finite pixels)")
    sv_all = np.concatenate(sample_vals) if sample_vals else np.array([])
    if sv_all.size:
        show(pd.Series(sv_all).describe(percentiles=[.01, .05, .25, .5, .75, .95, .99]).to_frame(MODIS_VAR))
    out(f"Total pixels below {MODIS_VALID_RANGE[0]}: {int(scenes['n_below_min'].sum()):,}  |  "
        f"above {MODIS_VALID_RANGE[1]}: {int(scenes['n_above_max'].sum()):,}")

    # ---------- B4
    section("B4. PER-PIXEL FREQUENCY OF VALID OBSERVATIONS")
    frac = vcount / max(len(scenes), 1)
    out("Fraction of scenes in which each pixel is valid:")
    show(pd.Series(frac.ravel()).describe(percentiles=[.05, .25, .5, .75, .95]).to_frame("valid_day_frac"))
    out(f"Pixels never valid: {(vcount == 0).mean():.1%} (land / permanently masked / turbid-flagged)")
    out(f"Pixels valid on >=10% of days: {(frac >= 0.1).mean():.1%}")

    # ---------- B5
    section("B5. MODIS AT STATIONS (3x3 box median)")
    if stn_rows:
        ms = pd.DataFrame(stn_rows).dropna(subset=["date"])
        ms["valid"] = ms["modis"].notna()
        per = ms.groupby("station").agg(
            n_scenes=("date", "size"), n_valid_days=("valid", "sum"),
            first_valid=("date", lambda s: s[ms.loc[s.index, "valid"]].min()),
            last_valid=("date", lambda s: s[ms.loc[s.index, "valid"]].max()),
            mean_box_valid=("n_box_valid", "mean"), median_modis=("modis", "median"))
        per["valid_pct"] = 100 * per["n_valid_days"] / per["n_scenes"]
        out(f"Stations extracted: {len(per)} (stations outside the grid are skipped: "
            f"{len(sxy) - len(per)})")
        show(per.describe(include="all").T)
        out("\nStations with lowest MODIS valid %:")
        show(per.sort_values("valid_pct").head(15).round(2))
        save(per, "modis_station_summary.csv")
    else:
        ms = pd.DataFrame()
        out("No station extractions (missing coordinates or stations outside grid).")

    # ---------- B6
    section("B6. MODIS vs IN SITU CHLA MATCHUPS (daily station means)")
    if len(ms):
        mod = (ms.dropna(subset=["modis"])[["station", "date", "modis"]]
               .sort_values("date"))
        c = chla[chla["station"].isin(mod["station"].unique())].copy()
        in_period = c[(c["date"] >= scenes["date"].min()) & (c["date"] <= scenes["date"].max())]
        out(f"In situ CHLA station-days overall: {len(c):,}  |  inside MODIS period: {len(in_period):,}")
        mrows = []
        best = None
        for w in MATCH_WINDOWS_DAYS:
            m = pd.merge_asof(in_period.sort_values("date"), mod, on="date", by="station",
                              tolerance=pd.Timedelta(days=w), direction="nearest").dropna(subset=["modis"])
            if len(m) < 10:
                mrows.append({"window_days": w, "n": len(m)})
                continue
            x, y = m["modis"], m["chla"]
            pos = (x > 0) & (y > 0)
            lx, ly = np.log10(x[pos]), np.log10(y[pos])
            mrows.append({
                "window_days": w, "n": len(m),
                "yield_pct": 100 * len(m) / len(in_period),
                "n_stations": m["station"].nunique(),
                "spearman": x.corr(y, method="spearman"),
                "pearson_log10": lx.corr(ly),
                "bias_log10 (modis-insitu)": (lx - ly).mean(),
                "rmse_log10": float(np.sqrt(((lx - ly) ** 2).mean())),
                "median_ratio": float((x[pos] / y[pos]).median()),
                "modis_median": x.median(), "insitu_median": y.median(),
            })
            if w == max(MATCH_WINDOWS_DAYS):
                best = m
        mt = pd.DataFrame(mrows).set_index("window_days")
        show(mt.round(3))
        save(mt, "modis_matchup_stats.csv")
        if best is not None and len(best):
            best["year"] = best["date"].dt.year
            out(f"\nMatchups per year (window {max(MATCH_WINDOWS_DAYS)} d):")
            show(best.groupby("year").agg(
                n=("chla", "size"),
                spearman=("chla", lambda s: s.corr(best.loc[s.index, "modis"], method="spearman"))
            ).round(3))
            out("\nMatchups per station (top 15 by n):")
            show(best.groupby("station").size().sort_values(ascending=False).head(15).to_frame("n"))
        out("\nInterpretation: bias_log10 > 0 means MODIS overestimates. Standard ocean-colour "
            "chl algorithms commonly overestimate in turbid, CDOM-rich estuarine water.")
    else:
        out("No matchups possible.")

# =====================================================
# WRITE REPORT
# =====================================================

(OUTDIR / "report.txt").write_text("\n".join(REPORT))
print(f"\nFull report: {OUTDIR / 'report.txt'}")