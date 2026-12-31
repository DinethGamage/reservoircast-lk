"""
Connects the 3D map (JavaScript) with the app (Python).
"""

from pathlib import Path

import streamlit as st

FOLDER = Path(__file__).resolve().parent / "map3d"


def read(name):
    return (FOLDER / name).read_text(encoding="utf-8")


@st.cache_resource
def make_component():
    """Everything is inside the project, so the map also works without internet."""
    script = "\n".join([read("three.bundle.js"), f"const TERRAIN = {read('terrain.json')};", read("map3d.js")])
    return st.components.v2.component("reservoir_map", html=read("map3d.html"), css=read("map3d.css"), js=script)


def show_map(reservoirs, limits, selected, history, on_pick):
    """Draw the map. on_pick(name) runs when the user clicks a reservoir."""
    def clicked():
        name = st.session_state["map3d"].get("picked")
        if name:
            on_pick(name)

    make_component()(key="map3d", on_picked_change=clicked,
                     data={"reservoirs": reservoirs, "limits": limits, "selected": selected,
                           "history": history})
