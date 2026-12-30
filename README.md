# ReservoirCast LK

Predicting how full Sri Lanka's major irrigation reservoirs (wewa) will be **28 days from now**.

CM4371 - Machine Learning & Pattern Recognition, individual assignment.

> **Status:** work in progress. Finished so far: data download.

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

Published dataset link: *to be added*

## Setup

You need Python 3.13. In PowerShell, from the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run

```powershell
.\.venv\Scripts\python.exe src\01_download_data.py
```

## Related work

- [kaudulla-reservoir-forecast](https://github.com/Anuradha-Herath/kaudulla-reservoir-forecast)
  predicts one reservoir (Kaudulla) 7 days ahead. ReservoirCast LK covers 74 reservoirs, 28 days ahead.
