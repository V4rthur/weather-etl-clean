# Weather ETL pipeline

Collects 7-day weather forecasts for six cities in Uzbekistan from the Open-Meteo API, stores them raw in SQL Server,
cleans them with pandas, verifies the KPIs and feeds a Power BI report.

**Tech:** Python, requests, pandas, pyodbc, SQL Server, Power BI, Windows Task Scheduler.

```
Open-Meteo API -> raw_weather_data -> pandas -> clean_weather_data -> KPI check -> Power BI
 extract_to_raw.py                  transform_to_clean.py          kpi_verification.py
                         run_pipeline.py runs all of it
```

```powershell
pip install -r requirements.txt
```

```powershell
python run_pipeline.py
```

Setup, configuration, data model, scheduling and the dashboard are described in the
[main README](../README.md).
