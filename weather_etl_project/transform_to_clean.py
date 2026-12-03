"""Read raw_weather_data with pandas, clean it, and rebuild clean_weather_data."""
import sys

import pandas as pd

import config
from logger import get_logger

log = get_logger("transform")

NUMERIC = ["temp_max", "temp_min", "precipitation", "windspeed_max", "weathercode"]
CLEAN_COLUMNS = ["city", "forecast_date", "temp_max", "temp_min", "temp_avg", "temp_range", "precipitation",
                 "windspeed_max", "weather_category", "comfort_level", "is_rainy", "is_hot_day", "loaded_at"]


def weather_category(code):
    if code == 0:
        return "Clear"
    if code in (1, 2, 3):
        return "Partly Cloudy"
    if code in (45, 48):
        return "Fog"
    if 51 <= code <= 67:
        return "Rain"
    if 71 <= code <= 77:
        return "Snow"
    if 80 <= code <= 99:
        return "Showers/Thunderstorm"
    return "Other"


def comfort_level(temp_avg):
    if temp_avg < 0:
        return "Very Cold"
    if temp_avg < 15:
        return "Cold"
    if temp_avg < 25:
        return "Comfortable"
    if temp_avg < 32:
        return "Warm"
    return "Hot"


def transform(raw):
    # Latest load wins per (city, date). Nulls are dropped afterwards, so an old value never replaces a newer null.
    df = raw.sort_values(["loaded_at", "raw_id"]).drop_duplicates(["city", "forecast_date"], keep="last").copy()
    df[NUMERIC] = df[NUMERIC].apply(pd.to_numeric, errors="coerce")
    df["forecast_date"] = pd.to_datetime(df["forecast_date"], format="%Y-%m-%d", errors="coerce").dt.date
    bad = df[["city", "forecast_date", *NUMERIC]].isna().any(axis=1)
    for row in df[bad].itertuples():
        log.warning("skipping %s %s: null or invalid value (raw_id %s)", row.city, row.forecast_date, row.raw_id)
    df = df[~bad].copy()
    df["weathercode"] = df["weathercode"].astype(int)
    df["temp_avg"] = (df["temp_max"] + df["temp_min"]) / 2
    df["temp_range"] = df["temp_max"] - df["temp_min"]
    df["weather_category"] = df["weathercode"].map(weather_category)
    df["comfort_level"] = df["temp_avg"].map(comfort_level)
    df["is_hot_day"] = (df["temp_max"] >= 30).astype(int)
    df["is_rainy"] = (df["precipitation"] > 0).astype(int)
    return df[CLEAN_COLUMNS].sort_values(["city", "forecast_date"]).reset_index(drop=True)


def read_table(conn, table):
    cursor = conn.execute(f"SELECT * FROM dbo.{table}")
    names = [column[0] for column in cursor.description]
    return pd.DataFrame.from_records([tuple(row) for row in cursor.fetchall()], columns=names)


def run():
    conn = config.get_connection()
    try:
        raw = read_table(conn, "raw_weather_data")
        if raw.empty:
            raise RuntimeError("raw_weather_data is empty, run extract_to_raw.py first")
        clean = transform(raw)
        if clean.empty:
            raise RuntimeError("no valid rows after cleaning, clean table left unchanged")
        # shortcut: full rebuild from all raw history in one transaction; switch to MERGE if raw reaches millions of rows
        with conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM dbo.clean_weather_data")
            cursor.executemany(
                f"INSERT INTO dbo.clean_weather_data ({', '.join(CLEAN_COLUMNS)}) "
                f"VALUES ({', '.join('?' * len(CLEAN_COLUMNS))})",
                clean.astype(object).values.tolist())
    finally:
        conn.close()
    log.info("raw %d rows -> clean %d rows", len(raw), len(clean))
    return len(clean)


if __name__ == "__main__":
    try:
        config.init_db()
        run()
    except Exception:
        log.exception("transform failed")
        sys.exit(1)
