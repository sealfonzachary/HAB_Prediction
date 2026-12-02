import pandas as pd
import matplotlib.pyplot as plt

# =====================================================
# SETTINGS
# =====================================================

MIN_YEARS = 20


inventory = pd.read_csv(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/station_inventory.csv"
)

# =====================================================
# FILTER
# =====================================================

stations = inventory[
    (inventory["years_present"] >= MIN_YEARS)
].copy()

print(
    f"{len(stations)} significant stations"
)

# =====================================================
# PLOT
# =====================================================

fig, ax = plt.subplots(
    figsize=(12, 12)
)

# smaller dots
ax.scatter(
    stations["longitude"],
    stations["latitude"],
    s=4,
    color="navy",
    alpha=0.8
)

# larger labels
for row in stations.itertuples():

    ax.text(
        row.longitude,
        row.latitude,
        row.station,
        fontsize=7
    )

ax.set_title(
    f"Chesapeake Bay Stations with Significant Chl-a Data\n"
    f"(>= {MIN_YEARS} years observations)",
    fontsize=14
)

ax.set_xlabel("Longitude")
ax.set_ylabel("Latitude")

ax.grid(alpha=0.3)

plt.tight_layout()

plt.savefig(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/analysis/maps/significant_chla_stations.png",
    dpi=300
)

plt.show()