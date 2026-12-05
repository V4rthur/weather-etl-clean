"""Throwaway page mockups: put real clean rows into <page>.template.html and write <page>_mockup.html."""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import config  # noqa: E402

CLEAN = ("SELECT city, forecast_date, temp_max, temp_min, temp_avg, precipitation, weather_category,"
         " comfort_level, loaded_at FROM dbo.clean_weather_data ORDER BY city, forecast_date")
# sums and counts, so the page can average any filter selection correctly
MODELS = ("SELECT city, model, days_ahead, CONVERT(CHAR(7), forecast_date, 126) AS month,"
          " SUM(ABS(error_temp_max)) AS amax, SUM(ABS(error_temp_min)) AS amin, SUM(error_temp_max) AS emax,"
          " SUM(rain_hit) AS rain, COUNT(*) AS n FROM dbo.fact_model_accuracy WHERE in_common_sample = 1"
          " GROUP BY city, model, days_ahead, CONVERT(CHAR(7), forecast_date, 126)")

RUNS = "SELECT * FROM dbo.etl_run ORDER BY run_id"

page = sys.argv[1]
conn = config.get_connection()
try:
    cursor = conn.cursor()
    cursor.execute(MODELS if page.startswith("models") else RUNS if page.startswith("health") else CLEAN)
    names = [c[0] for c in cursor.description]
    rows = [dict(zip(names, (str(v) if hasattr(v, "year") else v for v in row))) for row in cursor.fetchall()]
finally:
    conn.close()
assert rows, "no clean rows: run run_pipeline.py first"
data = json.dumps(rows).replace("</", "<\\/")
html = (HERE / f"{page}.template.html").read_text(encoding="utf-8").replace("/*DATA*/[]", data)
if "/*CHECKS*/[]" in html:  # the latest run's KPI checks, as the pipeline wrote them
    with open(HERE.parents[1] / "kpi_results.csv", encoding="utf-8-sig", newline="") as f:
        html = html.replace("/*CHECKS*/[]", json.dumps(list(csv.DictReader(f))).replace("</", "<\\/"))
(HERE / f"{page}_mockup.html").write_text(html, encoding="utf-8")
print(f"wrote {page}_mockup.html with {len(rows)} rows")
