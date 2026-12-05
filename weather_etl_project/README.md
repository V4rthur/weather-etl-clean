# Weather Data ETL Pipeline

Takes 7-day weather forecasts for six Uzbek cities from the free Open-Meteo API, stores them raw in SQL Server,
cleans them with pandas, verifies the KPIs and feeds a Power BI report.

**Tech:** Python, requests, pandas, pyodbc, SQL Server, Power BI, Windows Task Scheduler.

## How it works
```
Open-Meteo API -> raw_weather_data -> pandas -> clean_weather_data -> KPI check -> Power BI
 extract_to_raw.py                  transform_to_clean.py          kpi_verification.py
                         run_pipeline.py runs all of it
```

## Level 2: accuracy, star schema, run log
Each run also loads the last 14 completed days from the Open-Meteo **archive API** into `raw_actual_weather`.

| Object | Content |
|---|---|
| `fact_forecast_accuracy` | forecast vs actual per city, target date and issue date; `days_ahead` 0-6 |
| `clean_weather_data` | the current forecast fact (TZ table) |
| `dim_city`, `dim_date` | dimensions for Power BI |
| `etl_run` | one row per pipeline run: times, status, row counts, KPI pass/fail, error |
| `kpi_result` | each KPI check of each run: computed, expected, PASS/FAIL |

- A forecast can be scored only after its date has passed, so accuracy starts empty and fills day by day.
- Actual temperatures are airport station readings; actual rain is weather-model reanalysis. A date is scored
  only when both exist.
- If a day has several runs, the last one counts as that day's forecast. `days_ahead` 0 is a same-day forecast.
- `days_ahead` goes up to 6 (7 forecast days).
- Actuals are fetched after the KPI check, so an archive outage cannot block the forecast; the run is logged as ERROR.

## Model comparison
`model_accuracy.py` loads what ECMWF, GFS and ICON forecast 1-7 days ahead (Open-Meteo **Previous Runs API**,
hourly, aggregated to days) and scores it against the same actuals. Load a year of history (forecasts, reanalysis and stations) once:
```powershell
python model_accuracy.py --days 365
```
The daily pipeline then refreshes the last 14 days (skipped with `--offline`).

| Object | Content |
|---|---|
| `raw_model_response` | original API responses |
| `model_forecast_daily` | daily max, min, rain per city, model, date, days ahead |
| `fact_model_accuracy` | forecast vs actual; `in_common_sample` = all 3 models have the row |
| `model_summary` | error by city, model and days ahead, common sample only |
| `raw_station_response`, `station_daily` | airport METAR temperatures (`stations.py`) and daily max/min |

Read the results with care:
- **Temperature** is scored against airport stations (UZTT, UZSS, UZSB, UZFN, UZFA, UZNN; Iowa Environmental
  Mesonet METAR archive). A station day needs reports in at least 22 different hours. Readings are whole degrees,
  and airports are some distance from the city points the models are asked about.
- **Rain** is still scored against Open-Meteo's archive reanalysis, which leans on ECMWF and likely favours it.
- `reanalysis_error_temp_*` keeps the old temperature comparison. It favours ECMWF: for 2025-12-04 to 2026-12-03,
  1-day max temperature error was ICON 1.25 / ECMWF 1.52 / GFS 1.88 °C against stations, but
  1.13 / 0.83 / 1.97 against reanalysis.
- ICON has no 7-day lead, so day 7 is outside the common sample.
- These are separate from `fact_forecast_accuracy`, which scores the forecasts this pipeline saved itself.

## Extra data for the Overview page
`extras.py` loads current conditions, the hourly forecast, UV, sunrise and sunset into `raw_extra_response`
(append-only) and `current_weather`, `hourly_forecast`, `daily_extra` (latest load only). It runs at the end of the
pipeline and is skipped with `--offline`.

## Setup
Needs SQL Server on this machine (Windows authentication) and "ODBC Driver 17 for SQL Server".
```powershell
pip install -r requirements.txt
```
```powershell
python run_pipeline.py
```
The database `WeatherETL` and all tables and views are created automatically.
Another server or database: set `WEATHER_SQL_SERVER` / `WEATHER_SQL_DB`.

Tests:
```powershell
python tests.py
```

Without internet, `python run_pipeline.py --offline` loads the two sample files in `data/`.
Those rows count as the newest load, so use a test database (`WEATHER_SQL_DB=WeatherETL_test`).

## KPI verification
Each KPI is **computed** from `clean_weather_data` with pandas and **expected** from the raw layer with plain SQL
(`sql/kpi_queries.sql`). Integrity checks cover the formulas, flags, nulls, duplicates and row count.
Results go to `kpi_results.csv`, and a pipeline run also saves them to `kpi_result`. Any FAIL or error gives exit code 1.
The CSV and log are shared by all databases, so run the live pipeline last before handing in the CSV.

## Rules and assumptions
- Raw is append-only; every run adds 42 forecast rows and 84 actual rows. Clean is rebuilt each run with the latest load per (city, date),
  so it also keeps past forecast dates and grows by about 6 rows a day.
- `raw_json` holds the city's whole original API response.
- If the latest load has a null for a day, that day is left out of clean (logged as a warning).
- Dates use `Asia/Tashkent`.
- "Latest max temp" means the last forecast date in the data.
- Comfort: below 0 Very Cold, 0 to under 15 Cold, 15 to under 25 Comfortable, 25 to under 32 Warm, 32+ Hot.
- Weather codes outside the TZ table are `Other`.

## Automation
```powershell
powershell -ExecutionPolicy Bypass -File .\schedule_task.ps1
```
Log file: `logs/etl_log.txt`.

## Power BI
See `powerbi/BUILD.md`.
