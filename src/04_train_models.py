"""
Step 4: Train and tune the models.

  1. Baselines: "no change" and Linear Regression
  2. CatBoost and LightGBM with normal settings
  3. Optuna tries many settings and keeps the best (lowest error on validation)
  4. Mix the two models, choosing the weight on validation
  5. Train again on train + validation and save

The test period is NOT used in this script. It is kept for 05_evaluate.py.

Run it from the project folder:
    python src/04_train_models.py
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor

import lightgbm as lgb
import numpy as np
import optuna
import pandas as pd
from catboost import CatBoostRegressor

from features import CATEGORICAL, FEATURES, HORIZON, TARGET, build_features, load_data, split_by_time
from model import MODELS, catboost_input, make_linear_baseline, scores, to_storage

SEED = 42
TRIALS = 30          # how many settings Optuna tries for each model
MAX_TREES = 3000
PATIENCE = 100       # stop adding trees after 100 trees with no improvement
THREADS = max(1, (os.cpu_count() or 2) // 2)  # two models are tuned together, half the CPU each


def fit_catboost(train, valid, **settings):
    model = CatBoostRegressor(
        iterations=MAX_TREES, random_seed=SEED, thread_count=THREADS, eval_metric="MAE",
        cat_features=CATEGORICAL, allow_writing_files=False, verbose=False, **settings,
    )
    model.fit(catboost_input(train), train[TARGET],
              eval_set=(catboost_input(valid), valid[TARGET]), early_stopping_rounds=PATIENCE)
    return model


def fit_lightgbm(train, valid, **settings):
    model = lgb.LGBMRegressor(
        n_estimators=MAX_TREES, random_state=SEED, n_jobs=THREADS, deterministic=True, force_col_wise=True,
        verbose=-1, **settings,
    )
    model.fit(train[FEATURES], train[TARGET],
              eval_X=valid[FEATURES], eval_y=valid[TARGET], eval_metric="mae",
              callbacks=[lgb.early_stopping(PATIENCE, first_metric_only=True, verbose=False)])
    return model


def catboost_choices(trial):
    return {
        "loss_function": trial.suggest_categorical("loss_function", ["MAE", "RMSE"]),
        "learning_rate": trial.suggest_float("learning_rate", 0.02, 0.2, log=True),
        "depth": trial.suggest_int("depth", 4, 8),
        "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 1, 30, log=True),
        "random_strength": trial.suggest_float("random_strength", 0.1, 10, log=True),
    }


def lightgbm_choices(trial):
    return {
        "objective": trial.suggest_categorical("objective", ["mae", "rmse"]),
        "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.1, log=True),
        "num_leaves": trial.suggest_int("num_leaves", 8, 128, log=True),
        "min_child_samples": trial.suggest_int("min_child_samples", 20, 500, log=True),
        "colsample_bytree": trial.suggest_float("colsample_bytree", 0.4, 1.0),
        "subsample": trial.suggest_float("subsample", 0.5, 1.0),
        "subsample_freq": 1,
        "reg_lambda": trial.suggest_float("reg_lambda", 0.01, 30, log=True),
    }


def tune(name, fit, choices, predict, train, valid):
    """Try TRIALS settings and return the one with the lowest validation MAE."""
    def objective(trial):
        model = fit(train, valid, **choices(trial))
        return scores(valid["storage_future"], predict(model, valid))["MAE"]

    study = optuna.create_study(direction="minimize",
                                sampler=optuna.samplers.TPESampler(seed=SEED))
    study.optimize(objective, n_trials=TRIALS)
    study.trials_dataframe(attrs=("number", "value", "params")).to_csv(
        MODELS / f"tuning_{name}.csv", index=False)
    print(f"  {name}: best validation MAE {study.best_value} with {study.best_params}", flush=True)
    return choices(optuna.trial.FixedTrial(study.best_params))


def main():
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    MODELS.mkdir(exist_ok=True)
    data = build_features(*load_data())
    train, valid, _ = split_by_time(data)   # the test part is ignored here
    answer = valid["storage_future"]
    results = {}

    def cat_predict(model, part):
        return to_storage(part, model.predict(catboost_input(part)))

    def light_predict(model, part):
        return to_storage(part, model.predict(part[FEATURES]))

    print("1. Baselines", flush=True)
    results["No change"] = scores(answer, valid["storage_now"])
    linear = make_linear_baseline().fit(train[FEATURES], train[TARGET])
    results["Linear Regression"] = scores(answer, to_storage(valid, linear.predict(valid[FEATURES])))

    print("2. Boosting models with normal settings", flush=True)
    results["CatBoost (normal settings)"] = scores(answer, cat_predict(fit_catboost(train, valid), valid))
    results["LightGBM (normal settings)"] = scores(answer, light_predict(fit_lightgbm(train, valid), valid))
    print(pd.DataFrame(results).T.to_string(), flush=True)

    print(f"3. Tuning, {TRIALS} trials for each model", flush=True)
    with ThreadPoolExecutor(2) as pool:  # tune both at the same time
        light_job = pool.submit(tune, "lightgbm", fit_lightgbm, lightgbm_choices, light_predict, train, valid)
        cat_job = pool.submit(tune, "catboost", fit_catboost, catboost_choices, cat_predict, train, valid)
        light_settings, cat_settings = light_job.result(), cat_job.result()
    cat_model = fit_catboost(train, valid, **cat_settings)
    light_model = fit_lightgbm(train, valid, **light_settings)
    cat_valid, light_valid = cat_predict(cat_model, valid), light_predict(light_model, valid)
    results["CatBoost (tuned)"] = scores(answer, cat_valid)
    results["LightGBM (tuned)"] = scores(answer, light_valid)

    print("4. Mixing the two models", flush=True)
    weights = np.round(np.arange(0, 1.01, 0.1), 1)
    errors = [scores(answer, w * cat_valid + (1 - w) * light_valid)["MAE"] for w in weights]
    weight = float(weights[int(np.argmin(errors))])   # 0 or 1 means "use one model only"
    results["Final mix"] = scores(answer, weight * cat_valid + (1 - weight) * light_valid)
    table = pd.DataFrame(results).T
    print(table.to_string())
    print(f"CatBoost weight: {weight}", flush=True)
    table.to_csv(MODELS / "validation_results.csv", index_label="model")

    print("5. Training again on train + validation", flush=True)
    last_day = valid["date"].max()
    both = data[data[TARGET].notna() & (data["date"] <= last_day)]
    trees = {"catboost": cat_model.get_best_iteration() + 1, "lightgbm": light_model.best_iteration_}
    final_cat = CatBoostRegressor(iterations=trees["catboost"], random_seed=SEED,
                                  cat_features=CATEGORICAL, allow_writing_files=False,
                                  verbose=False, **cat_settings)
    final_cat.fit(catboost_input(both), both[TARGET])
    final_light = lgb.LGBMRegressor(n_estimators=trees["lightgbm"], random_state=SEED,
                                    deterministic=True, force_col_wise=True, verbose=-1,
                                    **light_settings)
    final_light.fit(both[FEATURES], both[TARGET])

    final_cat.save_model(str(MODELS / "catboost.cbm"))
    final_light.booster_.save_model(str(MODELS / "lightgbm.txt"))
    settings = {
        "horizon_days": HORIZON, "features": FEATURES, "catboost_weight": weight,
        "trees": trees, "catboost": cat_settings, "lightgbm": light_settings,
        "trained_on": {"from": f"{both['date'].min():%Y-%m-%d}", "to": f"{last_day:%Y-%m-%d}",
                       "rows": len(both)},
    }
    (MODELS / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    print(f"Saved. Trained on {len(both):,} rows up to {last_day:%Y-%m-%d}.")


if __name__ == "__main__":
    main()
