"""Extract 7-day forecasts from Open-Meteo and append them to raw_weather_data."""
import json
import sys
import time
from datetime import datetime

import requests

import config
from logger import get_logger

log = get_logger("extract")

COLUMNS = ("city", "latitude", "longitude", "forecast_date", "temp_max", "temp_min", "precipitation",
           "windspeed_max", "weathercode", "loaded_at", "source_system", "raw_json")


def fetch_city(lat, lon, attempts=3):
    params = {"latitude": lat, "longitude": lon, "daily": ",".join(config.DAILY_VARS),
              "timezone": config.TIMEZONE, "forecast_days": config.FORECAST_DAYS}
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(config.API_URL, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as error:
            log.warning("API attempt %d/%d failed: %s", attempt, attempts, error)
            if attempt == attempts:
                raise
            time.sleep(2 * attempt)


def parse_daily(city, lat, lon, payload):
    """One row per day, values untouched. raw_json keeps the city's whole original response."""
    daily = payload.get("daily")
    if not daily or any(key not in daily for key in ["time", *config.DAILY_VARS]):
        raise ValueError(f"{city}: response has no complete 'daily' section")
    days = len(daily["time"])
    if days == 0 or any(len(daily[key]) != days for key in config.DAILY_VARS):
        raise ValueError(f"{city}: 'daily' lists are empty or of unequal length")
    original = json.dumps(payload, ensure_ascii=False)
    return [dict(zip(COLUMNS, (city, lat, lon, daily["time"][i],
                               *(daily[key][i] for key in config.DAILY_VARS),
                               None, config.SOURCE_SYSTEM, original)))
            for i in range(days)]


def run(offline=False):
    """Fetch every city first, then insert in one transaction, so a failed city loads nothing."""
    sample = json.loads(config.SAMPLE_FILE.read_text(encoding="utf-8")) if offline else None
    rows = []
    for city, lat, lon in config.CITIES:
        payload = sample[city] if offline else fetch_city(lat, lon)
        rows += parse_daily(city, lat, lon, payload)
        log.info("extracted %s%s", city, " (offline sample)" if offline else "")
    loaded_at = datetime.now().replace(microsecond=0)
    for row in rows:
        row["loaded_at"] = loaded_at
    conn = config.get_connection()
    try:
        with conn:  # commits on success, rolls back on error
            conn.cursor().executemany(
                f"INSERT INTO dbo.raw_weather_data ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",
                [[row[c] for c in COLUMNS] for row in rows])
    finally:
        conn.close()
    log.info("loaded %d rows into raw_weather_data", len(rows))
    return len(rows)


if __name__ == "__main__":
    try:
        config.init_db()
        run(offline="--offline" in sys.argv)
    except Exception:
        log.exception("extract failed")
        sys.exit(1)
