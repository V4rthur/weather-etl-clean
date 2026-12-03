# Weather ETL: short design (approved 2026-12-04)

**Intent:** a working reference solution for "Weather ETL TZ.docx". The TZ is the spec. Upgrades come later.

**Goals:** everything in the TZ: extract, raw table, pandas transform, clean table, KPI verification (CSV, exit code 1), Power BI, daily 09:00 run, the TZ's folder structure.
**Non-goals:** extras from the roadmaps (run_id, dim_city, alerts, history backfill).

**Approaches:** SQL Server (picked: installed, native in Power BI) vs SQLite (no setup, but Power BI needs a third-party ODBC driver).

**Decisions**
- Folder `weather_etl_project/`, plus `tests.py`. SQL Server on `.` with Windows auth, database `WeatherETL`.
- Raw appends on every run; clean holds the latest load per (city, forecast_date).
- API: `timezone=Asia/Tashkent`, `forecast_days=7`.
- "Latest max temp" = last forecast date.
- Comfort ranges half-open: <0, [0,15), [15,25), [25,32), >=32. Unknown weather codes -> `Other`.
- KPI "expected" = SQL on raw; "computed" = clean table.
- Power BI: DAX measures and build steps; `.pbix` assembled by hand (or together).
- Scheduler: a setup script; registering the task needs the user's OK.
