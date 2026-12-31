# ReservoirCast LK

Predicting how full Sri Lanka's major irrigation reservoirs (wewa) will be **28 days from now**.

CM4371 - Machine Learning & Pattern Recognition, individual assignment.

![The app](report/figures/09_app.png)

## The problem

Farmers in Sri Lanka's dry zone depend on reservoir water. An early warning of low water
gives farmers and irrigation officers time to plan.

- **Input:** reservoir, storage today, recent changes, recent rain, time of year
- **Output:** expected storage (% full) after 28 days

## Data sources

| Data | Source |
|---|---|
| Daily reservoir storage | Irrigation Department of Sri Lanka, Water Management Branch ([public sheet](https://docs.google.com/spreadsheets/d/e/2PACX-1vTcSGhi9RESl7CMCl1TQnrKe07Gx5Q696YiSB9jneIHqIP9lifpqSErgI3D5k9KtQXSdW5JpycIIr5e/pubhtml)), collected by the [Major-Reservoirs-Daily-Water-Level](https://github.com/hhumal/Major-Reservoirs-Daily-Water-Level) archive |
| Daily rain and temperature | [NASA POWER](https://power.larc.nasa.gov/) |

The cleaned dataset is described in [DATA_CARD.md](DATA_CARD.md). It is not published yet, because the
archive has no licence and we are waiting for the owner's permission. The steps below build the same
files on your computer.

## Results

Tested on 30,359 readings from April 2025 to November 2026, which the model never saw in training.
MAE is the average mistake in percentage points, so smaller is better.

| Model | MAE | RMSE | R² |
|---|---|---|---|
| Guess "nothing will change" | 11.97 | 17.58 | 0.54 |
| Linear Regression | 10.52 | 14.40 | 0.69 |
| **Final model (CatBoost + LightGBM)** | **8.82** | **13.26** | **0.74** |

- It is better than "no change" in 69 of 74 reservoirs.
- It is weakest in October and November, when heavy rain can fill a reservoir quickly.
- **Low-water warnings are limited:** when a reservoir fell below 30%, the model warned about it in only
  31% of cases. When it gave a warning, it was right 76% of the time.

## Setup

You need Python 3.13. In PowerShell:

```powershell
git clone https://github.com/DinethGamage/reservoircast-lk.git
cd reservoircast-lk
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## The app

- **3D map** of Sri Lanka with real mountains. Every reservoir is a water tank filled to its level.
- **3D reservoir**: a cut-open wewa shows the water now, the prediction (pink line) and the usual range.
  More rain falls when the last 30 days were wetter.
- **All reservoirs** page: one tile for each reservoir. Search, filter, and click a tile to open its forecast.
- **Point** at a tank to see its prediction. **Click** it to open the full forecast.
- Switch between **Today** and **In 28 days**, or show only low, medium or good reservoirs.
- **Time machine**: press play and watch the real levels from September 2020 to December 2026.
  "Driest week" and "Cyclone Ditwah" jump to two important times.
- **What if?** Change today's storage or the recent rain, and see the prediction and the tank change.
- Choose an old day to compare the prediction with what really happened.

The map and the fonts are stored in the project, so the app also works without internet.

![Time machine in September 2023, when 38 reservoirs were below 30%](report/figures/10_time_machine.png)

![The page with all reservoirs](report/figures/11_all_reservoirs.png)

## Run the app

The trained model is already in `models/`. The app also needs the data, so run steps 1 and 2 once:

```powershell
.\.venv\Scripts\python.exe src\01_download_data.py
.\.venv\Scripts\python.exe src\02_clean_data.py
.\.venv\Scripts\python.exe -m streamlit run app\app.py
```

Then open http://localhost:8600. The app runs on your own computer. There is no public version yet.

## Repeat the whole project

| Step | Script | What it does |
|---|---|---|
| 1 | `src/01_download_data.py` | Download reservoir and weather data |
| 2 | `src/02_clean_data.py` | Fix dates, wrong values and repeated rows |
| 3 | `src/03_explore_data.py` | Make charts |
| 4 | `src/04_train_models.py` | Train baselines, tune CatBoost and LightGBM, save the final model |
| 5 | `src/05_evaluate.py` | Test on data the model never saw, and explain it with SHAP |

`src/build_map.py` builds the 3D island (already done, in `app/map3d/`). `src/features.py` makes the model's inputs. `src/model.py` has helper code used by training and the app. `app/components.py` connects the 3D parts and tiles (`app/map3d/`, `app/ui/`) with Python.

To test the app: `.\.venv\Scripts\python.exe tests\test_app.py`

## Limitations

- The model does not know future rain or when gates will be opened.
- NASA rain is an estimate for a large area, not a rain gauge.
- The 30% and 60% limits in the app are our own choice, not official limits.
- This is a student project. Do not use it alone for real decisions.

## Related work

- [kaudulla-reservoir-forecast](https://github.com/Anuradha-Herath/kaudulla-reservoir-forecast)
  predicts one reservoir (Kaudulla) 7 days ahead. ReservoirCast LK covers 74 reservoirs, 28 days ahead.

## Credits

- Irrigation Department of Sri Lanka, Water Management Branch
- The [Major-Reservoirs-Daily-Water-Level](https://github.com/hhumal/Major-Reservoirs-Daily-Water-Level) archive
- [NASA POWER](https://power.larc.nasa.gov/), NASA Langley Research Center
- Map: [AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/), [Natural Earth](https://www.naturalearthdata.com/)
  and [three.js](https://threejs.org/) (MIT License)
- Fonts: Gemunu Libre and Yaldevi by [Mooniak](https://github.com/mooniak) (SIL Open Font License)
- CatBoost, LightGBM, Optuna, scikit-learn, pandas, Streamlit
- Built with help from Claude (AI assistant by Anthropic)
