# Overview page redesign (short design, approved 2026-12-04 from the mockup, "with extra data")

**Intent:** a dashboard that looks like the user's four reference designs, built in Power BI, with SVG cards where
native visuals fall short. Mockup: `weather_etl_project/powerbi/mockup/forecast_mockup.html`.

**Approaches considered:** (a) Power BI with SVG measures, chosen: keeps the TZ deliverable; (b) a separate web page:
closest look, but not the Power BI report the TZ asks for; (c) a third-party HTML visual: extra dependency.

**Goals:** dark one-screen Overview: city picker, large selected-city header with hourly strip, metric tiles,
seven days, map, chart with measure switch, city range comparison, the 7 TZ KPIs.
**Non-goals:** profile photo, subscribe banner, other buttons that do nothing in a report.
**Constraint:** the existing TZ Forecast page keeps all its required visuals; Overview is added in front of it.

**Data:** `extras.py` loads current conditions, hourly forecast, UV, sunrise and sunset from Open-Meteo into
`raw_extra_response` (append) and `current_weather`, `hourly_forecast`, `daily_extra` (replaced each run). It runs
after the forecast and KPI stages, so it cannot block them; skipped with `--offline`.

**Left to the builder:** which native visual carries each SVG, depending on what Power BI renders.
