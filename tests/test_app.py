"""
Opens the app without a browser and checks that every reservoir works.

Run it from the project folder:
    python tests/test_app.py
"""

import datetime as dt
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parent.parent / "app" / "app.py"
sys.stdout.reconfigure(encoding="utf-8")


def prediction(app):
    assert not app.exception, app.exception[0].value
    return app.session_state["shown"]["predicted"]


def main(part=0, parts=1):
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    names = app.selectbox[0].options[part::parts]
    for name in names:
        app.selectbox[0].set_value(name).run()
        assert 0 <= prediction(app) <= 130, name

    app.selectbox[0].set_value("Minneriya").run()
    normal = prediction(app)
    app.slider[0].set_value(20.0).run()
    assert prediction(app) < normal, "less water today should give a lower prediction"

    app.selectbox[0].set_value("Kaudulla").run()
    app.date_input[0].set_value(dt.date(2025, 10, 15)).run()
    guess, truth = prediction(app), app.session_state["shown"]["truth"]
    assert truth is not None, "an old day should show what really happened"
    print(f"OK: {len(names)} reservoirs. Old day: prediction {guess:.0f}%, really {truth:.0f}%")


if __name__ == "__main__":
    main(*map(int, sys.argv[1:3]))
