"""
Map the Chesapeake Bay water-quality stations that have significant chlorophyll-a data.

Reads the tables written by analyze_wq_stations.py and creates, in <OUT_DIR>:
  stations_overview.png            whole Bay, every candidate station labelled
  stations_upper_bay.png, ..._middle_bay.png, ..._lower_bay.png    zoomed maps, bigger labels
  stations_interactive.html        zoom/pan map: hover for name, click for details, toggle programs

Colour = monitoring program (as recorded in your data), size = number of chl-a samples,
grey dots = stations with some chl-a that did not meet the "significant" threshold.

Run:  python map_stations.py
Needs: pandas, matplotlib. Optional (nicer output): cartopy (coastline/states), adjustText
(label de-overlap), folium (interactive map). Whatever is missing is skipped with a message.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

try:
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature
    HAS_CARTOPY = True
except ImportError:
    HAS_CARTOPY = False
try:
    from adjustText import adjust_text
    HAS_ADJUST = True
except ImportError:
    HAS_ADJUST = False
try:
    import folium
    HAS_FOLIUM = True
except ImportError:
    HAS_FOLIUM = False

# ===================== EDIT THESE (optional) =====================
# The script uses the first of these folders that contains station_summary.csv
ANALYSIS_DIRS = [Path("/glade/derecho/scratch/zacharys/HAB_Prediction/data/analysis"),
                 Path("/glade/u/home/zacharys/HAB_Prediction/data/analysis")]
MIN_GOOD_YEARS = 15              # "significant" = at least this many years with enough chl-a samples
SHOW_OTHER_STATIONS = True       # grey dots for stations with chl-a that don't meet the threshold
PERMANENT_LABELS = False         # interactive map: True = always show names (cluttered until zoomed in)
# (lon_min, lon_max, lat_min, lat_max)
OVERVIEW_BOX = (-77.8, -75.2, 36.7, 39.9)
ZOOM_REGIONS = {
    "upper_bay":  (-76.9, -75.7, 38.9, 39.75),
    "middle_bay": (-77.4, -75.7, 37.9, 39.0),
    "lower_bay":  (-77.5, -75.7, 36.8, 38.1),
}
# =================================================================

ANALYSIS_DIR = next((d for d in ANALYSIS_DIRS if (d / "station_summary.csv").exists()), None)
if ANALYSIS_DIR is None:
    lines = ["Could not find station_summary.csv. Looked in:"]
    for d in ANALYSIS_DIRS:
        lines.append(f"  {d}  ->  " + (", ".join(sorted(f.name for f in d.iterdir())) or "(empty)") if d.exists() else f"  {d}  ->  (folder does not exist)")
    lines.append("Run analyze_wq_stations.py first, or add the folder that holds station_summary.csv to ANALYSIS_DIRS.")
    sys.exit("\n".join(lines))
OUT_DIR = ANALYSIS_DIR / "maps"
OUT_DIR.mkdir(parents=True, exist_ok=True)
print(f"Reading tables from {ANALYSIS_DIR}")
PALETTE = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#17becf", "#e377c2"]


def load(name):
    d = pd.read_csv(ANALYSIS_DIR / name, dtype={"station": str})
    d["latitude"] = pd.to_numeric(d["latitude"], errors="coerce")
    d["longitude"] = pd.to_numeric(d["longitude"], errors="coerce")
    return d.dropna(subset=["latitude", "longitude"])


summary = load("station_summary.csv")
cand = summary[summary["chla_good_years"] >= MIN_GOOD_YEARS].copy()
others = summary[(summary["chla_rows"] > 0) & (summary["chla_good_years"] < MIN_GOOD_YEARS)]
cand["program"] = cand["program"].fillna("unknown").replace("", "unknown")
programs = list(cand["program"].value_counts().index)
color = {p: PALETTE[i % len(PALETTE)] for i, p in enumerate(programs)}
cand["color"] = cand["program"].map(color)
cand["size"] = 25 + 160 * np.sqrt(cand["chla_rows"] / cand["chla_rows"].max())
print(f"{len(cand)} stations with >= {MIN_GOOD_YEARS} good chl-a years")
print(cand["program"].value_counts().to_string())


def in_box(d, box):
    lo, hi, la, lb = box
    return d[(d.longitude >= lo) & (d.longitude <= hi) & (d.latitude >= la) & (d.latitude <= lb)]


def draw(df, oth, box, path, title, label_size, figsize, use_cartopy):
    if use_cartopy:
        fig = plt.figure(figsize=figsize)
        ax = plt.axes(projection=ccrs.PlateCarree())
        ax.set_extent(box, crs=ccrs.PlateCarree())
        ax.add_feature(cfeature.OCEAN.with_scale("10m"), facecolor="#dbe9f4")
        ax.add_feature(cfeature.LAND.with_scale("10m"), facecolor="#f4f1e8")
        ax.add_feature(cfeature.LAKES.with_scale("10m"), facecolor="#dbe9f4", edgecolor="none")
        ax.add_feature(cfeature.RIVERS.with_scale("10m"), edgecolor="#a9c9e4", linewidth=0.6)
        ax.add_feature(cfeature.STATES.with_scale("10m"), edgecolor="#999999", linewidth=0.5, facecolor="none")
        ax.add_feature(cfeature.COASTLINE.with_scale("10m"), linewidth=0.6, edgecolor="#555555")
        ax.gridlines(draw_labels=True, linewidth=0.3, color="gray", alpha=0.5)
        kw = {"transform": ccrs.PlateCarree()}
    else:
        fig, ax = plt.subplots(figsize=figsize)
        ax.set_xlim(box[0], box[1]); ax.set_ylim(box[2], box[3])
        ax.set_aspect(1 / np.cos(np.radians((box[2] + box[3]) / 2)))
        ax.set_facecolor("#f4f1e8"); ax.grid(True, lw=0.3, color="gray", alpha=0.5)
        ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
        kw = {}

    if SHOW_OTHER_STATIONS and len(oth):
        ax.scatter(oth.longitude, oth.latitude, s=6, c="#9a9a9a", alpha=0.6, zorder=3, **kw)
    ax.scatter(df.longitude, df.latitude, s=df["size"], c=df["color"], edgecolor="black",
               linewidth=0.4, alpha=0.9, zorder=4, **kw)

    texts = [ax.text(r.longitude, r.latitude, r.station, fontsize=label_size, zorder=6, **kw)
             for r in df.itertuples()]
    if HAS_ADJUST:
        adjust_text(texts, ax=ax, arrowprops=dict(arrowstyle="-", lw=0.3, color="#444444"))
    else:
        for t in texts:                                   # simple fixed offset
            t.set_position((t.get_position()[0] + 0.006, t.get_position()[1] + 0.004))

    handles = [Line2D([], [], marker="o", ls="", markerfacecolor=color[p], markeredgecolor="black",
                      markersize=8, label=f"{p} ({(df['program'] == p).sum()})") for p in programs
               if (df["program"] == p).any()]
    if SHOW_OTHER_STATIONS:
        handles.append(Line2D([], [], marker="o", ls="", markerfacecolor="#9a9a9a", markeredgecolor="#9a9a9a", markersize=4,
                              label="other stations with some chl-a"))
    ax.legend(handles=handles, title="Program\n(marker size = # chl-a samples)", loc="upper left",
              bbox_to_anchor=(1.02, 1.0), fontsize=9, title_fontsize=9, framealpha=0.9)
    ax.set_title(f"{title}\n{len(df)} stations with >= {MIN_GOOD_YEARS} years of chlorophyll-a data (2000-2025)")
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"  wrote {path.name} ({len(df)} stations labelled)")


def make_static(box, name, title, label_size, figsize):
    df, oth = in_box(cand, box), in_box(others, box)
    if df.empty:
        print(f"  {name}: no stations in this box, skipped")
        return
    path = OUT_DIR / name
    if HAS_CARTOPY:
        try:
            draw(df, oth, box, path, title, label_size, figsize, True)
            return
        except Exception as e:                      # e.g. Natural Earth data could not be downloaded
            print(f"  cartopy basemap failed ({type(e).__name__}: {e}); drawing without coastline")
    draw(df, oth, box, path, title, label_size, figsize, False)


if not HAS_CARTOPY:
    print("cartopy not installed: static maps will have no coastline (pip install cartopy)")
if not HAS_ADJUST:
    print("adjustText not installed: labels may overlap (pip install adjustText)")

outside = len(cand) - len(in_box(cand, OVERVIEW_BOX))
if outside:
    print(f"{outside} stations lie outside OVERVIEW_BOX (they are in the interactive map)")
make_static(OVERVIEW_BOX, "stations_overview.png", "Chesapeake Bay water-quality stations", 4.5, (14, 17))
for key, box in ZOOM_REGIONS.items():
    make_static(box, f"stations_{key}.png", f"Chesapeake Bay water-quality stations: {key.replace('_', ' ')}", 7, (13, 13))

# ------------------------------------------------------------------ interactive map
if HAS_FOLIUM:
    m = folium.Map(location=[cand.latitude.mean(), cand.longitude.mean()], zoom_start=8, tiles="CartoDB positron")
    groups = {p: folium.FeatureGroup(name=f"{p} ({(cand.program == p).sum()})").add_to(m) for p in programs}
    if SHOW_OTHER_STATIONS:
        og = folium.FeatureGroup(name="other stations with some chl-a", show=False).add_to(m)
        for r in others.itertuples():
            folium.CircleMarker([r.latitude, r.longitude], radius=2, color="#888888", weight=0, fill=True,
                                fill_opacity=0.6, tooltip=r.station).add_to(og)
    for r in cand.itertuples():
        info = (f"<b>{r.station}</b><br>Program: {r.program}<br>Name pattern: {r.name_pattern}<br>"
                f"Chl-a: {r.chla_rows:,} samples, {r.chla_good_years} good years ({r.chla_first}-{r.chla_last})<br>"
                f"{r.latitude:.4f}, {r.longitude:.4f}")
        folium.CircleMarker([r.latitude, r.longitude], radius=4 + 8 * np.sqrt(r.chla_rows / cand.chla_rows.max()),
                            color="black", weight=1, fill=True, fill_color=r.color, fill_opacity=0.85,
                            tooltip=folium.Tooltip(r.station, permanent=PERMANENT_LABELS),
                            popup=folium.Popup(info, max_width=320)).add_to(groups[r.program])
    m.fit_bounds([[cand.latitude.min(), cand.longitude.min()], [cand.latitude.max(), cand.longitude.max()]])
    folium.LayerControl(collapsed=False).add_to(m)
    m.save(str(OUT_DIR / "stations_interactive.html"))
    print("  wrote stations_interactive.html (download it and open in a browser)")
else:
    print("folium not installed: skipped the interactive map (pip install folium)")
print(f"\nMaps are in {OUT_DIR}")