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
    outfile="/glade/u/home/zacharys/HAB_Prediction/data/analysis/maps/salinity_regimes.png"
):

    print("Computing mean salinity...")

    wq_root = Path(wq_root)

    mean_salinity = {}

    for station in stations["station"]:

        station_dir = wq_root / station

        if not station_dir.exists():
            continue

        values = []

        for csv in station_dir.glob("*.csv"):

            try:

                df = pd.read_csv(
                    csv,
                    usecols=["parameter", "measureValue"],
                    low_memory=False
                )

                df["parameter"] = (
                    df["parameter"]
                    .astype(str)
                    .str.upper()
                )

                sal = df[
                    df["parameter"] == "SALINITY"
                ]

                if len(sal):

                    values.extend(
                        pd.to_numeric(
                            sal["measureValue"],
                            errors="coerce"
                        )
                        .dropna()
                        .tolist()
                    )

            except Exception:
                pass

        if len(values):

            mean_salinity[station] = sum(values) / len(values)

    stations = stations.copy()

    stations["mean_salinity"] = (
        stations["station"]
        .map(mean_salinity)
    )

    def classify(s):

        if pd.isna(s):
            return "Unknown"

        elif s < 0.5:
            return "Tidal Fresh"

        elif s < 5:
            return "Oligohaline"

        elif s < 18:
            return "Mesohaline"

        else:
            return "Polyhaline"

    stations["regime"] = (
        stations["mean_salinity"]
        .apply(classify)
    )

    colors = {
        "Tidal Fresh": "#deebf7",
        "Oligohaline": "#9ecae1",
        "Mesohaline": "#3182bd",
        "Polyhaline": "#08519c",
        "Unknown": "#999999"
    }

    fig = plt.figure(figsize=(10,14))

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

    # ------------------------------------------------
    # Salinity regime stations
    # ------------------------------------------------

    for regime, color in colors.items():

        subset = stations[
            stations["regime"] == regime
        ]

        if len(subset) == 0:
            continue

        ax.scatter(
            subset["longitude"],
            subset["latitude"],
            s=8,
            color=color,
            edgecolors="black",
            linewidth=0.2,
            transform=ccrs.PlateCarree(),
            label=f"{regime} (n={len(subset)})",
            zorder=5
        )

    # ------------------------------------------------
    # Approximate salinity boundaries
    # ------------------------------------------------

    ax.plot(
        [-77.4, -75.6],
        [39.0, 39.0],
        "--",
        color="gray",
        lw=1,
        transform=ccrs.PlateCarree()
    )

    ax.plot(
        [-77.4, -75.6],
        [38.2, 38.2],
        "--",
        color="gray",
        lw=1,
        transform=ccrs.PlateCarree()
    )

    ax.plot(
        [-77.4, -75.6],
        [37.4, 37.4],
        "--",
        color="gray",
        lw=1,
        transform=ccrs.PlateCarree()
    )

    ax.text(
        -77.65,
        39.15,
        "Tidal Fresh",
        fontsize=9,
        transform=ccrs.PlateCarree()
    )

    ax.text(
        -77.65,
        38.35,
        "Oligohaline",
        fontsize=9,
        transform=ccrs.PlateCarree()
    )

    ax.text(
        -77.65,
        37.55,
        "Mesohaline",
        fontsize=9,
        transform=ccrs.PlateCarree()
    )

    ax.text(
        -77.65,
        36.90,
        "Polyhaline",
        fontsize=9,
        transform=ccrs.PlateCarree()
    )

    ax.legend(
        title="Salinity Regime",
        loc="lower left"
    )

    ax.set_title(
        "Chesapeake Bay Water Quality Stations\nColored by Mean Salinity Regime",
        fontsize=14
    )

    plt.savefig(
        outfile,
        dpi=300,
        bbox_inches="tight"
    )

    plt.close()

    print(f"Saved {outfile}")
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
