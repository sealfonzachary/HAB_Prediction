import pandas as pd
import matplotlib.pyplot as plt

stations = pd.read_csv(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/stations/tidal_stations.csv"
)

# Keep only stations with coordinates
stations = stations.dropna(
    subset=["latitude", "longitude"]
)

fig, ax = plt.subplots(
    figsize=(12, 12)
)

ax.scatter(
    stations["longitude"],
    stations["latitude"],
    color="navy",
    s=8,
    alpha=0.8
)

for row in stations.itertuples():

    ax.text(
        row.longitude,
        row.latitude,
        row.station,
        fontsize=6
    )

ax.set_title(
    "Chesapeake Bay Water Quality Stations",
    fontsize=16
)

ax.set_xlabel(
    "Longitude",
    fontsize=14
)

ax.set_ylabel(
    "Latitude",
    fontsize=14
)

ax.grid(alpha=0.3)

plt.tight_layout()

plt.savefig(
    "chesapeake_stations.png",
    dpi=300
)

plt.show()