"""
Step 1: Download the raw data.

This script saves two kinds of data in data/raw/ :
  1. Reservoir storage  - copied from the Irrigation Department's public sheet
                          by the GitHub archive named below
  2. Rain and temperature - from NASA POWER, one file per reservoir

Raw files are never edited. All cleaning happens in the next script.

Run it from the project folder:
    python src/01_download_data.py
"""

import io
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

# ---------- Settings ----------
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

# We use one fixed version (commit) of the archive.
# So everyone who runs this script gets exactly the same data.
REPO = "hhumal/Major-Reservoirs-Daily-Water-Level"
COMMIT = "523e042173389ba001d44b716a50c64c992ea6ee"

# Folder name in the archive -> number of files we expect
FOLDERS = {"daily_reservoir_data": 74, "reservoir_historical_data": 147}

# Storage data starts on 1 October 2020. Weather starts earlier, because
# later we need "total rain in the last 90 days" for the first day too.
WEATHER_START = "20200601"
WEATHER_END = "20261229"
NASA_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"


def download_reservoirs():
    """Download the archive as one ZIP and keep only the CSV files we need."""
    print("Downloading reservoir data ...")
    url = f"https://codeload.github.com/{REPO}/zip/{COMMIT}"
    response = requests.get(url, timeout=120)
    response.raise_for_status()  # stop here if the download failed

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        for item in archive.namelist():
            path = Path(item)
            folder = path.parent.name
            if folder in FOLDERS and path.suffix == ".csv":
                target = RAW / folder / path.name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(item))

    for folder, expected in FOLDERS.items():
        found = len(list((RAW / folder).glob("*.csv")))
        print(f"  {folder}: {found} files")
        if found != expected:
            raise RuntimeError(f"Expected {expected} files in {folder}, found {found}")


def get_locations():
    """Read the latitude and longitude of every reservoir."""
    rows = []
    for file in sorted((RAW / "daily_reservoir_data").glob("*.csv")):
        table = pd.read_csv(file)
        rows.append(
            {
                "reservoir": table["RESERVOIR"].iloc[0].strip(),
                "latitude": table["Latitude"].median(),
                "longitude": table["Longitude"].median(),
                "file": file.name.replace("_daily.csv", ""),
            }
        )
    return pd.DataFrame(rows)


def download_weather(place):
    """Download daily rain and maximum temperature for one reservoir."""
    target = RAW / "weather" / f"{place.file}_weather.csv"
    if target.exists():
        return "already here"

    params = {
        "parameters": "PRECTOTCORR,T2M_MAX",  # rain (mm), max temperature (C)
        "community": "AG",
        "latitude": round(place.latitude, 4),
        "longitude": round(place.longitude, 4),
        "start": WEATHER_START,
        "end": WEATHER_END,
        "format": "JSON",
    }
    # The internet can fail for a moment, so we try up to 3 times.
    for attempt in range(1, 4):
        try:
            response = requests.get(NASA_URL, params=params, timeout=60)
            response.raise_for_status()
            values = response.json()["properties"]["parameter"]
            break
        except (requests.RequestException, KeyError, ValueError):
            if attempt == 3:
                raise
            time.sleep(3 * attempt)

    table = pd.DataFrame(
        {"rain_mm": values["PRECTOTCORR"], "tmax_c": values["T2M_MAX"]}
    )
    table.index.name = "date"
    table.insert(0, "reservoir", place.reservoir)
    table.to_csv(target)
    return "downloaded"


def main():
    download_reservoirs()

    places = get_locations()
    places.to_csv(RAW / "reservoir_locations.csv", index=False)

    print(f"Downloading weather for {len(places)} reservoirs ...")
    (RAW / "weather").mkdir(parents=True, exist_ok=True)
    # Ask for 4 reservoirs at a time. This is faster, but still polite to NASA.
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(download_weather, places.itertuples()))
    print(f"  downloaded: {results.count('downloaded')}")
    print(f"  already here: {results.count('already here')}")
    print("Done. Raw data is in", RAW)


if __name__ == "__main__":
    main()
