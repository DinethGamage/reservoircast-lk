"""
Helper functions shared by training, evaluation and the app.
"""

import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
from catboost import CatBoostRegressor, Pool
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from features import CATEGORICAL, FEATURES, MAX_PCT, NUMERIC

MODELS = Path(__file__).resolve().parent.parent / "models"


# Easy names for charts and the app
NICE_NAMES = {
    "storage_now": "Storage today", "usual_change": "Usual change at this time of year",
    "season_sin": "Time of year (sin)", "season_cos": "Time of year (cos)",
    "range_storage": "Storage of the area today", "range_change_7d": "Change in the area, 7 days",
    "last_year_level": "Level at the same time last year", "tmax_14d": "Average max temperature, 14 days",
    "reservoir": "Reservoir name", "range": "Area name", "capacity_acft": "Capacity",
    "latitude": "Latitude", "longitude": "Longitude",
}


def nice(name):
    if name in NICE_NAMES:
        return NICE_NAMES[name]
    kind, days = name.rsplit("_", 1)
    return f"{'Rain' if kind == 'rain' else 'Storage change'}, last {days[:-1]} days"


def make_linear_baseline():
    """Linear Regression. Missing values are filled with the middle value."""
    numbers = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
    names = OneHotEncoder(handle_unknown="ignore")
    prepare = ColumnTransformer([("numbers", numbers, NUMERIC), ("names", names, CATEGORICAL)])
    return make_pipeline(prepare, LinearRegression())


def catboost_input(data):
    """CatBoost wants names as text."""
    return data[FEATURES].astype({name: str for name in CATEGORICAL})


def to_storage(data, change):
    """Final answer = storage now + predicted change, kept inside possible limits."""
    return np.clip(data["storage_now"].to_numpy() + np.asarray(change), 0, MAX_PCT)


def scores(actual, predicted):
    return {
        "MAE": round(float(mean_absolute_error(actual, predicted)), 3),
        "RMSE": round(float(root_mean_squared_error(actual, predicted)), 3),
        "R2": round(float(r2_score(actual, predicted)), 3),
    }


class ReservoirModel:
    """The final model: a weighted average of CatBoost and LightGBM."""

    def __init__(self, folder=MODELS):
        self.settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
        self.weight = self.settings["catboost_weight"]
        self.catboost = CatBoostRegressor().load_model(str(folder / "catboost.cbm"))
        self.lightgbm = lgb.Booster(model_file=str(folder / "lightgbm.txt"))

    def predict_change(self, data):
        cat = self.catboost.predict(catboost_input(data))
        light = self.lightgbm.predict(data[FEATURES])
        return self.weight * cat + (1 - self.weight) * light

    def predict(self, data):
        """Predicted storage (% full) after 28 days."""
        return to_storage(data, self.predict_change(data))

    def explain(self, data):
        """
        SHAP values: how many points each clue pushes the prediction up or down.
        Both libraries calculate them. Their last column is the starting value, not a clue.
        """
        cat = self.catboost.get_feature_importance(
            Pool(catboost_input(data), cat_features=CATEGORICAL), type="ShapValues")
        light = self.lightgbm.predict(data[FEATURES], pred_contrib=True)
        values = self.weight * cat + (1 - self.weight) * light
        assert np.allclose(values.sum(axis=1), self.predict_change(data), atol=1e-3)
        return values[:, :-1]
