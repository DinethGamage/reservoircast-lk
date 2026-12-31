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

from components import show_forecast, show_map, show_wall, use_theme  # noqa: E402
from features import DATA, FEATURES, HORIZON, build_features, load_data, one_reservoir  # noqa: E402
from model import ReservoirModel  # noqa: E402

LOW, GOOD = 30, 60                      # our own limits, not official ones
FIRST_DAY = pd.Timestamp("2025-04-01")  # the model never saw data from this day onwards
OLD_DAYS = 14                           # readings older than this are marked as old
WATER, LOTUS, CLAY, GREY = "#2fa9cf", "#d9699a", "#d98348", "#a9c6d2"   # the same colours as in ui/theme.css
PAGES = ["Map and forecast", "All reservoirs", "About"]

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


def level(percent):
    if percent < LOW:
        return "low"
    if percent < GOOD:
        return "medium"
    return "good"


def area_name(name):
    """The department's sheet writes Anuradhapura without the second h."""
    return name.replace("Anuradapura", "Anuradhapura")


def advice(percent):
    if percent < LOW:
        return "Water shortage risk. Plan early: use less water, or choose crops that need less."
    if percent < GOOD:
        return "Use water carefully and check again next week."
    return "There should be enough water."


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
    """Runs when the user clicks a tank on the map or a tile on the wall."""
    st.session_state["reservoir"] = name
    st.session_state["page"] = PAGES[0]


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
    left, right = st.columns([1, 3.4], gap="small")

    with left, st.container(key="controls", height="stretch"):
        st.subheader("Try it", anchor=False)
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
        new_storage = st.slider("Storage on that day", 0.0, 130.0,
                                round(real_storage, 1), 0.5, format="%.0f%%", key=f"s-{key}")
        new_rain = st.slider("Rain in the 30 days before", 0.0, max(1000.0, round(real_rain + 100)),
                             round(real_rain, 0), 5.0, format="%.0f mm", key=f"r-{key}")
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
        show_forecast({
            "name": name, "area": area_name(str(row["range"].iloc[0])),
            "day": f"{day:%d %b %Y}", "future_day": f"{future_day:%d %b %Y}", "month": f"{day:%B}",
            "is_newest": bool(day == mine["date"].max()), "changed": bool(changed),
            "now": now, "real_now": real_storage, "rain": float(new_rain),
            "predicted": predicted, "low": low_end, "high": high_end,
            "level": level(predicted), "advice": advice(predicted),
            "truth": float(future) if pd.notna(future) and not changed else None,
        })
    # The automatic test (tests/test_app.py) reads these numbers
    st.session_state["shown"] = {"predicted": predicted, "truth": None if pd.isna(future) else float(future)}

    chart_place, why_place = st.columns([1.35, 1], gap="small")
    with chart_place, st.container(key="chart", height="stretch"):
        st.subheader("The last 6 months and the next 28 days", anchor=False)
        st.altair_chart(storage_chart(storage, name, day, future_day, now, predicted, low_end, high_end), width="stretch")
        st.caption(f"Dashed line = {LOW}% (low water). Pink bar = usual range. Every dot is one reading.")
    with why_place, st.container(key="why", height="stretch"):
        st.subheader("Why this prediction?", anchor=False)
        st.altair_chart(why_chart(model.explain(row).iloc[0]), width="stretch")
        st.caption("Blue clues push the prediction up and orange clues push it down. The numbers are points (SHAP values).")


def quiet(chart, height):
    """The same quiet style for every chart."""
    return (chart.properties(height=height, background="transparent")
            .configure_view(strokeWidth=0)
            .configure_axis(grid=True, gridColor="#1d4557", domain=False, ticks=False, labelColor=GREY, titleColor=GREY,
                            labelFont="Yaldevi", titleFont="Yaldevi", labelFontSize=13, titleFontSize=13, titleFontWeight="normal")
            .configure_legend(labelColor="#eaf4f8", labelFont="Yaldevi", labelFontSize=14, symbolStrokeWidth=3))


def storage_chart(storage, name, day, future_day, now, predicted, low_end, high_end):
    past = storage[(storage["reservoir"] == name)
                   & storage["date"].between(day - pd.Timedelta(days=180), day)]
    past = past[["date", "storage_pct"]].sort_values("date")
    past["part"] = (past["date"].diff().dt.days > 10).cumsum()      # do not join readings over a long gap
    ahead = pd.DataFrame({"date": [day, future_day], "storage_pct": [now, predicted]})
    band = pd.DataFrame({"date": [future_day], "low": [low_end], "high": [high_end]})
    lines = pd.concat([past.assign(line="Real storage"), ahead.assign(line="Prediction", part=-1)])
    x = alt.X("date:T", title=None, axis=alt.Axis(format="%b", tickCount="month", grid=False))
    y = alt.Y("storage_pct:Q", title="% full", scale=alt.Scale(domain=[0, 130]), axis=alt.Axis(values=[0, 30, 60, 100, 130]))
    colour = alt.Color("line:N", title=None, legend=alt.Legend(orient="top"),
                       scale=alt.Scale(domain=["Real storage", "Prediction"], range=[WATER, LOTUS]))
    tips = [alt.Tooltip("date:T", format="%d %b %Y", title="Day"), alt.Tooltip("storage_pct:Q", format=".0f", title="% full")]
    water = alt.Gradient(gradient="linear", x1=1, x2=1, y1=1, y2=0,
                         stops=[alt.GradientStop(color="rgba(47,169,207,0)", offset=0),
                                alt.GradientStop(color="rgba(47,169,207,0.5)", offset=1)])
    return quiet(
        alt.Chart(past).mark_area(color=water).encode(x=x, y=y.stack(None), detail="part:N")
        + alt.Chart(lines).mark_line(strokeWidth=2.5, point=alt.OverlayMarkDef(size=16)).encode(x=x, y=y, color=colour, detail="part:N", tooltip=tips)
        + alt.Chart(band).mark_rule(color=LOTUS, strokeWidth=8, opacity=0.45, strokeCap="round").encode(x=x, y="low:Q", y2="high:Q")
        + alt.Chart(ahead.tail(1)).mark_circle(size=150, color=LOTUS, opacity=1, stroke="#ffffff", strokeWidth=2).encode(x=x, y=y, tooltip=tips)
        + alt.Chart(pd.DataFrame({"y": [LOW]})).mark_rule(color=GREY, strokeDash=[5, 5]).encode(y="y:Q"), 330)


def why_chart(pushes):
    pushes = pushes.rename_axis("clue").reset_index(name="points")
    pushes = pushes.reindex(pushes["points"].abs().sort_values(ascending=False).index)
    pushes["direction"] = pushes["points"].map(lambda p: "Pushes up" if p > 0 else "Pushes down")
    pushes["text"] = pushes["points"].map("{:+.1f}".format)
    widest = max(1.0, pushes["points"].abs().max()) * 1.6
    base = alt.Chart(pushes).encode(
        x=alt.X("points:Q", title=None, axis=None, scale=alt.Scale(domain=[-widest, widest])),
        y=alt.Y("clue:N", sort=None, title=None, axis=alt.Axis(labelLimit=190, labelPadding=10, grid=False)),
        tooltip=[alt.Tooltip("clue", title="Clue"), alt.Tooltip("points:Q", format="+.1f", title="Points")])
    bars = base.mark_bar(size=22, cornerRadiusEnd=5).encode(
        color=alt.Color("direction:N", legend=None,
                        scale=alt.Scale(domain=["Pushes up", "Pushes down"], range=[WATER, CLAY])))
    words = dict(color="#eaf4f8", font="Yaldevi", fontSize=14)
    right = base.transform_filter("datum.points >= 0").mark_text(align="left", dx=7, **words).encode(text="text")
    left = base.transform_filter("datum.points < 0").mark_text(align="right", dx=-7, **words).encode(text="text")
    return quiet(bars + right + left, 330)


def all_reservoirs_page(data, model, results):
    newest = get_newest(data, model, results)
    st.write(f"Every tile is one reservoir, filled to its predicted level in {HORIZON} days. "
             f"Click a tile to open its forecast. The data ends on {data['date'].max():%d %B %Y}.")
    show_wall([{
        "name": r.reservoir, "area": area_name(r.range), "now": round(r.storage_now, 2), "next": round(r.predicted, 2),
        "level": level(r.predicted), "old": bool(r.old), "date": f"{r.date:%d %b %Y}",
    } for r in newest.itertuples()], pick_reservoir)

    with st.expander("See the same data as a table"):
        newest["range"] = newest["range"].astype(str).map(area_name)
        newest["level"] = newest["predicted"].map(level).str.title()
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
                "old": st.column_config.CheckboxColumn(f"Older than {OLD_DAYS} days"),
            },
        )


def about_page(results, model, reservoirs):
    final, simple = results["scores"]["Final model"], results["scores"]["No change"]
    low = results["low_water"]["Final model"]
    day = lambda text: f"{pd.Timestamp(text).day} {pd.Timestamp(text):%B %Y}"  # noqa: E731
    st.html(f"""
<div class="about">
  <section class="tile full">
    <h3>How big is the average mistake?</h3>
    <p>Smaller is better. One point is 1% of a full reservoir.</p>
    <div class="score"><span>Guess "no change"</span><div class="bar"><i style="width:{simple['MAE'] / 15:.0%}"></i></div><b>{simple['MAE']:.1f} points</b></div>
    <div class="score"><span>This model</span><div class="bar"><i class="ours" style="width:{final['MAE'] / 15:.0%}"></i></div><b>{final['MAE']:.1f} points</b></div>
    <p>We tested both on days the model never saw in training: {day(results['test_from'])} to {day(results['test_to'])}.
    R² is {final['R2']:.2f} for the model and {simple['R2']:.2f} for the simple guess.</p>
  </section>
  <section class="tile"><div class="big">{reservoirs}</div><p>irrigation reservoirs in Sri Lanka</p></section>
  <section class="tile"><div class="big">{HORIZON}</div><p>days between the reading and the prediction</p></section>
  <section class="tile"><div class="big">{results['test_rows']:,}</div><p>readings used only for testing</p></section>
  <section class="tile full">
    <h3>How it works</h3>
    <div class="steps">
      <div><span>1</span><strong>Read</strong><p>Take the newest storage reading, and rain and temperature from NASA.</p></div>
      <div><span>2</span><strong>Find clues</strong><p>For example: rain in the last 30 days, and storage at this time in earlier years.</p></div>
      <div><span>3</span><strong>Predict</strong><p>Two models, CatBoost and LightGBM, each give an answer. We use the average.</p></div>
      <div><span>4</span><strong>Explain</strong><p>SHAP values show which clues moved the prediction up or down.</p></div>
    </div>
  </section>
  <section class="tile wide">
    <h3>Please remember</h3>
    <ul>
      <li>It does not know future rain or when gates will be opened, so sudden changes are hard to predict.</li>
      <li>When a reservoir fell below {LOW}%, the model warned about it in {low['recall']:.0%} of cases.
          When it gave a warning, it was right {low['precision']:.0%} of the time.</li>
      <li>The {LOW}% and {GOOD}% limits are our own choice, not official limits.</li>
      <li>This is a student project. For real decisions, ask the Irrigation Department.</li>
    </ul>
  </section>
  <section class="tile wide">
    <h3>Data and tools</h3>
    <ul>
      <li>Storage: Irrigation Department of Sri Lanka, collected by the
          <a href="https://github.com/hhumal/Major-Reservoirs-Daily-Water-Level">Major-Reservoirs-Daily-Water-Level</a> archive.</li>
      <li>Weather: <a href="https://power.larc.nasa.gov/">NASA POWER</a>.</li>
      <li>Map: <a href="https://registry.opendata.aws/terrain-tiles/">AWS Terrain Tiles</a> and
          <a href="https://www.naturalearthdata.com/">Natural Earth</a>, drawn with <a href="https://threejs.org/">three.js</a>.</li>
      <li>Fonts: Gemunu Libre and Yaldevi by <a href="https://github.com/mooniak">Mooniak</a>, Colombo.</li>
      <li>The model was trained on data up to {day(model.settings['trained_on']['to'])}.</li>
    </ul>
  </section>
</div>
""")


use_theme()
st.html("""
<div class="brand">
  <img src="app/static/logo.svg" alt="">
  <div><h1>ReservoirCast LK</h1><p>How full will Sri Lanka's reservoirs be in 28 days?</p></div>
</div>
""")

if not (DATA / "reservoir_storage.csv").exists():
    st.error("The data is missing. Please run src/01_download_data.py and then src/02_clean_data.py first.")
    st.stop()

storage, weather, info, data = get_data()
model, results = get_model(), get_results()
page_one, page_two, page_three = st.tabs(PAGES, key="page", on_change="rerun")
with page_one:
    forecast_page(storage, weather, data, model, results)
with page_two:
    all_reservoirs_page(data, model, results)
with page_three:
    about_page(results, model, data["reservoir"].nunique())
