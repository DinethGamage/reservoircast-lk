"""
Step 3: Make charts to understand the data.

Charts are saved in report/figures/.

Run it from the project folder:
    python src/03_explore_data.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # save pictures to files, do not open windows
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "processed"
FIGURES = ROOT / "report" / "figures"

BLUE, ORANGE, GREY, INK = "#257de0", "#f47230", "#666666", "#191919"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

plt.rcParams.update({
    "figure.dpi": 150, "font.size": 10, "text.color": INK,
    "axes.labelcolor": GREY, "xtick.color": GREY, "ytick.color": GREY,
    "axes.edgecolor": "#d0d0d0", "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#ececec",
    "axes.axisbelow": True, "axes.titlelocation": "left", "axes.titlesize": 12,
})


def save(figure, name):
    figure.tight_layout()
    figure.savefig(FIGURES / name)
    plt.close(figure)
    print("  saved", name)


def chart_seasons(storage, weather):
    """Rain comes first, then the reservoirs fill."""
    rain = weather.groupby([weather["date"].dt.to_period("M"), "reservoir"])["rain_mm"].sum()
    rain = rain.groupby(lambda key: key[0].month).mean()
    level = storage.groupby(storage["date"].dt.month)["storage_pct"].mean()

    figure, (top, bottom) = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    top.bar(range(12), rain.values, color=BLUE, width=0.6)
    top.set_title("Average monthly rain at the reservoirs")
    top.set_ylabel("mm")
    bottom.plot(range(12), level.values, color=BLUE, linewidth=2, marker="o", markersize=7)
    bottom.set_title("Average reservoir storage")
    bottom.set_ylabel("% full")
    bottom.set_ylim(0, 100)
    bottom.set_xticks(range(12), MONTHS)
    save(figure, "01_seasons.png")
    return rain, level


def chart_one_reservoir(storage, name="Minneriya"):
    one = storage[storage["reservoir"] == name].set_index("date")["storage_pct"]
    one = one.resample("D").mean()  # days without a reading stay empty
    figure, axis = plt.subplots(figsize=(8, 3.6))
    axis.plot(one.index, one.values, color=BLUE, linewidth=1.6)
    axis.set_title(f"{name} reservoir, daily storage (gap = no data)")
    axis.set_ylabel("% full")
    axis.set_ylim(0, 110)
    save(figure, "02_one_reservoir.png")


def chart_low_water(storage):
    low = storage["storage_pct"].lt(30).groupby(storage["date"].dt.month).mean() * 100
    figure, axis = plt.subplots(figsize=(8, 3.6))
    bars = axis.bar(range(12), low.values, color=ORANGE, width=0.6)
    axis.bar_label(bars, fmt="%.0f%%", padding=3, color=INK)
    axis.set_title("Share of readings below 30% full, by month")
    axis.set_ylabel("% of readings")
    axis.set_xticks(range(12), MONTHS)
    save(figure, "03_low_water.png")
    return low


def chart_rain_effect(storage, weather):
    """Does past rain tell us about the next 28 days?"""
    weather = weather.sort_values(["reservoir", "date"]).copy()
    weather["rain_30d"] = weather.groupby("reservoir")["rain_mm"].transform(
        lambda s: s.rolling(30).sum()
    )
    future = storage[["reservoir", "date", "storage_pct"]].copy()
    future["date"] -= pd.Timedelta(days=28)
    pairs = storage.merge(future, on=["reservoir", "date"], suffixes=("", "_future"))
    pairs = pairs.merge(weather[["reservoir", "date", "rain_30d"]], on=["reservoir", "date"])
    pairs = pairs[pairs["storage_pct"] < 70]  # nearly full reservoirs cannot rise much
    pairs["change"] = pairs["storage_pct_future"] - pairs["storage_pct"]
    labels = ["0-25", "25-50", "50-100", "100-200", "200-300", "over 300"]
    pairs["group"] = pd.cut(pairs["rain_30d"], [-1, 25, 50, 100, 200, 300, 5000], labels=labels)
    change = pairs.groupby("group", observed=True)["change"].mean()

    figure, axis = plt.subplots(figsize=(8, 3.6))
    bars = axis.bar(range(len(change)), change.values, color=BLUE, width=0.6)
    axis.bar_label(bars, fmt="%+.1f", padding=3, color=INK)
    axis.axhline(0, color=GREY, linewidth=1)
    axis.margins(y=0.15)
    axis.set_title("More rain now, more water later (reservoirs below 70% full)")
    axis.set_xlabel("Total rain in the last 30 days (mm)")
    axis.set_ylabel("Storage change in the\nnext 28 days (points)")
    axis.set_xticks(range(len(change)), change.index)
    save(figure, "04_rain_effect.png")
    return change


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    storage = pd.read_csv(DATA / "reservoir_storage.csv", parse_dates=["date"])
    weather = pd.read_csv(DATA / "weather_daily.csv", parse_dates=["date"])

    rain, level = chart_seasons(storage, weather)
    chart_one_reservoir(storage)
    low = chart_low_water(storage)
    change = chart_rain_effect(storage, weather)

    print("\nMonthly numbers")
    table = pd.DataFrame({"rain_mm": rain, "storage_pct": level, "low_share_pct": low})
    print(table.round(1).to_string())
    print("\nStorage change in 28 days, by rain in the last 30 days")
    print(change.round(1).to_string())


if __name__ == "__main__":
    main()
