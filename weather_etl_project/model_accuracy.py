"""Backfill what several weather models forecast 1-7 days ahead, plus the matching actual and station weather.

Usage: python model_accuracy.py [--days 365]
"""
import argparse
import json
import sys
from datetime import timedelta
from functools import partial

import pandas as pd

import config
import extract_to_raw as ex
import stations
from logger import get_logger

log = get_logger("models")

CHUNK_DAYS = 90
VALUES = ["temp_max", "temp_min", "precipitation"]


def hourly_variables():
    return [f"{name}_previous_day{lead}" for name in ("temperature_2m", "precipitation") for lead in config.LEADS]


def fetch_hourly(lat, lon, start, end):
    return ex.get_json(config.PREVIOUS_RUNS_URL, {
        "latitude": lat, "longitude": lon, "timezone": config.TIMEZONE, "models": ",".join(config.MODELS),
        "hourly": ",".join(hourly_variables()), "start_date": start, "end_date": end})


def daily_from_hourly(city, payload):
    """Daily max, min and rain sum per model and lead. A day is kept only if all 24 hours of both variables exist."""
    hourly = payload.get("hourly")
    keys = [f"{variable}_{model}" for model in config.MODELS for variable in hourly_variables()]
    if not hourly or any(key not in hourly for key in ["time", *keys]):
        raise ValueError(f"{city}: response has no complete 'hourly' section")
    day = pd.to_datetime(pd.Series(hourly["time"])).dt.date
    frames = []
    for model in config.MODELS:
        for lead in config.LEADS:
            values = pd.DataFrame({
                "day": day,
                "temp": pd.to_numeric(pd.Series(hourly[f"temperature_2m_previous_day{lead}_{model}"]), errors="coerce"),
                "rain": pd.to_numeric(pd.Series(hourly[f"precipitation_previous_day{lead}_{model}"]), errors="coerce")})
            daily = values.groupby("day").agg(temp_max=("temp", "max"), temp_min=("temp", "min"),
                                              precipitation=("rain", "sum"), temps=("temp", "count"),
                                              rains=("rain", "count"))
            daily = daily[(daily["temps"] == 24) & (daily["rains"] == 24)]
            frames.append(daily[VALUES].reset_index().assign(city=city, model=model, days_ahead=lead))
    out = pd.concat(frames, ignore_index=True).rename(columns={"day": "forecast_date"})
    out["precipitation"] = out["precipitation"].round(2)
    return out[["city", "model", "forecast_date", "days_ahead", *VALUES]]


def chunks(days):
    """Date ranges covering the last `days` completed days."""
    end = config.tashkent_now().date() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    while start <= end:
        stop = min(start + timedelta(days=CHUNK_DAYS - 1), end)
        yield start, stop
        start = stop + timedelta(days=1)


def run(days=config.ACTUAL_DAYS, run_id=None):
    """Fetch everything first, then replace those dates in one transaction. Returns daily forecast rows written."""
    responses, frames = [], []
    for start, end in chunks(days):
        for city, lat, lon in config.CITIES:
            payload = fetch_hourly(lat, lon, start, end)
            frames.append(daily_from_hourly(city, payload))
            responses.append((city, start, end, config.tashkent_now(), config.MODEL_SOURCE,
                              json.dumps(payload), run_id))
            log.info("model forecasts %s %s..%s", city, start, end)
    daily = pd.concat(frames, ignore_index=True)
    if daily.empty:
        raise RuntimeError("model API returned no complete days")
    conn = config.get_connection()
    try:
        with conn:
            cursor = conn.cursor()
            cursor.executemany("INSERT INTO dbo.raw_model_response (city, start_date, end_date, loaded_at,"
                               " source_system, raw_json, run_id) VALUES (?, ?, ?, ?, ?, ?, ?)", responses)
            cursor.executemany("DELETE FROM dbo.model_forecast_daily WHERE city = ? AND forecast_date BETWEEN ? AND ?",
                               [r[:3] for r in responses])
            cursor.fast_executemany = True
            cursor.executemany(f"INSERT INTO dbo.model_forecast_daily ({', '.join(daily.columns)})"
                               " VALUES (?, ?, ?, ?, ?, ?, ?)", daily.astype(object).values.tolist())
    finally:
        conn.close()
    log.info("wrote %d daily model forecasts", len(daily))
    return len(daily)


def backfill(days):
    for start, end in chunks(days):
        ex.load("raw_actual_weather", partial(ex.fetch_actual, start=start, end=end), None, "weather_date",
                config.ACTUAL_SOURCE, False, None)
    stations.run(days)
    return run(days)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=365)
    try:
        config.init_db()
        backfill(parser.parse_args().days)
    except Exception:
        log.exception("model backfill failed")
        sys.exit(1)
