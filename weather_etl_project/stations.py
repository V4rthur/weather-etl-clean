"""Daily airport temperatures from METAR reports (Iowa Environmental Mesonet): the observed truth for accuracy.

Usage: python stations.py [--days 365]
"""
import argparse
import io
import sys
import time
from datetime import timedelta

import pandas as pd

import config
import extract_to_raw as ex
from logger import get_logger

log = get_logger("stations")


def fetch(station, start, end):
    after = end + timedelta(days=1)  # the service treats the second date as exclusive
    return ex.get(config.STATION_URL, {
        "station": station, "data": "tmpc", "tz": config.TIMEZONE, "format": "onlycomma", "report_type": [3, 4],
        "year1": start.year, "month1": start.month, "day1": start.day,
        "year2": after.year, "month2": after.month, "day2": after.day}).text


def daily_from_csv(city, station, text):
    """Daily max and min of the reports; a day counts only if reports cover at least MIN_HOURS different hours."""
    if not text.startswith("station,valid"):
        raise ValueError(f"{city} {station}: answer is not the expected CSV: {text[:80]!r}")
    reports = pd.read_csv(io.StringIO(text), na_values="M").dropna(subset=["tmpc"])
    times = pd.to_datetime(reports["valid"], format="%Y-%m-%d %H:%M")
    reports = reports.assign(obs_date=times.dt.date, hour=times.dt.hour)
    daily = reports.groupby("obs_date").agg(temp_max=("tmpc", "max"), temp_min=("tmpc", "min"),
                                            hours=("hour", "nunique")).reset_index()
    daily = daily[daily["hours"] >= config.MIN_HOURS].assign(city=city, station=station)
    return daily[["city", "station", "obs_date", "temp_max", "temp_min", "hours"]].reset_index(drop=True)


def run(days=config.ACTUAL_DAYS, run_id=None):
    """Fetch all stations, then replace those dates in one transaction. Returns station-days written."""
    end = config.tashkent_now().date() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    responses, frames = [], []
    for city, station in config.STATIONS.items():
        text = fetch(station, start, end)
        daily = daily_from_csv(city, station, text)
        daily = daily[daily["obs_date"].between(start, end)]
        if daily.empty:
            log.warning("%s %s: no complete station day in %s..%s", city, station, start, end)
        frames.append(daily)
        responses.append((city, station, start, end, config.tashkent_now(), config.STATION_SOURCE, text, run_id))
        log.info("station %s %s: %d complete days", station, city, len(daily))
        time.sleep(1)  # free public service
    daily = pd.concat(frames, ignore_index=True)
    if daily.empty:
        raise RuntimeError("no station returned a complete day")
    conn = config.get_connection()
    try:
        with conn:
            cursor = conn.cursor()
            cursor.executemany("INSERT INTO dbo.raw_station_response (city, station, start_date, end_date, loaded_at,"
                               " source_system, raw_text, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", responses)
            cursor.executemany("DELETE FROM dbo.station_daily WHERE city = ? AND obs_date = ?",
                               daily[["city", "obs_date"]].values.tolist())
            cursor.executemany(f"INSERT INTO dbo.station_daily ({', '.join(daily.columns)}) VALUES (?, ?, ?, ?, ?, ?)",
                               daily.astype(object).values.tolist())
    finally:
        conn.close()
    log.info("wrote %d station days", len(daily))
    return len(daily)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=365)
    try:
        config.init_db()
        run(parser.parse_args().days)
    except Exception:
        log.exception("station load failed")
        sys.exit(1)
