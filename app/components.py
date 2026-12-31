"""
Connects the parts made with HTML, CSS and JavaScript with the app (Python).
Everything is inside the project, so these parts also work without internet.

    map3d/        the 3D map of Sri Lanka
    ui/theme.css  the look of the whole page
    ui/forecast   the number tiles and the 3D reservoir
    ui/wall       the wall of reservoir tiles
"""

from pathlib import Path

import streamlit as st

APP = Path(__file__).resolve().parent


def read(name):
    return (APP / name).read_text(encoding="utf-8")


@st.cache_resource
def make_component(name):
    if name == "map":
        script = "\n".join([read("map3d/three.bundle.js"), f"const TERRAIN = {read('map3d/terrain.json')};",
                            read("ui/speed.js"), read("map3d/map3d.js")])
        html, css = read("map3d/map3d.html"), read("map3d/map3d.css")
    else:
        script = "\n".join([read("ui/lean.js"), read("ui/speed.js"), read(f"ui/{name}.js")])
        html, css = read(f"ui/{name}.html"), read("ui/tiles.css")
    return st.components.v2.component(f"reservoir_{name}", html=html, css=css, js=script)


def run_when_clicked(key, on_pick):
    """JavaScript sends the name of the clicked reservoir. We give it to on_pick(name)."""
    def clicked():
        name = st.session_state[key].get("picked")
        if name:
            on_pick(name)
    return clicked


def use_theme():
    st.html(APP / "ui" / "theme.css")


def show_map(reservoirs, limits, selected, history, on_pick):
    make_component("map")(key="map3d", on_picked_change=run_when_clicked("map3d", on_pick),
                          data={"reservoirs": reservoirs, "limits": limits, "selected": selected,
                                "history": history})


def show_forecast(forecast):
    make_component("forecast")(key="forecast", data=forecast)


def show_wall(reservoirs, on_pick):
    make_component("wall")(key="wall", on_picked_change=run_when_clicked("wall", on_pick),
                           data={"reservoirs": reservoirs})
