"""Settings and database access. Override server/database with WEATHER_SQL_SERVER / WEATHER_SQL_DB."""
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyodbc

BASE_DIR = Path(__file__).resolve().parent
SQL_DIR = BASE_DIR / "sql"
LOG_FILE = BASE_DIR / "logs" / "etl_log.txt"
SAMPLE_FILE = BASE_DIR / "data" / "sample_weather.json"
SAMPLE_ACTUAL_FILE = BASE_DIR / "data" / "sample_actual.json"
KPI_CSV = BASE_DIR / "kpi_results.csv"

SERVER = os.getenv("WEATHER_SQL_SERVER", ".")
DATABASE = os.getenv("WEATHER_SQL_DB", "WeatherETL")
DRIVER = "ODBC Driver 17 for SQL Server"

API_URL = "https://api.open-meteo.com/v1/forecast"
DAILY_VARS = ["temperature_2m_max", "temperature_2m_min", "precipitation_sum",
              "windspeed_10m_max", "weathercode"]
TIMEZONE = "Asia/Tashkent"
FORECAST_DAYS = 7
SOURCE_SYSTEM = "OPEN_METEO_JSON"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
ACTUAL_SOURCE = "OPEN_METEO_ARCHIVE"
ACTUAL_DAYS = 14  # completed days re-fetched each run, so late corrections and missed runs are covered
PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
MODEL_SOURCE = "OPEN_METEO_PREVIOUS_RUNS"
MODELS = ["ecmwf_ifs025", "gfs_seamless", "icon_seamless"]  # sql/models.sql expects 3
LEADS = range(1, 8)  # days ahead
STATION_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
STATION_SOURCE = "IEM_METAR"
STATIONS = {"Tashkent": "UZTT", "Samarkand": "UZSS", "Bukhara": "UZSB",  # airport nearest each city
            "Namangan": "UZFN", "Andijan": "UZFA", "Nukus": "UZNN"}
MIN_HOURS = 22  # hours of the day that need a report before its max/min are trusted


def tashkent_now():
    """Naive Tashkent time (UTC+5, no daylight saving), whatever the machine's clock zone is."""
    return datetime.now(timezone(timedelta(hours=5))).replace(tzinfo=None, microsecond=0)


CITIES = [  # name, latitude, longitude
    ("Tashkent", 41.2995, 69.2401),
    ("Samarkand", 39.6542, 66.9597),
    ("Bukhara", 39.7747, 64.4286),
    ("Namangan", 40.9983, 71.6726),
    ("Andijan", 40.7821, 72.3442),
    ("Nukus", 42.4531, 59.6103),
]


def get_connection(database=DATABASE, autocommit=False):
    return pyodbc.connect(
        f"DRIVER={{{DRIVER}}};SERVER={SERVER};DATABASE={database};Trusted_Connection=yes;",
        autocommit=autocommit,
    )


def init_db():
    """Create the database and both tables if they are missing."""
    conn = get_connection("master", autocommit=True)
    try:
        conn.execute(
            "IF DB_ID(?) IS NULL BEGIN DECLARE @s nvarchar(300) = N'CREATE DATABASE ' + QUOTENAME(?); EXEC(@s) END",
            DATABASE, DATABASE,
        )
    finally:
        conn.close()
    conn = get_connection(autocommit=True)
    try:
        for name in ("create_raw_table.sql", "create_clean_table.sql", "upgrade.sql", "models.sql", "extras.sql"):
            conn.execute((SQL_DIR / name).read_text(encoding="utf-8"))
    finally:
        conn.close()
