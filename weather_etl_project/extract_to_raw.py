"""Extract forecasts (and past actual weather) from Open-Meteo and append them to the raw tables."""
import json
import sys
import time
from datetime import timedelta

import requests

import config
from logger import get_logger

log = get_logger("extract")

VALUE_COLUMNS = ("temp_max", "temp_min", "precipitation", "windspeed_max", "weathercode")


def get(url, params, attempts=3):
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response
        except requests.RequestException as error:
            log.warning("API attempt %d/%d failed: %s", attempt, attempts, error)
            if attempt == attempts:
                raise
            limited = getattr(error.response, "status_code", None) == 429
            time.sleep(65 if limited else 2 * attempt)  # Open-Meteo limits calls per minute


def get_json(url, params):
    return get(url, params).json()


def query(lat, lon, **extra):
    return {"latitude": lat, "longitude": lon, "daily": ",".join(config.DAILY_VARS), "timezone": config.TIMEZONE, **extra}


def fetch_forecast(lat, lon):
    return get_json(config.API_URL, query(lat, lon, forecast_days=config.FORECAST_DAYS))


def fetch_actual(lat, lon, start=None, end=None):
    today = config.tashkent_now().date()
    return get_json(config.ARCHIVE_URL, query(lat, lon, start_date=start or today - timedelta(days=config.ACTUAL_DAYS),
                                              end_date=end or today - timedelta(days=1)))


def parse_daily(city, lat, lon, payload, date_column="forecast_date", source=config.SOURCE_SYSTEM):
    """One row per day, values untouched. raw_json keeps the city's whole original response."""
    daily = payload.get("daily")
    if not daily or any(key not in daily for key in ["time", *config.DAILY_VARS]):
        raise ValueError(f"{city}: response has no complete 'daily' section")
    days = len(daily["time"])
    if days == 0 or any(len(daily[key]) != days for key in config.DAILY_VARS):
        raise ValueError(f"{city}: 'daily' lists are empty or of unequal length")
    columns = ("city", "latitude", "longitude", date_column, *VALUE_COLUMNS, "source_system", "raw_json")
    original = json.dumps(payload, ensure_ascii=False)
    return [dict(zip(columns, (city, lat, lon, daily["time"][i], *(daily[key][i] for key in config.DAILY_VARS),
                               source, original)))
            for i in range(days)]


def load(table, fetch, sample_file, date_column, source, offline, run_id):
    """Fetch every city first, then insert in one transaction, so a failed city loads nothing."""
    sample = json.loads(sample_file.read_text(encoding="utf-8")) if offline else None
    rows = []
    for city, lat, lon in config.CITIES:
        payload = sample[city] if offline else fetch(lat, lon)
        rows += parse_daily(city, lat, lon, payload, date_column, source)
        log.info("extracted %s for %s%s", city, table, " (offline sample)" if offline else "")
    loaded_at = config.tashkent_now()
    for row in rows:
        row.update(loaded_at=loaded_at, run_id=run_id)
    columns = list(rows[0])
    conn = config.get_connection()
    try:
        with conn:  # commits on success, rolls back on error
            conn.cursor().executemany(
                f"INSERT INTO dbo.{table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                [[row[c] for c in columns] for row in rows])
    finally:
        conn.close()
    log.info("loaded %d rows into %s", len(rows), table)
    return len(rows)


def run(offline=False, run_id=None):
    return load("raw_weather_data", fetch_forecast, config.SAMPLE_FILE, "forecast_date",
                config.SOURCE_SYSTEM, offline, run_id)


def run_actuals(offline=False, run_id=None):
    return load("raw_actual_weather", fetch_actual, config.SAMPLE_ACTUAL_FILE, "weather_date",
                config.ACTUAL_SOURCE, offline, run_id)


if __name__ == "__main__":
    try:
        config.init_db()
        run(offline="--offline" in sys.argv)
        run_actuals(offline="--offline" in sys.argv)
    except Exception:
        log.exception("extract failed")
        sys.exit(1)
