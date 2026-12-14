# Weather ETL

[![tests](https://github.com/V4rthur/weather-etl-clean/actions/workflows/tests.yml/badge.svg)](https://github.com/V4rthur/weather-etl-clean/actions/workflows/tests.yml)

A daily pipeline that collects weather forecasts for six cities in Uzbekistan, stores them in SQL Server, verifies the
numbers behind every KPI, measures how accurate the forecasts turn out to be, and reports it all in Power BI.

![Overview page of the dashboard](docs/images/overview.jpg)

## Features

- **Layered storage.** API responses are kept untouched in an append-only raw layer; a clean layer is rebuilt from it on
  every run.
- **Independent KPI verification.** Each KPI is computed from the clean table with pandas and recomputed from the raw
  layer with plain SQL. Any mismatch fails the run.
- **Forecast accuracy.** Saved forecasts are scored against airport weather station readings once their date has passed.
- **Model comparison.** ECMWF, GFS and ICON forecasts, 1-7 days ahead, scored against the same observations.
- **Run history.** Every run and every check result is logged to the database.
- **Dashboard.** A six-page dark-theme Power BI report with custom SVG visuals.

## Architecture

```mermaid
flowchart LR
    API[Open-Meteo APIs] --> E[extract_to_raw.py]
    METAR[IEM METAR archive] --> S[stations.py]
    E --> R[(Raw tables)]
    S --> R
    R --> T[transform_to_clean.py]
    T --> C[(Clean table)]
    C --> K[kpi_verification.py]
    R --> K
    R --> V[(Accuracy views)]
    C --> P[Power BI report]
    V --> P
    K --> L[(Run log and checks)]
    L --> P
```

`run_pipeline.py` runs the whole flow, including model forecasts (`model_accuracy.py`) and current and hourly
conditions (`extras.py`).

**Cities:** Tashkent, Samarkand, Bukhara, Namangan, Andijan, Nukus.

## Getting started

### Requirements

- Windows with SQL Server (Windows authentication) and *ODBC Driver 17 for SQL Server*
- Python 3
- Power BI Desktop, to open the report

### Install and run

From the `weather_etl_project` folder:

```powershell
pip install -r requirements.txt
```

```powershell
python run_pipeline.py
```

The `WeatherETL` database, its tables and views are created automatically. The exit code is `0` only if every stage
succeeded and every check passed.

To fill the model comparison with a year of history (once):

```powershell
python model_accuracy.py --days 365
```

### Configuration

| Environment variable | Default | Purpose |
|---|---|---|
| `WEATHER_SQL_SERVER` | `.` | SQL Server instance |
| `WEATHER_SQL_DB` | `WeatherETL` | Database name |

Cities, variables and data sources are set in [`config.py`](weather_etl_project/config.py).

### Offline mode

`python run_pipeline.py --offline` loads the sample files in `data/` and skips model, station and current-condition
data. Sample rows count as the newest load, so point it at a separate database
(`WEATHER_SQL_DB=WeatherETL_test`).

## Scheduling

From the same folder, register a Windows scheduled task, `WeatherETL Daily`, that runs the pipeline every day at 10:00:

```powershell
powershell -ExecutionPolicy Bypass -File .\schedule_task.ps1
```

The task runs while you are logged on; a missed start runs as soon as possible. Logs go to `logs/etl_log.txt`.

### Telegram messages (optional)

After a successful run a Telegram message starts with a warnings card when needed: hard frost (low of -5 °C or less),
extreme heat (high of 38 °C or more), heavy precipitation (10 mm or more) or strong wind (40 km/h or more). It then
summarises today's weather (cities likely to get precipitation, warmest and coldest) and shows a card per city, marked
if a warning applies: conditions, current, low and high temperature, chance of precipitation and wind. A run that ends with a failed check or an error sends the reason. Create a bot with
[@BotFather](https://t.me/BotFather), send it a message, and read your chat id from
`https://api.telegram.org/bot<token>/getUpdates`. Then set both user environment variables
(`WEATHER_TELEGRAM_TOKEN`, `WEATHER_TELEGRAM_CHAT`), sign out and in so the scheduled task sees them, and test from
`weather_etl_project`:

```powershell
python notify.py
```

Without the variables nothing is sent. Keep the token out of the repository.

## Data model

| Object | Content |
|---|---|
| `raw_weather_data` | forecasts as received, with the original JSON; append-only |
| `clean_weather_data` | one row per city and date, with derived columns and flags |
| `raw_actual_weather` | observed-period data from the Open-Meteo archive |
| `raw_station_response`, `station_daily` | airport METAR temperatures and daily max/min |
| `fact_forecast_accuracy` | saved forecast against actual, per city, date and days ahead (0-6) |
| `raw_model_response`, `model_forecast_daily` | ECMWF, GFS and ICON forecasts |
| `fact_model_accuracy`, `model_summary` | model error by city and days ahead |
| `raw_extra_response`, `current_weather`, `hourly_forecast`, `daily_extra` | current and hourly conditions, UV, sunrise, sunset |
| `dim_city`, `dim_date` | dimensions for the report |
| `etl_run`, `kpi_result` | run log and the result of every check |

### Transformation rules

- Clean keeps the latest load per city and date, so past dates remain available. If that load has a missing value, the
  day is left out and a warning is logged.
- `temp_avg = (temp_max + temp_min) / 2`, `temp_range = temp_max - temp_min`.
- Hot day: `temp_max >= 30`. Rainy day: `precipitation > 0`.
- Comfort level from `temp_avg`: below 0 Very Cold, 0 to under 15 Cold, 15 to under 25 Comfortable, 25 to under 32 Warm,
  32 and above Hot.
- WMO weather codes are grouped into categories; unknown codes become `Other`.
- Dates are in `Asia/Tashkent`.

## Data quality

Seven KPIs (city count, latest maximum temperature in Tashkent and in Samarkand, average maximum temperature, hot days,
rainy days, last refresh date) are checked two ways. Seven integrity checks cover row count, formulas, flags, nulls and
duplicates. Results are written to `kpi_results.csv` and to the `kpi_result` table. The KPIs and the dashboard KPI
cards describe the current forecast: days from the date of the latest load onward (seven days after a normal run).
Older days stay in the clean table for the trend pages. "Latest" means the last forecast date in the data.

```powershell
python tests.py
```

The tests need a reachable SQL Server; rows they insert are rolled back. GitHub Actions runs them against SQL Server
LocalDB on every pull request and push to `main`.

## Dashboard

Open [`weather.pbix`](weather_etl_project/powerbi/weather.pbix), or the project file `powerbi/Weather.pbip`, and click
**Refresh**.

| Page | Shows |
|---|---|
| Overview | current conditions, hourly strip, seven-day cards, map and city comparison |
| Forecast | KPI cards, average temperature by city, daily forecast table |
| Trends | temperature calendar, map, trend, weather categories, hottest city-days |
| Accuracy | forecast misses against station readings, by city and days ahead |
| Models | best model by city and lead time, scoreboard, monthly error |
| Pipeline health | run history, latest check results, run log |

### Forecast

![Forecast page](docs/images/forecast.jpg)

### Trends

![Trends page](docs/images/trends.jpg)

### Accuracy

![Accuracy page](docs/images/accuracy.jpg)

### Models

![Models page](docs/images/models.jpg)

### Pipeline health

![Pipeline health page](docs/images/pipeline-health.jpg)

Maps use Azure Maps and need a signed-in Power BI Desktop. Build notes are in
[`powerbi/BUILD.md`](weather_etl_project/powerbi/BUILD.md).

## Reading the accuracy numbers

For 2025-12-04 to 2026-12-03, the one-day-ahead error in maximum temperature against stations was ICON 1.25 °C,
ECMWF 1.52 °C and GFS 1.88 °C.

- Temperature is scored against airport stations (UZTT, UZSS, UZSB, UZFN, UZFA, UZNN). A station day needs reports in at
  least 22 different hours. Readings are whole degrees, and airports are some distance from the forecast points.
- Rain is scored against Open-Meteo reanalysis, which leans on ECMWF and likely favours it. Against reanalysis the same
  temperature errors were ECMWF 0.83, ICON 1.13 and GFS 1.97 °C.
- ICON has no seven-day lead, so day 7 is excluded from model comparisons.
- Accuracy of the pipeline's own saved forecasts starts empty and fills as forecast dates pass. If a day has several
  runs, the last one counts.

## Project structure

```
weather_etl_project/
├── run_pipeline.py          orchestrates a full run
├── extract_to_raw.py        forecasts and archive data into raw tables
├── transform_to_clean.py    pandas cleaning and derived columns
├── kpi_verification.py      KPI and integrity checks
├── model_accuracy.py        ECMWF / GFS / ICON comparison
├── stations.py              airport METAR observations
├── extras.py                current and hourly conditions
├── notify.py                Telegram run report and failure alert
├── config.py, logger.py     settings, database access, logging
├── schedule_task.ps1        daily Windows task
├── tests.py
├── sql/                     table, view and KPI scripts
├── data/                    sample responses for offline runs
└── powerbi/                 Power BI project, .pbix and measures
```

## Data sources

- Weather forecasts, archive and previous model runs: [Open-Meteo](https://open-meteo.com/) (free, no API key)
- Station observations: [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/) METAR archive

## License

The code is released under the [MIT License](LICENSE). Weather data belongs to its providers and keeps their terms.
