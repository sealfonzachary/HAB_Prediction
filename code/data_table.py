from pathlib import Path
import pandas as pd
import re

DATA_ROOT = Path(
    "/glade/derecho/scratch/zacharys/HAB_Prediction/data"
)

OUTFILE = DATA_ROOT / "dataset_inventory.csv"

YEAR_PATTERN = re.compile(r"(19|20)\d{2}")

def folder_size_gb(files):
    total = 0

    for f in files:
        try:
            total += f.stat().st_size
        except:
            pass

    return round(total / 1024**3, 3)

records = []

for dataset_dir in sorted(DATA_ROOT.iterdir()):

    if not dataset_dir.is_dir():
        continue

    files = [
        f
        for f in dataset_dir.rglob("*")
        if f.is_file()
    ]

    if len(files) == 0:
        continue

    years = []

    for f in files:

        matches = YEAR_PATTERN.findall(
            f.name
        )

        years.extend(
            int(
                re.search(
                    r"(19|20)\d{2}",
                    f.name
                ).group()
            )
            for _ in matches
            if re.search(
                r"(19|20)\d{2}",
                f.name
            )
        )

    extensions = sorted(
        set(
            f.suffix.lower()
            for f in files
            if f.suffix
        )
    )

    start_year = min(years) if years else None
    end_year = max(years) if years else None

    notes = []

    if len(files) < 5:
        notes.append("small_dataset")

    if start_year is not None and end_year is not None:

        expected_years = (
            end_year - start_year + 1
        )

        if len(set(years)) < expected_years:
            notes.append(
                "possible_missing_years"
            )

    records.append(
        {
            "dataset": dataset_dir.name,
            "path": str(dataset_dir),
            "file_count": len(files),
            "size_GB": folder_size_gb(files),
            "start_year": start_year,
            "end_year": end_year,
            "years_found": (
                len(set(years))
                if years else 0
            ),
            "extensions": ",".join(
                extensions
            ),
            "sample_file": files[0].name,
            "notes": ";".join(notes)
        }
    )

inventory = pd.DataFrame(records)

inventory = inventory.sort_values(
    "size_GB",
    ascending=False
)

inventory.to_csv(
    OUTFILE,
    index=False
)

print(inventory)

print()
print(
    f"Saved inventory to:\n{OUTFILE}"
)