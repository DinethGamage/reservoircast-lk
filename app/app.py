"""
ReservoirCast LK - the web app.

Run it from the project folder:
    streamlit run app/app.py
"""

import json
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from features import DATA, FEATURES, HORIZON, build_features, load_data, one_reservoir  # noqa: E402
from map_3d import show_map  # noqa: E402
from model import ReservoirModel  # noqa: E402

LOW, GOOD = 30, 60                      # our own limits, not official ones
FIRST_DAY = pd.Timestamp("2025-04-01")  # the model never saw data from this day onwards
OLD_DAYS = 14                           # readings older than this are marked as old
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#8a8a8a"

st.set_page_config(page_title="ReservoirCast LK", page_icon="💧", layout="wide")


@st.cache_data(show_spinner="Reading the data...")
def get_data():
    storage, weather, info = load_data()
    return storage, weather, info, build_features(storage, weather, info)


@st.cache_resource
def get_model():
    return ReservoirModel()


@st.cache_data
def get_results():
    return json.loads((ROOT / "report" / "test_results.json").read_text(encoding="utf-8"))


@st.cache_data
def get_newest(data, _model, results):
    """The newest reading of every reservoir, with its prediction and usual range."""
    newest = data.sort_values("date").groupby("reservoir", observed=True).tail(1).copy()
    newest["predicted"] = _model.predict(newest)
    newest["old"] = (data["date"].max() - newest["date"]).dt.days > OLD_DAYS
    newest["spread"] = newest["date"].dt.month.map(lambda m: results["mistake_80_by_month"][str(m)])
    return newest


@st.cache_data
def get_history(storage):
    """
    Real storage of every reservoir in every week, for the Time machine.
    If a week has no reading, we use the last one, but only if it is at most 3 weeks old.
    """
    table = storage.pivot(index="date", columns="reservoir", values="storage_pct")
    table = table.resample("W-MON", label="left", closed="left").last().ffill(limit=3)
    weeks = [f"{day:%Y-%m-%d}" for day in table.index]
    low = (table < LOW).sum(axis=1)

    def numbers(column, digits):            # None means "no reading"
        return [None if pd.isna(value) else round(float(value), digits) for value in column]

    return {
        "weeks": weeks, "start": "2023-01-02", "average": numbers(table.mean(axis=1), 0),
        # Keep 2 digits here: 29.6% must stay below the 30% limit, not become 30%
        "levels": {name: numbers(table[name], 2) for name in table},
        "stories": [
            {"name": "Driest week", "week": f"{low.idxmax():%Y-%m-%d}", "before": 14, "after": 0,
             "about": f"{low.max()} reservoirs were below {LOW}%"},
            {"name": "Cyclone Ditwah", "week": "2025-11-24", "before": 6, "after": 2,
             "about": "Heavy rain in late November 2025 filled the reservoirs"},
        ],
    }


def label(percent):
    if percent < LOW:
        return "🔴 Low"
    if percent < GOOD:
        return "🟡 Medium"
    return "🟢 Good"


def area_name(name):
    """The department's sheet writes Anuradhapura without the second h."""
    return name.replace("Anuradapura", "Anuradhapura")


def advice(percent):
    if percent < LOW:
        return "**Water shortage risk.** Plan early: use less water, or choose crops that need less."
    if percent < GOOD:
        return "**Use water carefully** and check again next week."
    return "**Good water level** expected."


def change_inputs(row, storage, weather, new_storage, new_rain):
    """Calculate the clues again after the user changes today's storage or recent rain."""
    name, day = row["reservoir"].iloc[0], row["date"].iloc[0]
    levels = storage[storage["reservoir"] == name].set_index("date")[["storage_pct"]].copy()
    levels = levels[levels.index <= day]
    levels.loc[day, "storage_pct"] = new_storage

    rain = weather[weather["reservoir"] == name].set_index("date")[["rain_mm", "tmax_c"]].copy()
    rain = rain[rain.index <= day]
    last_30 = rain.index > day - pd.Timedelta(days=30)
    old_rain = rain.loc[last_30, "rain_mm"].sum()
    if old_rain > 0:
        rain.loc[last_30, "rain_mm"] *= new_rain / old_rain
    else:
        rain.loc[last_30, "rain_mm"] = new_rain / 30

    fresh = one_reservoir(levels, rain).loc[[day]]
    result = row.copy()
    for column in fresh.columns:
        if column in FEATURES:
            result[column] = fresh[column].to_numpy()
    return result


def pick_reservoir(name):
    """Runs when the user clicks a tank on the map."""
    st.session_state["reservoir"] = name


def map_section(newest, history, name, day, now, predicted, changed):
    """The 3D map. A what-if test on the newest day also changes the tank on the map."""
    tanks = []
    for r in newest.itertuples():
        before, after, note = r.storage_now, r.predicted, ""
        if changed and r.reservoir == name and r.date == day:
            before, after, note = now, predicted, "What-if test"
        tanks.append({
            "name": r.reservoir, "area": area_name(r.range), "lat": r.latitude, "lon": r.longitude,
            "capacity": r.capacity_acft, "date": f"{r.date:%d %b %Y}", "note": note,
            "now": round(before, 2), "next": round(after, 2),
            "from": round(max(0, after - r.spread), 1), "to": round(min(130, after + r.spread), 1),
        })
    show_map(tanks, {"low": LOW, "good": GOOD}, name, history, pick_reservoir)


def forecast_page(storage, weather, data, model, results):
    map_place = st.container()               # the map is on top, but drawn last (see the end)
    st.session_state.setdefault("reservoir", "Minneriya")
    names = sorted(data["reservoir"].unique())
    left, right = st.columns([1, 2], gap="large")

    with left:
        name = st.selectbox("Reservoir (or click one on the map)", names, key="reservoir")
        mine = data[(data["reservoir"] == name) & (data["date"] >= FIRST_DAY)]
        days = mine["date"].dt.date
        picked = st.date_input("Predict from this day", value=days.max(),
                               min_value=days.min(), max_value=days.max(),
                               help="Choose an older day to compare the prediction with what really happened.")
        row = mine[days <= picked].tail(1)   # the newest reading on or before that day
        day = row["date"].iloc[0]
        if day.date() != picked:
            st.info(f"No reading on that day. Using {day:%d %b %Y}.")

        real_storage = float(row["storage_now"].iloc[0])
        real_rain = float(row["rain_30d"].fillna(0).iloc[0])
        key = f"{name}-{day:%Y%m%d}"         # new reservoir or day -> sliders start again
        new_storage = st.slider("Storage on that day (% full)", 0.0, 130.0,
                                round(real_storage, 1), 0.5, key=f"s-{key}")
        new_rain = st.slider("Rain in the 30 days before (mm)", 0.0, max(1000.0, round(real_rain + 100)),
                             round(real_rain, 0), 5.0, key=f"r-{key}")
        changed = abs(new_storage - real_storage) > 0.06 or abs(new_rain - real_rain) > 0.6
        if changed:
            st.caption(f"What-if test. Real values: {real_storage:.1f}% full, {real_rain:.0f} mm.")
            row = change_inputs(row, storage, weather, new_storage, new_rain)

    future_day = day + pd.Timedelta(days=HORIZON)
    predicted = float(model.predict(row)[0])
    now = float(row["storage_now"].iloc[0])
    spread = results["mistake_80_by_month"][str(day.month)]
    low_end, high_end = max(0, predicted - spread), min(130, predicted + spread)
    future = row["storage_future"].iloc[0]

    with map_place:
        map_section(get_newest(data, model, results), get_history(storage), name, day, now, predicted, changed)

    with right:
        one, two, three = st.columns(3)
        one.metric(f"Storage on {day:%d %b %Y}", f"{now:.0f}%")
        two.metric(f"Prediction for {future_day:%d %b %Y}", f"{predicted:.0f}%", f"{round(predicted - now):+d} points")
        three.metric("Expected level", label(predicted))
        st.write(advice(predicted))
        st.caption(f"Usual range: {low_end:.0f}% to {high_end:.0f}%. In testing, 8 out of 10 "
                   f"predictions made in {day:%B} were inside a range of this size.")
        if pd.notna(future) and not changed:
            st.success(f"What really happened: **{future:.0f}%**. "
                       f"The prediction was {abs(future - predicted):.0f} points away.")

        past = storage[(storage["reservoir"] == name)
                       & storage["date"].between(day - pd.Timedelta(days=180), day)]
        past = past.set_index("date")["storage_pct"].resample("D").mean().reset_index()
        ahead = pd.DataFrame({"date": [day, future_day], "storage_pct": [now, predicted]})
        band = pd.DataFrame({"date": [future_day], "low": [low_end], "high": [high_end]})
        lines = pd.concat([past.assign(line="Real storage"), ahead.assign(line="Prediction")])
        x = alt.X("date:T", title=None)
        y = alt.Y("storage_pct:Q", title="% full", scale=alt.Scale(domain=[0, 130]))
        colour = alt.Color("line:N", title=None, legend=alt.Legend(orient="top"),
                           scale=alt.Scale(domain=["Real storage", "Prediction"], range=[BLUE, ORANGE]))
        tips = [alt.Tooltip("date:T", format="%d %b %Y"), alt.Tooltip("storage_pct:Q", format=".0f", title="% full")]
        chart = (
            alt.Chart(lines).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=14)).encode(x=x, y=y, color=colour, tooltip=tips)
            + alt.Chart(ahead.tail(1)).mark_circle(size=90, color=ORANGE).encode(x=x, y=y, tooltip=tips)
            + alt.Chart(band).mark_rule(color=ORANGE, strokeWidth=2, opacity=0.6).encode(x=x, y="low:Q", y2="high:Q")
            + alt.Chart(pd.DataFrame({"y": [LOW]})).mark_rule(color=GREY, strokeDash=[4, 4]).encode(y="y:Q")
        )
        st.altair_chart(chart.properties(height=300), width="stretch")
        st.caption(f"Dashed line = {LOW}% (low water). Orange bar = usual range.")

    st.subheader("Why this prediction?")
    pushes = model.explain(row).iloc[0].rename_axis("clue").reset_index(name="points")
    pushes = pushes.reindex(pushes["points"].abs().sort_values(ascending=False).index)
    pushes["direction"] = pushes["points"].map(lambda p: "Pushes up" if p > 0 else "Pushes down")
    bars = alt.Chart(pushes).mark_bar().encode(
        x=alt.X("points:Q", title="Push on the prediction (points)"),
        y=alt.Y("clue:N", sort=None, title=None, axis=alt.Axis(labelLimit=300)),
        color=alt.Color("direction:N", title=None, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(domain=["Pushes up", "Pushes down"], range=[BLUE, ORANGE])),
        tooltip=["clue", alt.Tooltip("points:Q", format="+.1f")],
    )
    st.altair_chart(bars.properties(height=340), width="stretch")
    st.caption("How much each group of clues moves this prediction (SHAP values).")


def all_reservoirs_page(data, model, results):
    newest = get_newest(data, model, results)
    last = data["date"].max()
    newest["level"] = newest["predicted"].map(label)

    st.write(f"Prediction from the newest reading of each reservoir. The data ends on **{last:%d %B %Y}**.")
    current = newest[~newest["old"]]
    for column, name in zip(st.columns(3), ["🔴 Low", "🟡 Medium", "🟢 Good"]):
        column.metric(name, int((current["level"] == name).sum()))
    if newest["old"].any():
        st.caption(f"{int(newest['old'].sum())} reservoirs are not counted above, because their newest "
                   f"reading is more than {OLD_DAYS} days old. They are marked in the table.")

    newest["range"] = newest["range"].astype(str).map(area_name)
    table = newest.sort_values("predicted")[
        ["reservoir", "range", "date", "storage_now", "predicted", "level", "old"]]
    st.dataframe(
        table, hide_index=True, width="stretch", height=520,
        column_config={
            "reservoir": "Reservoir", "range": "Area",
            "date": st.column_config.DateColumn("Newest reading", format="DD MMM YYYY"),
            "storage_now": st.column_config.ProgressColumn("Storage then", format="%.0f%%", min_value=0, max_value=130),
            "predicted": st.column_config.ProgressColumn("28 days later", format="%.0f%%", min_value=0, max_value=130),
            "level": "Expected level",
            "old": st.column_config.CheckboxColumn("Old reading"),
        },
    )


def about_page(results, model):
    final, simple = results["scores"]["Final model"], results["scores"]["No change"]
    low = results["low_water"]["Final model"]
    st.markdown(f"""
**What it does.** It predicts how full a reservoir will be {HORIZON} days later.

**How good is it?** We tested it on {results['test_rows']:,} days of readings from {results['test_from']}
to {results['test_to']}, which the model never saw in training.

| | Average mistake (points) | R² |
|---|---|---|
| Guess "nothing will change" | {simple['MAE']:.1f} | {simple['R2']:.2f} |
| This model | **{final['MAE']:.1f}** | **{final['R2']:.2f}** |

**Please remember**
- It does not know future rain or when gates will be opened, so sudden changes are hard to predict.
- When a reservoir fell below {LOW}%, the model warned about it in {low['recall']:.0%} of cases.
  When it gave a warning, it was right {low['precision']:.0%} of the time.
- The {LOW}% and {GOOD}% limits are our own choice, not official limits.
- This is a student project. For real decisions, ask the Irrigation Department.

**Data.** Irrigation Department of Sri Lanka, collected by the
[Major-Reservoirs-Daily-Water-Level](https://github.com/hhumal/Major-Reservoirs-Daily-Water-Level) archive,
and [NASA POWER](https://power.larc.nasa.gov/) weather. Map: ground height from
[AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/), coastline from
[Natural Earth](https://www.naturalearthdata.com/), drawn with [three.js](https://threejs.org/). Model trained on data up to
{model.settings['trained_on']['to']}.
""")


st.title("💧 ReservoirCast LK")
st.write("How full will Sri Lanka's irrigation reservoirs be in 28 days?")

if not (DATA / "reservoir_storage.csv").exists():
    st.error("The data is missing. Please run src/01_download_data.py and then src/02_clean_data.py first.")
    st.stop()

storage, weather, info, data = get_data()
model, results = get_model(), get_results()
page_one, page_two, page_three = st.tabs(["Map and forecast", "All reservoirs", "About"])
with page_one:
    forecast_page(storage, weather, data, model, results)
with page_two:
    all_reservoirs_page(data, model, results)
with page_three:
    about_page(results, model)
