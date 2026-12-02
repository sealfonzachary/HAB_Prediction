import pandas as pd
import matplotlib.pyplot as plt
import cartopy.crs as ccrs
import cartopy.feature as cfeature


MIN_YEARS = 10

inventory = pd.read_csv(
    "/glade/u/home/zacharys/HAB_Prediction/data/analysis/station_inventory.csv"
)
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import cartopy.crs as ccrs
import cartopy.feature as cfeature

def plot_salinity_map(
    stations,
    wq_root="/glade/derecho/scratch/zacharys/HAB_Prediction/data/wq_by_station",
    outfile="/glade/u/home/zacharys/HAB_Prediction/data/analysis/maps/salinity_regimes.png",
):
    """
    Plot Chesapeake Bay stations colored by salinity regime.

    Uses all available station salinity observations to compute
    mean salinity at each station, interpolates a salinity surface,
    and draws regime boundaries:

        Tidal Fresh : < 0.5 ppt
        Oligohaline : 0.5-5 ppt
        Mesohaline  : 5-18 ppt
        Polyhaline  : >18 ppt
    """

    from pathlib import Path

    import cartopy.crs as ccrs
    import cartopy.feature as cfeature
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    from scipy.interpolate import griddata

    print("Computing station salinity climatologies...")

    wq_root = Path(wq_root)

    mean_salinity = {}

    # --------------------------------------------------
    # Compute mean salinity at each station
    # --------------------------------------------------

    for station in stations["station"]:

        station_dir = wq_root / station

        if not station_dir.exists():
            continue

        salinity = []

        for csv_file in station_dir.glob("*.csv"):

            try:

                df = pd.read_csv(
                    csv_file,
                    usecols=["parameter", "measureValue"],
                    low_memory=False,
                )

                df["parameter"] = (
                    df["parameter"]
                    .astype(str)
                    .str.upper()
                )

                vals = df.loc[
                    df["parameter"] == "SALINITY",
                    "measureValue",
                ]

                vals = pd.to_numeric(
                    vals,
                    errors="coerce",
                )

                salinity.extend(
                    vals.dropna().tolist()
                )

            except Exception:
                pass

        if len(salinity):

            mean_salinity[station] = np.mean(
                salinity
            )

    stations = stations.copy()

    stations["mean_salinity"] = (
        stations["station"]
        .map(mean_salinity)
    )

    stations = stations.dropna(
        subset=["mean_salinity"]
    )

    print(
        f"{len(stations)} stations with salinity data"
    )

    # --------------------------------------------------
    # Salinity classification
    # --------------------------------------------------

    def classify(x):

        if x < 0.5:
            return "Tidal Fresh"

        elif x < 5:
            return "Oligohaline"

        elif x < 18:
            return "Mesohaline"

        else:
            return "Polyhaline"

    stations["regime"] = (
        stations["mean_salinity"]
        .apply(classify)
    )

    # Strongly separated colors

    colors = {
        "Tidal Fresh": "#cfe8ff",
        "Oligohaline": "#41b6c4",
        "Mesohaline": "#225ea8",
        "Polyhaline": "#081d58",
    }

    # --------------------------------------------------
    # Interpolation grid
    # --------------------------------------------------

    x = stations["longitude"].values
    y = stations["latitude"].values
    z = stations["mean_salinity"].values

    gx = np.linspace(
        x.min(),
        x.max(),
        300,
    )

    gy = np.linspace(
        y.min(),
        y.max(),
        300,
    )

    GX, GY = np.meshgrid(
        gx,
        gy,
    )

    GZ = griddata(
        (x, y),
        z,
        (GX, GY),
        method="linear",
    )

    # nearest fills some holes

    GZ2 = griddata(
        (x, y),
        z,
        (GX, GY),
        method="nearest",
    )

    GZ[np.isnan(GZ)] = GZ2[np.isnan(GZ)]

    # --------------------------------------------------
    # Figure
    # --------------------------------------------------

    fig = plt.figure(
        figsize=(10, 14)
    )

    ax = plt.axes(
        projection=ccrs.PlateCarree()
    )

    ax.set_extent(
        [-77.8, -75.2, 36.7, 39.9]
    )

    ax.add_feature(
        cfeature.OCEAN,
        facecolor="#d7eefc"
    )

    ax.add_feature(
        cfeature.LAND,
        facecolor="#f6f3ea"
    )

    ax.add_feature(
        cfeature.RIVERS,
        edgecolor="steelblue",
        linewidth=0.5,
    )

    ax.add_feature(
        cfeature.COASTLINE,
        linewidth=0.7,
    )

    ax.add_feature(
        cfeature.STATES,
        linewidth=0.3,
    )

    # --------------------------------------------------
    # Filled salinity zones
    # --------------------------------------------------

    filled = ax.contourf(
        GX,
        GY,
        GZ,
        levels=[
            0,
            0.5,
            5,
            18,
            35,
        ],
        colors=[
            colors["Tidal Fresh"],
            colors["Oligohaline"],
            colors["Mesohaline"],
            colors["Polyhaline"],
        ],
        alpha=0.30,
        transform=ccrs.PlateCarree(),
        zorder=1,
    )

    # --------------------------------------------------
    # Regime boundaries
    # --------------------------------------------------

    contours = ax.contour(
        GX,
        GY,
        GZ,
        levels=[
            0.5,
            5,
            18,
        ],
        colors="black",
        linewidths=1.5,
        transform=ccrs.PlateCarree(),
        zorder=2,
    )

    ax.clabel(
        contours,
        fmt={
            0.5: "Fresh",
            5: "Oligo",
            18: "Meso",
        },
        fontsize=9,
    )

    # --------------------------------------------------
    # Stations
    # --------------------------------------------------

    for regime in colors:

        subset = stations[
            stations["regime"] == regime
        ]

        ax.scatter(
            subset["longitude"],
            subset["latitude"],
            s=45,              # larger dots
            color=colors[regime],
            edgecolors="black",
            linewidth=0.35,
            transform=ccrs.PlateCarree(),
            label=f"{regime} (n={len(subset)})",
            zorder=5,
        )

    # Label only CB stations to avoid clutter

    labels = stations[
        stations["station"]
        .str.startswith("CB")
    ]

    for row in labels.itertuples():

        ax.text(
            row.longitude + 0.02,
            row.latitude + 0.01,
            row.station,
            fontsize=8,
            transform=ccrs.PlateCarree(),
            zorder=10,
        )

    ax.legend(
        title="Salinity Regime",
        loc="lower left",
        fontsize=9,
    )

    ax.set_title(
        "Chesapeake Bay Salinity Regimes\n"
        "Derived from Mean Station Salinity",
        fontsize=15,
    )

    plt.savefig(
        outfile,
        dpi=300,
        bbox_inches="tight",
    )

    plt.close()

    print(f"Saved: {outfile}")
# only stations with significant coverage
stations = inventory[
    inventory["years_present"] >= MIN_YEARS
].copy()

stations["station_type"] = "Tributary"

stations.loc[
    stations["station"].str.startswith("CB"),
    "station_type"
] = "Mainstem"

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

mainstem = stations[
    stations["station_type"] == "Mainstem"
]

tributary = stations[
    stations["station_type"] == "Tributary"
]

ax.scatter(
    tributary["longitude"],
    tributary["latitude"],
    s=4,
    color="red",
    transform=ccrs.PlateCarree(),
    zorder=5,
    label="Tributary"
)

ax.scatter(
    mainstem["longitude"],
    mainstem["latitude"],
    s=8,
    color="blue",
    transform=ccrs.PlateCarree(),
    zorder=6,
    label="Mainstem"
)

ax.legend()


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
plot_salinity_map(stations)
plt.show()
