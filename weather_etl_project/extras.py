"""Load current conditions, the hourly forecast, UV, sunrise and sunset for the Overview page."""
import json
import sys
from datetime import date, datetime

import config
import extract_to_raw as ex
from logger import get_logger
from transform_to_clean import weather_category

log = get_logger("extras")

CURRENT = ["temperature_2m", "apparent_temperature", "relative_humidity_2m", "surface_pressure", "weathercode"]
HOURLY = ["temperature_2m", "precipitation_probability", "weathercode"]
DAILY = ["uv_index_max", "sunrise", "sunset", "precipitation_probability_max"]
TABLES = ("current_weather", "hourly_forecast", "daily_extra")


def fetch(lat, lon):
    return ex.get_json(config.API_URL, {
        "latitude": lat, "longitude": lon, "timezone": config.TIMEZONE, "forecast_days": config.FORECAST_DAYS,
        "current": ",".join(CURRENT), "hourly": ",".join(HOURLY), "daily": ",".join(DAILY)})


def parse(city, payload):
    """Rows for the three snapshot tables. Raises if a section or a list is missing."""
    try:
        current, hourly, daily = payload["current"], payload["hourly"], payload["daily"]
        now = (city, datetime.fromisoformat(current["time"]), current["temperature_2m"],
               current["apparent_temperature"], current["relative_humidity_2m"], current["surface_pressure"],
               weather_category(current["weathercode"]))
        hours = [(city, datetime.fromisoformat(t), temp, rain, weather_category(code))
                 for t, temp, rain, code in zip(hourly["time"], *(hourly[k] for k in HOURLY), strict=True)]
        days = [(city, date.fromisoformat(t), uv, rise and datetime.fromisoformat(rise),
                 fall and datetime.fromisoformat(fall), rain)
                for t, uv, rise, fall, rain in zip(daily["time"], *(daily[k] for k in DAILY), strict=True)]
    except (KeyError, TypeError) as error:
        raise ValueError(f"{city}: incomplete response ({error!r})") from error
    if not hours or not days:
        raise ValueError(f"{city}: response has no hours or days")
    return {"current_weather": [now], "hourly_forecast": hours, "daily_extra": days}


def store(cursor, responses, rows):
    """Append the raw answers and replace the snapshot tables. The caller owns the transaction."""
    cursor.executemany("INSERT INTO dbo.raw_extra_response (city, loaded_at, raw_json, run_id) VALUES (?, ?, ?, ?)",
                       responses)
    for table in TABLES:
        cursor.execute(f"DELETE FROM dbo.{table}")
        cursor.executemany(f"INSERT INTO dbo.{table} VALUES ({', '.join('?' * len(rows[table][0]))})", rows[table])


def run(run_id=None):
    """Fetch every city first, so a failed city changes nothing."""
    responses, rows = [], {table: [] for table in TABLES}
    for city, lat, lon in config.CITIES:
        payload = fetch(lat, lon)
        for table, new in parse(city, payload).items():
            rows[table] += new
        responses.append((city, config.tashkent_now(), json.dumps(payload), run_id))
    conn = config.get_connection()
    try:
        with conn:
            store(conn.cursor(), responses, rows)
    finally:
        conn.close()
    log.info("loaded extra data: %d hours, %d days", len(rows["hourly_forecast"]), len(rows["daily_extra"]))


if __name__ == "__main__":
    try:
        config.init_db()
        run()
    except Exception:
        log.exception("extra data load failed")
        sys.exit(1)
