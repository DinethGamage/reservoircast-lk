"""
Step 2: Clean the raw data.

Problems we fix here:
  1. Three date styles           10/1/2025, 1-Apr (year is in the column name), 2/26/2026
  2. Text inside number columns  "99,360", "-", "#REF!", "99.6%"
  3. Dates in the future         the reading date is later than the day it was published
  4. Repeated rows               the same reading published again on later days
  5. Impossible values           for example 5,078% full
  6. One-day typing mistakes     for example 99% -> 22% -> 99%
  7. NASA's missing code         -999 means "no data", not real rain

We never invent values. If a value is wrong, we remove it.

Output (in data/processed/):
  reservoir_storage.csv   one row per reservoir per day with a reading
  weather_daily.csv       rain and temperature for every reservoir and day
  reservoirs.csv          one row per reservoir (location, capacity)
  cleaning_report.csv     how many rows each rule removed

Run it from the project folder:
    python src/02_clean_data.py
"""

import re
from pathlib import Path

import pandas as pd

# ---------- Settings ----------
DATA = Path(__file__).resolve().parent.parent / "data"
RAW = DATA / "raw"
OUT = DATA / "processed"

# Some reservoirs really go a little above 100% when they are very full,
# so we do not cut at 100. Above 130 is almost always a typing mistake.
MAX_PCT = 130
# A reading is a "typing mistake" if it is this many points away from
# the middle value of the 5 readings around it.
SPIKE_POINTS = 20


def to_number(column):
    """Change text like '99,360' to 99360. Anything unreadable becomes missing."""
    text = column.astype(str).str.replace(",", "").str.strip()
    return pd.to_numeric(text, errors="coerce")


def read_history():
    """Read the seasonal files. Each file has one column per year."""
    parts = []
    for file in sorted((RAW / "reservoir_historical_data").glob("*.csv")):
        table = pd.read_csv(file, dtype=str)
        table.columns = table.columns.str.strip()

        if "UPDATED_DATE" in table:  # Maha season file, dates like 10/1/2025
            day = pd.to_datetime(table["UPDATED_DATE"], format="%m/%d/%Y")
        else:  # Yala season file, dates like 1-Apr
            # 2000 is only a placeholder. The real year is added below.
            day = pd.to_datetime(table["UPDATED DATE"] + "-2000", format="%d-%b-%Y")

        for name in table.columns:
            maha = re.fullmatch(r"ES_(\d\d)_(\d\d)_Acft", name)
            yala = re.search(r"\(Acft\) (20\d\d)$", name)
            if maha:
                # Maha crosses the new year: Oct-Dec is the first year, Jan-Mar the second
                first, second = 2000 + int(maha[1]), 2000 + int(maha[2])
                year = day.dt.month.map(lambda m: first if m >= 10 else second)
            elif yala:
                year = pd.Series(int(yala[1]), index=table.index)
            else:
                continue  # not a storage column

            date = pd.to_datetime(
                {"year": year, "month": day.dt.month, "day": day.dt.day},
                errors="coerce",
            )
            parts.append(
                pd.DataFrame(
                    {
                        "date": date,
                        "reservoir": table["RESERVOIR"].str.strip(),
                        "storage_acft": to_number(table[name]),
                    }
                )
            )
    return pd.concat(parts, ignore_index=True)


def read_daily():
    """Read the daily files. They start in February 2026."""
    files = sorted((RAW / "daily_reservoir_data").glob("*.csv"))
    table = pd.concat([pd.read_csv(f, dtype=str) for f in files], ignore_index=True)
    table["RESERVOIR"] = table["RESERVOIR"].str.strip()

    readings = pd.DataFrame(
        {
            "date": pd.to_datetime(table["Date"], format="%m/%d/%Y", errors="coerce"),
            "reservoir": table["RESERVOIR"],
            "storage_acft": to_number(table["Effective Storage_Acft"]),
            "published": pd.to_datetime(table["UPDATED_DATE"], errors="coerce"),
        }
    )

    # Facts that do not change: one row per reservoir
    info = (
        pd.DataFrame(
            {
                "reservoir": table["RESERVOIR"],
                "range": table["Range"].str.strip().str.title(),
                "latitude": to_number(table["Latitude"]),
                "longitude": to_number(table["Longitude"]),
                "capacity_acft": to_number(table["Active Storage_Acft"]),
            }
        )
        .groupby("reservoir", as_index=False)
        .agg(
            {
                "range": "first",
                "latitude": "median",
                "longitude": "median",
                "capacity_acft": "median",
            }
        )
    )
    return readings, info


def clean_storage(readings, info):
    """Apply the cleaning rules one by one and count what each rule removes."""
    report = [("Raw readings", 0, len(readings))]

    def keep(table, mask, rule):
        result = table[mask]
        report.append((rule, len(table) - len(result), len(result)))
        return result

    data = readings
    data = keep(data, data["date"].notna(), "No readable date (#REF!)")
    data = keep(data, data["storage_acft"].notna(), "No readable storage value")

    in_future = data["published"].notna() & (data["date"] > data["published"])
    data = keep(data, ~in_future, "Reading date later than publish date")

    data = data.merge(info[["reservoir", "capacity_acft"]], on="reservoir")
    data["storage_pct"] = data["storage_acft"] / data["capacity_acft"] * 100
    data = keep(data, data["storage_pct"].between(0, MAX_PCT), f"Above {MAX_PCT}% or below 0%")

    data = data.sort_values(["reservoir", "date"], kind="stable")
    repeated = data.duplicated(["reservoir", "date"], keep="last")
    data = keep(data, ~repeated, "Repeated reading for the same day")

    middle = data.groupby("reservoir")["storage_pct"].transform(
        lambda s: s.rolling(5, center=True, min_periods=3).median()
    )
    spike = (data["storage_pct"] - middle).abs() > SPIKE_POINTS
    data = keep(data, ~spike, "One-day typing mistake (spike)")

    data["storage_pct"] = data["storage_pct"].round(2)
    columns = ["date", "reservoir", "storage_acft", "storage_pct"]
    report = pd.DataFrame(report, columns=["rule", "rows_removed", "rows_left"])
    return data[columns].reset_index(drop=True), report


def clean_weather():
    files = sorted((RAW / "weather").glob("*.csv"))
    data = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    data["date"] = pd.to_datetime(data["date"].astype(str), format="%Y%m%d")
    for name in ["rain_mm", "tmax_c"]:
        data[name] = data[name].mask(data[name] <= -999)  # -999 -> missing
    return data.sort_values(["reservoir", "date"]).reset_index(drop=True)


def main():
    history = read_history()
    daily, info = read_daily()
    # Daily readings come last, so they win when the same day is in both.
    readings = pd.concat([history, daily], ignore_index=True)

    storage, report = clean_storage(readings, info)
    weather = clean_weather()

    OUT.mkdir(parents=True, exist_ok=True)
    storage.to_csv(OUT / "reservoir_storage.csv", index=False)
    weather.to_csv(OUT / "weather_daily.csv", index=False)
    info.to_csv(OUT / "reservoirs.csv", index=False)
    report.to_csv(OUT / "cleaning_report.csv", index=False)

    print(report.to_string(index=False))
    print(f"\nStorage: {len(storage):,} rows, {storage['reservoir'].nunique()} reservoirs, "
          f"{storage['date'].min():%Y-%m-%d} to {storage['date'].max():%Y-%m-%d}")
    print(f"Weather: {len(weather):,} rows, {weather['rain_mm'].isna().sum()} missing rain values")


if __name__ == "__main__":
    main()
