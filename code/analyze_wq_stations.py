"""
Analyze the big water-quality CSV: which stations have long, regular chlorophyll-a records?
Reads the CSV once (in chunks) and writes tables to <OUT_DIR>:

  station_summary.csv    one row per station: location, years, rows, chl-a coverage, program, name pattern
  candidate_stations.csv stations with enough chl-a years (thresholds below)
  name_patterns.csv      station-name patterns -> counts, example names, which programs use them
  parameter_summary.csv  every parameter: units, rows, stations, year range
  coverage_by_year.csv   rows / stations / chl-a stations per year
  chla_samples.csv       every chlorophyll-a measurement (ready for modelling)
  analysis_report.txt    the same highlights as printed on screen

Run:  python analyze_wq_stations.py
"""
import re
from pathlib import Path
import pandas as pd

# ===================== EDIT THESE (optional) =====================
IN_CSV  = Path("/glade/derecho/scratch/zacharys/HAB_Prediction/data/stations/water_quality_2000_2025.csv")
OUT_DIR = Path("/glade/derecho/scratch/zacharys/HAB_Prediction/data/analysis")
CHL_PATTERN = r"chl"            # matches parameter names containing "chl" (case-insensitive)
MIN_SAMPLES_PER_YEAR = 6        # a "good" year has at least this many chl-a measurements
MIN_GOOD_YEARS = 15             # candidate stations need at least this many good years
CHUNK_ROWS = 500_000
# =================================================================

OUT_DIR.mkdir(parents=True, exist_ok=True)
chla_path = OUT_DIR / "chla_samples.csv"
chla_path.unlink(missing_ok=True)

CHLA_COLS = ["station", "latitude", "longitude", "sampledate", "sampletime", "layer", "sampledepthm",
             "totaldepthm", "parameter", "measurevalue", "measureunit", "qualifier", "problem",
             "program", "project", "dataprovider"]

# ---------------------------------------------------------------- pass over the file
sy_parts, prov_parts, loc_parts, unit_parts = [], [], [], []
total = 0
for n, ch in enumerate(pd.read_csv(IN_CSV, chunksize=CHUNK_ROWS, dtype=str, low_memory=False), 1):
    ch.columns = [c.strip().lower() for c in ch.columns]
    ch["year"] = ch["sampledate"].str.extract(r"(\d{4})")[0].fillna("unknown")
    for c in ("program", "dataprovider", "project", "measureunit"):
        if c not in ch:
            ch[c] = ""
        ch[c] = ch[c].fillna("")
    sy_parts.append(ch.groupby(["station", "year", "parameter"]).size().rename("n").reset_index())
    prov_parts.append(ch.groupby(["station", "program", "dataprovider"]).size().rename("n").reset_index())
    loc_parts.append(ch.groupby("station")[["latitude", "longitude"]].first().reset_index())
    unit_parts.append(ch.groupby(["parameter", "measureunit"]).size().rename("n").reset_index())

    chl = ch[ch["parameter"].str.contains(CHL_PATTERN, case=False, na=False, regex=True)]
    if len(chl):
        chl[[c for c in CHLA_COLS if c in chl.columns]].to_csv(
            chla_path, mode="a", index=False, header=not chla_path.exists())
    total += len(ch)
    print(f"chunk {n}: {total:,} rows", flush=True)

sy = pd.concat(sy_parts).groupby(["station", "year", "parameter"], as_index=False)["n"].sum()
prov = pd.concat(prov_parts).groupby(["station", "program", "dataprovider"], as_index=False)["n"].sum()
loc = pd.concat(loc_parts).drop_duplicates("station")
units = pd.concat(unit_parts).groupby(["parameter", "measureunit"], as_index=False)["n"].sum()
is_chl = sy["parameter"].str.contains(CHL_PATTERN, case=False, na=False, regex=True)
chl_names = sorted(sy.loc[is_chl, "parameter"].unique())


# ---------------------------------------------------------------- station name patterns
def name_pattern(s):
    if re.fullmatch(r"\d{8}", s):                                  return "8-digit number"
    if re.fullmatch(r"CB\d\.\d[A-Z]{0,2}", s):                     return "CB mainstem (CBn.n)"
    if re.fullmatch(r"(TF|RET|LE|WE|WT|ET|EE)\d+\.\d+[A-Z0-9-]*", s): return "Bay Program tributary/segment code (TF/RET/LE/WE/WT/ET/EE)"
    if re.fullmatch(r"\d[A-Z]{3,5}\d{3}\.\d{2}", s) or re.fullmatch(r"\d-[A-Z]{3}\d{3}\.\d{2}", s):
        return "digit + river code + river mile (e.g. 2-JMS279.41)"
    if re.fullmatch(r"X[A-Z]{2}\d{4}", s):                         return "X + 2 letters + 4 digits (e.g. XDA0338)"
    if re.match(r"[A-Za-z]+\.", s):                                return "PREFIX.site (dotted)"
    if re.fullmatch(r"[A-Z]{2,4}\d{2,4}(\.\d+)?", s):              return "letters + digits (river/program code + number)"
    return "other"


st = sy.groupby("station").agg(rows=("n", "sum"), parameters=("parameter", "nunique")).join(
    sy[sy["year"] != "unknown"].groupby("station")["year"].agg(years="nunique", first_year="min", last_year="max"))
c = sy[is_chl].groupby(["station", "year"], as_index=False)["n"].sum()
good = c[c["n"] >= MIN_SAMPLES_PER_YEAR].groupby("station").size().rename("chla_good_years")
st = st.join(c.groupby("station").agg(chla_rows=("n", "sum"), chla_years=("year", "nunique"),
                                      chla_first=("year", "min"), chla_last=("year", "max"))).join(good)
top = prov.sort_values("n", ascending=False).drop_duplicates("station").set_index("station")[["program", "dataprovider"]]
st = st.join(top).join(loc.set_index("station"))
st[["rows", "chla_rows", "chla_years", "chla_good_years"]] = st[["rows", "chla_rows", "chla_years", "chla_good_years"]].fillna(0).astype(int)
st["name_pattern"] = [name_pattern(s) for s in st.index]
st = st.reset_index().sort_values(["chla_good_years", "chla_rows"], ascending=False)
st.to_csv(OUT_DIR / "station_summary.csv", index=False)

cand = st[st["chla_good_years"] >= MIN_GOOD_YEARS]
cand.to_csv(OUT_DIR / "candidate_stations.csv", index=False)

pat = st.groupby("name_pattern").agg(
    stations=("station", "count"), with_chla=("chla_rows", lambda x: int((x > 0).sum())),
    candidates=("chla_good_years", lambda x: int((x >= MIN_GOOD_YEARS).sum())),
    median_years=("years", "median"),
    examples=("station", lambda x: ", ".join(list(x)[:5])),
    top_programs=("program", lambda x: "; ".join(x[x != ""].value_counts().head(3).index)),
    top_providers=("dataprovider", lambda x: "; ".join(x[x != ""].value_counts().head(3).index)),
).sort_values("stations", ascending=False)
pat.to_csv(OUT_DIR / "name_patterns.csv")

unit_top = units.sort_values("n", ascending=False).drop_duplicates("parameter").set_index("parameter")["measureunit"]
par = sy.groupby("parameter").agg(rows=("n", "sum"), stations=("station", "nunique"),
                                  first_year=("year", "min"), last_year=("year", "max"))
par["unit"] = unit_top
par.sort_values("rows", ascending=False).to_csv(OUT_DIR / "parameter_summary.csv")

yr = sy.groupby("year").agg(rows=("n", "sum"), stations=("station", "nunique"))
yr["chla_stations"] = sy[is_chl].groupby("year")["station"].nunique()
yr["chla_rows"] = sy[is_chl].groupby("year")["n"].sum()
yr.fillna(0).astype(int).to_csv(OUT_DIR / "coverage_by_year.csv")

# ---------------------------------------------------------------- chl-a values (for picking a bloom threshold)
q_lines = []
if chla_path.exists():
    cv = pd.read_csv(chla_path, usecols=["parameter", "measurevalue", "measureunit"], dtype=str)
    cv["v"] = pd.to_numeric(cv["measurevalue"], errors="coerce")
    for (p, u), g in cv.groupby(["parameter", "measureunit"]):
        v = g["v"].dropna()
        if len(v):
            q = v.quantile([.5, .75, .9, .95, .99])
            q_lines.append(f"  {p} [{u}]: n={len(v):,}  median={q[.5]:.2f}  75%={q[.75]:.2f}  "
                           f"90%={q[.9]:.2f}  95%={q[.95]:.2f}  99%={q[.99]:.2f}  max={v.max():.1f}")

# ---------------------------------------------------------------- report
L = [f"Rows: {total:,}   Stations: {st['station'].nunique():,}   Parameters: {sy['parameter'].nunique()}",
     f"Years: {yr.index.min()} - {yr.index.max()}",
     f"Chlorophyll parameter names matched by '{CHL_PATTERN}': {chl_names}",
     f"Stations with any chl-a: {(st['chla_rows'] > 0).sum():,}",
     f"Candidate stations (>= {MIN_GOOD_YEARS} years with >= {MIN_SAMPLES_PER_YEAR} chl-a samples): {len(cand)}",
     "", "Chl-a value distribution (use to choose a bloom threshold):"] + (q_lines or ["  none found"]) + \
    ["", "Station-name patterns:", pat[["stations", "with_chla", "candidates", "examples", "top_programs"]].to_string(),
     "", "Top 25 candidate stations:",
     cand[["station", "name_pattern", "program", "chla_good_years", "chla_first", "chla_last", "chla_rows",
           "latitude", "longitude"]].head(25).to_string(index=False),
     "", "Coverage by year:", yr.fillna(0).astype(int).to_string()]
if len(chl_names) > 1:
    L.insert(3, "NOTE: more than one chlorophyll parameter matched; counts add them together. "
                "Tighten CHL_PATTERN if they are the same measurement.")
(OUT_DIR / "analysis_report.txt").write_text("\n".join(L))
print("\n" + "\n".join(L))
print(f"\nTables written to {OUT_DIR}")