# Data Card: Sri Lanka Major Irrigation Reservoirs, daily storage and weather

**Status:** the cleaned files are not published yet. The archive we used has no licence, so we asked
its owner for permission first. Anyone can build the same files with `src/01_download_data.py` and
`src/02_clean_data.py`.

## Summary

| | |
|---|---|
| What it is | How full 74 major irrigation reservoirs were each day, with daily rain and temperature |
| Period | 1 October 2020 to 29 December 2026 |
| Storage records | 142,823 |
| Weather records | 177,822 (from 1 June 2020) |
| Country | Sri Lanka |

## Sources

- **Storage:** Irrigation Department of Sri Lanka, Water Management Branch, collected by the
  [Major-Reservoirs-Daily-Water-Level](https://github.com/hhumal/Major-Reservoirs-Daily-Water-Level) archive.
- **Weather:** [NASA POWER](https://power.larc.nasa.gov/) daily data at each reservoir's location.

## Files and columns

**reservoir_storage.csv** - one row per reservoir per day

| Column | Meaning |
|---|---|
| date | Day of the reading |
| reservoir | Reservoir name |
| storage_acft | Usable water in the reservoir (acre-feet) |
| storage_pct | storage_acft / capacity_acft x 100 |

**weather_daily.csv** - one row per reservoir per day

| Column | Meaning |
|---|---|
| date, reservoir | Same as above |
| rain_mm | Rain in the day (mm) |
| tmax_c | Highest temperature of the day (Celsius) |

**reservoirs.csv** - one row per reservoir

| Column | Meaning |
|---|---|
| reservoir | Reservoir name |
| range | Irrigation Department area |
| latitude, longitude | Location |
| capacity_acft | Usable capacity when full (acre-feet) |

## Cleaning

| Rule | Rows removed |
|---|---|
| Raw readings | (152,966 at the start) |
| No readable date (`#REF!`) | 602 |
| No readable storage value | 4,254 |
| Reading date later than the publish date | 41 |
| Above 130% or below 0% full | 38 |
| Repeated reading for the same day | 5,113 |
| One-day typing mistake (more than 20 points from its neighbours) | 95 |
| **Left** | **142,823** |

No values were invented. Missing days stay missing.

## Known limitations

- There is no storage data for April to September 2021.
- 2026 has fewer records than the other full years (16,261 against about 26,600).
- One reservoir, Alikota ara, has only 244 records.
- Some reservoirs often read a little above 100% (Yan Oya, Morana, Ellewela). We kept these values
  because they may be real.
- The spike rule compares each reading with the days around it, so a few real sudden changes may have
  been removed too.
- NASA rain is an estimate for a large area, not a rain gauge. Reservoirs close to each other
  often get the same rain value.
- The data does not say when gates were opened or how much water was given to farmers.
