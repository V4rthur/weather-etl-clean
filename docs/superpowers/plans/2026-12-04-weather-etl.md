# Weather ETL Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (or subagent-driven-development) task by task.

**Goal:** Build the project in "Weather ETL TZ.docx" end to end.

**Architecture:** Open-Meteo -> `raw_weather_data` (append) -> pandas -> `clean_weather_data` (upsert) -> two-path KPI check -> Power BI. `run_pipeline.py` chains it; Task Scheduler runs it.

**Tech Stack:** Python 3.14, requests, pandas, pyodbc, SQL Server 2022 (`.`, Windows auth, ODBC Driver 17), Power BI Desktop.

**Spec:** `docs/superpowers/specs/2026-12-04-weather-etl-design.md` and the TZ docx.

## Global Constraints
- All files under `weather_etl_project/`, TZ section 8 names. Table and column names exactly as TZ section 5.
- Database `WeatherETL`. `timezone=Asia/Tashkent`, `forecast_days=7`, `source_system='OPEN_METEO_JSON'`.
- Daily vars: `temperature_2m_max, temperature_2m_min, precipitation_sum, windspeed_10m_max, weathercode`.
- Comfort: <0 Very Cold, [0,15) Cold, [15,25) Comfortable, [25,32) Warm, >=32 Hot.
- Category: 0 Clear; 1-3 Partly Cloudy; 45,48 Fog; 51-67 Rain; 71-77 Snow; 80-99 Showers/Thunderstorm; else Other.
- `is_hot_day = temp_max >= 30`; `is_rainy = precipitation > 0`. Any FAIL or error -> exit code 1.
- Tests: stdlib `unittest` in `tests.py`. No git commits unless the user asks.

## Review Focus
- API down or returns no `daily`: nothing is written, error logged, exit 1.
- One of six cities fails: no partial raw load.
- Null value in an API day: raw keeps it, clean skips the row with a warning, KPI expected applies the same rule.
- Second run the same day: raw grows, clean has no duplicates, KPIs still PASS.
- Empty tables: KPI check FAILs, not a vacuous PASS.

## Task 1: Foundation
**Files:** `config.py`, `logger.py`, `requirements.txt`, `sql/create_raw_table.sql`, `sql/create_clean_table.sql`
**Produces:** `config.get_connection(database=config.DATABASE, autocommit=False)`, `config.CITIES: list[tuple[str, float, float]]`, `config.init_db()` (creates database and tables, idempotent), `logger.get_logger(name) -> logging.Logger` (file `logs/etl_log.txt` + console).
- [ ] Write files. Clean table: `UNIQUE (city, forecast_date)`.
- [ ] Verify: `python -c "import config; config.init_db(); config.init_db()"` exits 0.

## Task 2: Extract and load raw
**Files:** `extract_to_raw.py`, `data/sample_weather.json` (real API response, `{city: payload}`), `tests.py`
**Produces:** `fetch_city(lat, lon) -> dict` (timeout 30, 3 attempts, `raise_for_status`, requires `daily`), `parse_daily(city, lat, lon, payload) -> list[dict]` (one per day, `raw_json` = that day's original values), `run(offline=False) -> int` (fetch all cities, then insert in one transaction, one `loaded_at`).
- [ ] Tests: `test_parse_daily_gives_one_row_per_day` (7 rows, null stays None); `test_missing_daily_raises` (`ValueError`).
- [ ] Implement; `python tests.py` OK; `python extract_to_raw.py` loads 42 rows.

## Task 3: Transform and load clean
**Files:** `transform_to_clean.py`, `tests.py`
**Produces:** `weather_category(code) -> str`, `comfort_level(avg) -> str`, `transform(df) -> DataFrame` (latest `loaded_at`, then `raw_id`, per key; drop null rows with warning), `run() -> int` (update-or-insert in one transaction).
- [ ] Tests: `test_comfort_boundaries` (-0.1, 0, 15, 25, 32 -> Very Cold, Cold, Comfortable, Warm, Hot); `test_categories` (0, 3, 48, 67, 77, 99, 4 -> per constraints); `test_transform_keeps_latest_and_drops_nulls`; `test_flags` (30.0 hot, 29.9 not; 0.0 not rainy, 0.1 rainy).
- [ ] Implement; run twice; clean has no duplicate keys.

## Task 4: KPI verification and pipeline
**Files:** `sql/kpi_queries.sql` (queries tagged `-- name: <key>`, over latest-per-key raw rows), `kpi_verification.py`, `run_pipeline.py`, `tests.py`
**Produces:** `compare(name, computed, expected) -> dict` (floats within 0.005; None or empty -> FAIL), `run() -> bool` (7 KPIs plus integrity checks: formulas, flags, nulls, duplicates, raw/clean row count; prints table, writes `kpi_results.csv`), `run_pipeline.py [--offline]` exit 0/1.
- [ ] Tests: `test_compare_tolerance`, `test_compare_none_fails`.
- [ ] Implement; `python run_pipeline.py` exit 0, all PASS.
- [ ] Corrupt one clean row with SQL; `python kpi_verification.py` exit 1; rerun pipeline restores PASS.

## Task 5: Delivery
**Files:** `README.md` (purpose, tech, flow, setup, assumptions), `powerbi/measures.dax` (7 measures), `powerbi/BUILD.md` (connect, visuals of TZ section 10), `schedule_task.ps1` (daily 09:00, start when available)
- [ ] Write; check each DAX measure value against `kpi_results.csv` with equivalent SQL.
- [ ] Ask the user before registering the task. Then build the `.pbix` and take scheduler screenshot (user or computer use).
