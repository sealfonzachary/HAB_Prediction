"""Quick look at station WQ + MODIS data. Samples files so it runs fast.
Writes results to CSVs in OUTDIR (nothing printed except a short status)."""
import re
from pathlib import Path
import numpy as np
import pandas as pd

# ---------------- SETTINGS ----------------
WQ_ROOT = Path("/glade/derecho/scratch/zacharys/HAB_Prediction/data/wq_by_station")
INVENTORY = "/glade/u/home/zacharys/HAB_Prediction/data/analysis/station_inventory.csv"
MIN_YEARS = 20
N_STATIONS = 25          # how many stations to sample (raise for a fuller look)
VARIABLES = ["CHLA", "WTEMP", "SALINITY", "DO", "TN", "TP",
             "SECCHI", "TSS", "DIN", "NH4F", "NO3F", "PO4F"]

MODIS_DIR = Path("/glade/derecho/scratch/zacharys/HAB_Prediction/data/modis")  # EDIT
MODIS_GLOB = "**/*.nc"
MODIS_VAR = "chlor_a"    # EDIT if different
N_MODIS_FILES = 40       # evenly spaced sample

OUTDIR = Path("quick_check")
OUTDIR.mkdir(exist_ok=True)

wq_checks, modis_checks = [], []   # lists of (check, value)


def save(df, name, index=False):
    df.to_csv(OUTDIR / name, index=index)
    print(f"wrote {OUTDIR / name}")


# =====================================================
# STATIONS
# =====================================================
inv = pd.read_csv(INVENTORY)
good = sorted(inv.loc[inv["years_present"] >= MIN_YEARS, "station"])
wq_checks.append(("stations_meeting_min_years", len(good)))
rng = np.random.default_rng(0)
sample = sorted(rng.choice(good, size=min(N_STATIONS, len(good)), replace=False))
wq_checks.append(("stations_sampled", len(sample)))

want = {"sampledate", "parameter", "measurevalue", "unit", "layer",
        "latitude", "longitude", "qualifier"}
frames, problems = [], []
for st in sample:
    d = WQ_ROOT / st
    if not d.exists():
        problems.append(f"{st}: folder missing")
        continue
    for f in d.glob("*.csv"):
        try:
            x = pd.read_csv(f, usecols=lambda c: c.lower() in want, low_memory=False)
            x.columns = [c.lower() for c in x.columns]
            x["station"] = st
            frames.append(x)
        except Exception as e:
            problems.append(f"{st}/{f.name}: {type(e).__name__}")

wq_checks.append(("load_problems_count", len(problems)))
for i, p in enumerate(problems[:20]):
    wq_checks.append((f"load_problem_{i + 1}", p))

if not frames:
    save(pd.DataFrame(wq_checks, columns=["check", "value"]), "wq_checks.csv")
    raise SystemExit("No station data loaded; see wq_checks.csv")

wq = pd.concat(frames, ignore_index=True)
wq_checks.append(("rows_loaded", len(wq)))
wq_checks.append(("stations_loaded", wq["station"].nunique()))
wq_checks.append(("columns_found", ";".join(wq.columns)))

wq["parameter"] = wq["parameter"].astype(str).str.upper().str.strip()
wq["date"] = pd.to_datetime(wq["sampledate"], errors="coerce")
wq["value"] = pd.to_numeric(wq["measurevalue"], errors="coerce")

# parameter names present (check spelling of your variables)
pn = wq["parameter"].value_counts().rename_axis("parameter").reset_index(name="rows")
pn["is_target_variable"] = pn["parameter"].isin(VARIABLES)
save(pn, "wq_parameter_names.csv")
wq_checks.append(("target_variables_not_found",
                  ";".join(v for v in VARIABLES if v not in set(wq["parameter"])) or "none"))

w = wq[wq["parameter"].isin(VARIABLES)]

# per-variable summary
rows = []
for v, g in w.groupby("parameter"):
    x = g["value"]
    rows.append({
        "variable": v, "rows": len(g), "stations": g["station"].nunique(),
        "first_date": g["date"].min(), "last_date": g["date"].max(),
        "bad_date": int(g["date"].isna().sum()),
        "bad_value": int(x.isna().sum()),
        "zeros": int((x == 0).sum()), "negative": int((x < 0).sum()),
        "min": x.min(), "p01": x.quantile(.01), "median": x.median(),
        "p99": x.quantile(.99), "max": x.max(),
        "units": ";".join(sorted(g["unit"].dropna().astype(str).unique())[:5])
                 if "unit" in g.columns else "n/a",
    })
save(pd.DataFrame(rows).round(4), "wq_variable_summary.csv")

# other checks
key = ["station", "parameter", "date"] + (["layer"] if "layer" in w.columns else [])
wq_checks.append(("exact_duplicate_rows", int(w.duplicated(key + ["value"]).sum())))
wq_checks.append(("conflicting_duplicates",
                  int((w.groupby(key)["value"].nunique() > 1).sum())))
for col in ("layer", "qualifier"):
    if col in w.columns:
        for k, n in w[col].fillna("<blank>").value_counts().head(15).items():
            wq_checks.append((f"{col}={k}", int(n)))

# CHLA sampling gaps
c = w[w["parameter"] == "CHLA"].dropna(subset=["date"])
gaps = (c.drop_duplicates(["station", "date"]).sort_values(["station", "date"])
          .groupby("station")["date"].diff().dt.days.dropna())
if len(gaps):
    for k, v in gaps.describe(percentiles=[.1, .5, .9]).items():
        wq_checks.append((f"chla_gap_days_{k}", round(float(v), 1)))

save(pd.DataFrame(wq_checks, columns=["check", "value"]), "wq_checks.csv")

# samples per year x variable
spy = (w.groupby([w["date"].dt.year.rename("year"), "parameter"]).size()
         .unstack(fill_value=0))
save(spy, "wq_samples_per_year.csv", index=True)

# =====================================================
# MODIS
# =====================================================
try:
    import xarray as xr
except ImportError:
    xr = None

files = sorted(MODIS_DIR.glob(MODIS_GLOB)) if MODIS_DIR.exists() else []
modis_checks.append(("xarray_installed", xr is not None))
modis_checks.append(("modis_dir_exists", MODIS_DIR.exists()))
modis_checks.append(("files_found", len(files)))

if xr is None or not files:
    save(pd.DataFrame(modis_checks, columns=["check", "value"]), "modis_checks.csv")
    raise SystemExit("MODIS skipped; see modis_checks.csv")

modis_checks.append(("first_file", files[0].name))
modis_checks.append(("last_file", files[-1].name))


def fdate(p):
    m = re.search(r"(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})(?!\d)", p.name)
    try:
        return pd.Timestamp(int(m[1]), int(m[2]), int(m[3])) if m else pd.NaT
    except ValueError:
        return pd.NaT


dates = pd.Series([fdate(f) for f in files])
modis_checks.append(("dates_parsed_from_filenames", int(dates.notna().sum())))
if dates.notna().any():
    d = dates.dropna()
    full = pd.date_range(d.min(), d.max())
    modis_checks += [
        ("date_min", d.min().date()), ("date_max", d.max().date()),
        ("duplicate_dates", int(d.duplicated().sum())),
        ("calendar_days_in_range", len(full)),
        ("calendar_days_without_file", len(full.difference(d))),
    ]
    for yr, n in d.dt.year.value_counts().sort_index().items():
        modis_checks.append((f"files_in_{yr}", int(n)))

with xr.open_dataset(files[0]) as ds:
    modis_checks.append(("first_file_data_vars", ";".join(ds.data_vars)))
    modis_checks.append(("first_file_dims", ";".join(f"{k}={v}" for k, v in ds.sizes.items())))
    has_var = MODIS_VAR in ds
modis_checks.append((f"variable_{MODIS_VAR}_present", has_var))
if not has_var:
    save(pd.DataFrame(modis_checks, columns=["check", "value"]), "modis_checks.csv")
    raise SystemExit(f"'{MODIS_VAR}' not in file; see modis_checks.csv for variable names")

idx = np.linspace(0, len(files) - 1, min(N_MODIS_FILES, len(files))).astype(int)
rows, bad = [], []
for i in idx:
    f = files[i]
    try:
        with xr.open_dataset(f) as ds:
            a = ds[MODIS_VAR].values.astype("float64")
    except Exception as e:
        bad.append(f"{f.name}: {type(e).__name__}")
        continue
    fin = np.isfinite(a)
    rows.append({"file": f.name, "date": fdate(f), "shape": str(a.shape),
                 "valid_frac": fin.mean(),
                 "min": a[fin].min() if fin.any() else np.nan,
                 "median": np.median(a[fin]) if fin.any() else np.nan,
                 "max": a[fin].max() if fin.any() else np.nan,
                 "n_zero_or_negative": int((a[fin] <= 0).sum()),
                 "n_gt_100": int((a[fin] > 100).sum())})

r = pd.DataFrame(rows)
save(r.round(4), "modis_scene_summary.csv")

modis_checks.append(("scenes_sampled", len(r)))
modis_checks.append(("scenes_failed_to_open", len(bad)))
for i, b in enumerate(bad[:10]):
    modis_checks.append((f"open_failure_{i + 1}", b))
if len(r):
    modis_checks += [
        ("valid_frac_median", round(r["valid_frac"].median(), 3)),
        ("valid_frac_min", round(r["valid_frac"].min(), 3)),
        ("valid_frac_max", round(r["valid_frac"].max(), 3)),
        ("scenes_under_5pct_valid", int((r["valid_frac"] < 0.05).sum())),
        ("distinct_grid_shapes", int(r["shape"].nunique())),
    ]
save(pd.DataFrame(modis_checks, columns=["check", "value"]), "modis_checks.csv")