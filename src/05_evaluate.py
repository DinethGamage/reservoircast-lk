"""
Step 5: Test the final model on the test period (April 2025 onwards) and explain it.

All choices were made in step 4 without looking at this period.

Output:
  report/test_results.json          every number used in the report
  report/figures/05_... to 08_...   charts

Run it from the project folder:
    python src/05_evaluate.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from features import FEATURES, TARGET, build_features, load_data, split_by_time
from model import ReservoirModel, catboost_input, make_linear_baseline, nice, scores, to_storage

REPORT = Path(__file__).resolve().parent.parent / "report"
LOW = 30   # "low water" limit used in the app. Our own choice, not an official limit.
BLUE, ORANGE, AQUA, GREY, INK = "#257de0", "#f47230", "#00b894", "#666666", "#191919"

plt.rcParams.update({
    "figure.dpi": 150, "font.size": 10, "text.color": INK,
    "axes.labelcolor": GREY, "xtick.color": GREY, "ytick.color": GREY,
    "axes.edgecolor": "#d0d0d0", "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#ececec", "axes.axisbelow": True,
    "axes.titlelocation": "left", "axes.titlesize": 12,
})

def save(figure, name):
    figure.tight_layout()
    figure.savefig(REPORT / "figures" / name)
    plt.close(figure)
    print("  saved", name)


def low_water_scores(test, predicted):
    """Reservoirs that are fine today (30% or more): do we warn before they become low?"""
    fine_today = (test["storage_now"] >= LOW).to_numpy()
    becomes_low = (test["storage_future"] < LOW).to_numpy()[fine_today]
    warned = (predicted < LOW)[fine_today]
    hits = int((becomes_low & warned).sum())
    return {
        "cases": int(becomes_low.sum()), "warnings": int(warned.sum()), "correct_warnings": hits,
        "precision": round(hits / max(warned.sum(), 1), 3),
        "recall": round(hits / max(becomes_low.sum(), 1), 3),
    }


def main():
    (REPORT / "figures").mkdir(parents=True, exist_ok=True)
    data = build_features(*load_data())
    train, valid, test = split_by_time(data)
    actual = test["storage_future"]
    model = ReservoirModel()

    # The linear baseline gets the same training rows as the final model
    both = data[data[TARGET].notna() & (data["date"] <= valid["date"].max())]
    linear = make_linear_baseline().fit(both[FEATURES], both[TARGET])

    cat_change = model.catboost.predict(catboost_input(test))
    light_change = model.lightgbm.predict(test[FEATURES])
    predictions = {
        "No change": test["storage_now"].to_numpy(),
        "Linear Regression": to_storage(test, linear.predict(test[FEATURES])),
        "CatBoost": to_storage(test, cat_change),
        "LightGBM": to_storage(test, light_change),
        "Final model": model.predict(test),
    }
    table = pd.DataFrame({name: scores(actual, p) for name, p in predictions.items()}).T
    print(f"Test: {len(test):,} rows, {test['date'].min():%Y-%m-%d} to {test['date'].max():%Y-%m-%d}")
    print(table.to_string())

    final = predictions["Final model"]
    low = {name: low_water_scores(test, p) for name, p in predictions.items()}
    print("\nLow water warnings\n" + pd.DataFrame(low).T.to_string())

    # ---- Where is the model good and bad? ----
    error = pd.DataFrame({
        "month": test["date"].dt.month, "reservoir": test["reservoir"].astype(str),
        "model": np.abs(final - actual), "no_change": np.abs(test["storage_now"] - actual),
        "size": np.abs(test[TARGET]),
    })
    months = error.groupby("month")[["model", "no_change"]].mean()
    places = error.groupby("reservoir")["model"].mean().sort_values()
    better = error.groupby("reservoir")[["model", "no_change"]].mean()
    calm = error[error["size"] <= 10][["model", "no_change"]].mean()
    big = error[error["size"] > 30][["model", "no_change"]].mean()
    within_10 = float((error["model"] <= 10).mean())
    # 80% of the mistakes in each month were smaller than this. The app shows it as a range.
    usual_mistake = error.groupby("month")["model"].quantile(0.8)
    print("\nMAE by month\n" + months.round(1).to_string())
    print("\nBest:", places.head(3).round(1).to_dict(), "\nWorst:", places.tail(3).round(1).to_dict())
    print(f"Within 10 points: {within_10:.0%}; better than 'no change' in "
          f"{int((better['model'] < better['no_change']).sum())} of {len(better)} reservoirs")
    print("Small real changes (<=10):", calm.round(1).to_dict(), "| Big (>30):", big.round(1).to_dict())

    # ---- Charts ----
    figure, axis = plt.subplots(figsize=(8, 3.2))
    order = ["No change", "Linear Regression", "Final model"]
    bars = axis.barh(order[::-1], table.loc[order[::-1], "MAE"], height=0.55,
                     color=[BLUE, "#b8b8b8", "#b8b8b8"])
    axis.bar_label(bars, fmt="%.1f", padding=4, color=INK)
    axis.set_title("Average mistake on the test period (smaller is better)")
    axis.set_xlabel("MAE (percentage points)")
    axis.grid(axis="y", visible=False)
    save(figure, "05_model_comparison.png")

    figure, axis = plt.subplots(figsize=(8, 3.6))
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    axis.plot(months.index, months["no_change"], color=ORANGE, linewidth=2, marker="o", label="No change")
    axis.plot(months.index, months["model"], color=BLUE, linewidth=2, marker="o", label="Final model")
    axis.set_xticks(range(1, 13), names)
    axis.set_ylim(0)
    axis.set_title("Average mistake by the month of the prediction")
    axis.set_ylabel("MAE (points)")
    axis.legend(frameon=False)
    save(figure, "06_error_by_month.png")

    one = test[test["reservoir"] == "Minneriya"]
    lines = pd.DataFrame({"Real": one["storage_future"].to_numpy(),
                          "Predicted 28 days earlier": final[(test["reservoir"] == "Minneriya").to_numpy()]},
                         index=one["date"] + pd.Timedelta(days=28)).resample("D").mean()
    figure, axis = plt.subplots(figsize=(8, 3.6))
    for name, colour in zip(lines, [BLUE, ORANGE]):
        axis.plot(lines.index, lines[name], color=colour, linewidth=1.8, label=name)
    axis.set_title("Minneriya in the test period (gap = no data)")
    axis.set_ylabel("% full")
    axis.set_ylim(0, 115)
    axis.legend(frameon=False, loc="lower left")
    save(figure, "07_minneriya_test.png")

    # ---- SHAP: how much does each clue move the prediction? ----
    sample = test.sample(min(5000, len(test)), random_state=42)
    shap_values = model.explain(sample)
    power = pd.Series(np.abs(shap_values).mean(axis=0), index=FEATURES).sort_values()

    figure, axis = plt.subplots(figsize=(8, 4.6))
    top = power.tail(12)
    bars = axis.barh([nice(n) for n in top.index], top.values, height=0.6, color=BLUE)
    axis.bar_label(bars, fmt="%.1f", padding=4, color=INK)
    axis.set_title("What the model uses most (SHAP)")
    axis.set_xlabel("Average push on the prediction (points)")
    axis.grid(axis="y", visible=False)
    save(figure, "08_shap.png")

    results = {
        "test_rows": len(test), "test_from": f"{test['date'].min():%Y-%m-%d}",
        "test_to": f"{test['date'].max():%Y-%m-%d}",
        "scores": table.to_dict("index"), "low_water": low,
        "share_within_10_points": round(within_10, 3),
        "reservoirs_better_than_no_change": int((better["model"] < better["no_change"]).sum()),
        "reservoirs": len(better),
        "mae_by_month": months.round(2).to_dict("index"),
        "mae_small_changes": calm.round(2).to_dict(), "mae_big_changes": big.round(2).to_dict(),
        "mistake_80_by_month": usual_mistake.round(1).to_dict(),
        "best_reservoirs": places.head(5).round(2).to_dict(),
        "worst_reservoirs": places.tail(5).round(2).to_dict(),
        "shap": power[::-1].round(3).to_dict(),
    }
    (REPORT / "test_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
