import pandas as pd
import matplotlib.pyplot as plt
import cartopy.crs as ccrs
import cartopy.feature as cfeature


MIN_YEARS = 10

inventory = pd.read_csv(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data/station_inventory.csv"
)

# only stations with significant coverage
stations = inventory[
    inventory["years_present"] >= MIN_YEARS
].copy()

fig = plt.figure(figsize=(10, 14))

ax = plt.axes(
    projection=ccrs.PlateCarree()
)

ax.set_extent(
    [-77.8, -75.2, 36.7, 39.9]
)

ax.add_feature(
    cfeature.OCEAN,
    facecolor="#cfe8ff"
)

ax.add_feature(
    cfeature.LAND,
    facecolor="#f6f3ea"
)

ax.add_feature(
    cfeature.RIVERS,
    edgecolor="steelblue"
)

ax.add_feature(
    cfeature.COASTLINE,
    linewidth=0.7
)

ax.add_feature(
    cfeature.STATES,
    linewidth=0.3
)


ax.scatter(
    stations["longitude"],
    stations["latitude"],
    s=4,                    # smaller dots
    color="darkblue",
    transform=ccrs.PlateCarree(),
    zorder=5
)


for row in stations.itertuples():

    ax.text(
        row.longitude,
        row.latitude,
        row.station,
        fontsize=7,          # larger labels
        transform=ccrs.PlateCarree()
    )


ax.set_title(
    f"Chesapeake Bay Stations with ≥ {MIN_YEARS} Years of Data",
    fontsize=14
)

plt.savefig(
    "/glade/u/home/zacharys/HAB_Prediction/data/analysis/maps/chesapeake_stations.png",
    dpi=300,
    bbox_inches="tight"
)

plt.show()
