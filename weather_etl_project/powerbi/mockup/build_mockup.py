"""Throwaway design mockup of the dashboard redesign: real data in, one self-contained HTML file out."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import config  # noqa: E402
import extract_to_raw as ex  # noqa: E402
from transform_to_clean import weather_category  # noqa: E402


def clean_rows():
    conn = config.get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT city, forecast_date, temp_max, temp_min, temp_avg, precipitation, windspeed_max,"
                       " weather_category, comfort_level, loaded_at FROM dbo.clean_weather_data"
                       " WHERE forecast_date >= ? ORDER BY city, forecast_date", config.tashkent_now().date())
        names = [c[0] for c in cursor.description]
        return [dict(zip(names, (str(v) if hasattr(v, "year") else v for v in row))) for row in cursor.fetchall()]
    finally:
        conn.close()


def extras(lat, lon):
    """Fields the pipeline does not collect yet."""
    p = ex.get_json(config.API_URL, {
        "latitude": lat, "longitude": lon, "timezone": config.TIMEZONE, "forecast_days": 7,
        "current": "temperature_2m,relative_humidity_2m,surface_pressure,apparent_temperature,weathercode",
        "hourly": "temperature_2m,weathercode,precipitation_probability",
        "daily": "uv_index_max,sunrise,sunset,precipitation_probability_max"})
    now = p["current"]["time"][:13]
    start = next(i for i, t in enumerate(p["hourly"]["time"]) if t[:13] >= now)
    hours = [{"time": p["hourly"]["time"][i][11:16], "temp": p["hourly"]["temperature_2m"][i],
              "category": weather_category(p["hourly"]["weathercode"][i]),
              "rain": p["hourly"]["precipitation_probability"][i]} for i in range(start, start + 24, 2)]
    d = p["daily"]
    return {"current": p["current"], "hours": hours, "uv": d["uv_index_max"][0], "sunrise": d["sunrise"][0][11:],
            "sunset": d["sunset"][0][11:], "chance": d["precipitation_probability_max"]}


rows = clean_rows()
assert rows, "no forecast rows from today onwards: run run_pipeline.py first"
cities = [{"name": name, "lat": lat, "lon": lon, "days": [r for r in rows if r["city"] == name],
           "extra": extras(lat, lon)} for name, lat, lon in config.CITIES]
assert all(c["days"] for c in cities)
data = json.dumps(cities).replace("</", "<\\/")
html = (HERE / "template.html").read_text(encoding="utf-8").replace("/*DATA*/[]", data)
(HERE / "forecast_mockup.html").write_text(html, encoding="utf-8")
print("wrote forecast_mockup.html:", len(rows), "forecast rows,", rows[-1]["loaded_at"], "load")
