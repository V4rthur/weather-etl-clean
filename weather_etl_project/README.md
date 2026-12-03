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

- A forecast can be scored only after its date has passed, so accuracy starts empty and fills day by day.
- "Actual" values are weather-model reanalysis, not weather station readings.
- If a day has several runs, the last one counts as that day's forecast. `days_ahead` 0 is a same-day forecast.
- `days_ahead` goes up to 6 (7 forecast days).
- Actuals are fetched after the KPI check, so an archive outage cannot block the forecast; the run is logged as ERROR.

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
Results go to `kpi_results.csv`. Any FAIL or error gives exit code 1.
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
