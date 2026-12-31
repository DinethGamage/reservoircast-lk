"""
Features = the clues we give to the model.

Both the training script and the app use this file, so the clues are always
calculated in the same way.

Important rule: a clue for day T may only use information known on day T.
Using anything from after day T would be "data leakage" (cheating).
"""

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data" / "processed"

HORIZON = 28          # how many days ahead we predict
CHANGE_DAYS = [7, 14, 30]
RAIN_DAYS = [3, 7, 14, 30, 60, 90]
YEARS_BACK = 5
MAX_PCT = 130         # same limit as in the cleaning step

CATEGORICAL = ["reservoir", "range"]
NUMERIC = (
    ["storage_now"]
    + [f"change_{d}d" for d in CHANGE_DAYS]
    + [f"rain_{d}d" for d in RAIN_DAYS]
    + ["tmax_14d", "usual_change", "last_year_level",
       "range_storage", "range_change_7d",
       "season_sin", "season_cos", "capacity_acft", "latitude", "longitude"]
)
FEATURES = CATEGORICAL + NUMERIC
# We predict the CHANGE in storage. Final answer = storage_now + change.
TARGET = "change_next"


def load_data(folder=DATA):
    storage = pd.read_csv(folder / "reservoir_storage.csv", parse_dates=["date"])
    weather = pd.read_csv(folder / "weather_daily.csv", parse_dates=["date"])
    info = pd.read_csv(folder / "reservoirs.csv")
    return storage, weather, info


def one_reservoir(storage, weather):
    """Calculate the clues for one reservoir. Both inputs are indexed by date."""
    days = weather.index
    level = storage["storage_pct"].reindex(days)  # days without a reading stay empty
    # To look back 7 days we may use a reading that is up to 3 days older.
    past = level.ffill(limit=3)

    table = pd.DataFrame(index=days)
    table["storage_now"] = level
    for d in CHANGE_DAYS:
        table[f"change_{d}d"] = level - past.shift(d)

    for d in RAIN_DAYS:
        # NASA publishes rain a few days late, so up to 3 missing days are allowed.
        table[f"rain_{d}d"] = weather["rain_mm"].rolling(d, min_periods=max(1, d - 3)).sum()
    table["tmax_14d"] = weather["tmax_c"].rolling(14, min_periods=7).mean()

    # What usually happens in these 28 days? Average over earlier years only.
    same_time = [
        past.shift(365 * k - HORIZON) - past.shift(365 * k)
        for k in range(1, YEARS_BACK + 1)
    ]
    table["usual_change"] = pd.concat(same_time, axis=1).mean(axis=1)
    table["last_year_level"] = past.shift(365 - HORIZON)

    angle = 2 * np.pi * days.dayofyear / 365.25  # makes 31 Dec close to 1 Jan
    table["season_sin"] = np.sin(angle)
    table["season_cos"] = np.cos(angle)

    # The answer we want to predict (empty for the newest 28 days)
    table["storage_future"] = level.shift(-HORIZON)
    table[TARGET] = table["storage_future"] - level
    return table


def build_features(storage, weather, info):
    """Return one row per reservoir per day that has a storage reading."""
    weather_groups = dict(list(weather.set_index("date").groupby("reservoir")))
    parts = []
    for name, group in storage.set_index("date").groupby("reservoir"):
        table = one_reservoir(group.sort_index(), weather_groups[name].sort_index())
        table["reservoir"] = name
        parts.append(table.rename_axis("date").reset_index())
    data = pd.concat(parts, ignore_index=True)
    data = data.merge(info, on="reservoir", how="left")

    # How are the other reservoirs in the same area doing today?
    area = data.groupby(["range", "date"])
    data["range_storage"] = area["storage_now"].transform("mean")
    data["range_change_7d"] = area["change_7d"].transform("mean")

    data = data[data["storage_now"].notna()].reset_index(drop=True)
    for name in CATEGORICAL:
        # A fixed, sorted list of names, so training and app agree
        data[name] = pd.Categorical(data[name], categories=sorted(info[name].unique()))
    return data


def split_by_time(data):
    """
    Train: up to March 2024. Validation: April 2024 - March 2025. Test: April 2025 onwards.

    We remove the last 28 days before each border. Without this gap, the answers
    of the last training rows would come from inside the next part.
    """
    known = data[data[TARGET].notna()]
    gap = pd.Timedelta(days=HORIZON)
    valid_start, test_start = pd.Timestamp("2024-04-01"), pd.Timestamp("2025-04-01")
    train = known[known["date"] < valid_start - gap]
    valid = known[(known["date"] >= valid_start) & (known["date"] < test_start - gap)]
    test = known[known["date"] >= test_start]
    return train, valid, test
