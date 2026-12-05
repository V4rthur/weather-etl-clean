"""Telegram message after a pipeline run. Off unless WEATHER_TELEGRAM_TOKEN and WEATHER_TELEGRAM_CHAT are set.

Usage: python notify.py   (sends a test message)
"""
import html
import os
import sys

import requests

import config
from logger import get_logger

log = get_logger("notify")

TODAY = """SELECT c.city, w.temperature, c.temp_min, c.temp_max, c.weather_category, e.rain_probability, c.windspeed_max
FROM dbo.clean_weather_data c
LEFT JOIN dbo.current_weather w ON w.city = c.city
LEFT JOIN dbo.daily_extra e ON e.city = c.city AND e.forecast_date = c.forecast_date
WHERE c.forecast_date = ?"""

ICONS = {"Clear": "☀️", "Partly Cloudy": "⛅", "Fog": "🌫️", "Rain": "🌧️", "Snow": "❄️",
         "Showers/Thunderstorm": "⛈️", "Other": "🌡️"}


def format_weather(day, rows):
    """Summary header and one quoted card per city, in Telegram HTML."""
    if not rows:
        return "No forecast for today."
    order = [name for name, *_ in config.CITIES]
    rows = sorted(rows, key=lambda r: order.index(r[0]) if r[0] in order else len(order))
    cards = []
    for city, now, low, high, category, rain, wind in rows:
        label = "Showers, storms" if category == "Showers/Thunderstorm" else category
        # round() never prints -0
        temps = f"Low {round(low)}°  ·  High {round(high)}°"
        if now is not None:
            temps = f"Now <b>{round(now)}°</b>  ·  {temps}"
        other = f"Wind {round(wind)} km/h"
        if rain is not None:
            other = f"Precipitation {rain:.0f}%  ·  {other}"
        cards.append(f"<blockquote>{ICONS.get(category, ICONS['Other'])} <b>{html.escape(city.upper())}</b>"
                     f" · {label}\n{temps}\n{other}</blockquote>")
    warm = max(rows, key=lambda r: r[3])
    cold = min(rows, key=lambda r: r[2])
    wet = sum(1 for r in rows if r[5] is not None and r[5] >= 50)
    head = (f"<b>WEATHER · {day:%A}, {day.day} {day:%B}</b>\n\n"
            f"Precipitation likely in <b>{wet} of {len(rows)}</b> cities\n"
            f"Warmest: {html.escape(warm[0])}, high {round(warm[3])}°\n"
            f"Coldest: {html.escape(cold[0])}, low {round(cold[2])}°")
    return "\n".join([head, *cards])


def today_weather():
    day = config.tashkent_now().date()
    conn = config.get_connection()
    try:
        return format_weather(day, conn.execute(TODAY, day).fetchall())
    finally:
        conn.close()


def run_report(run_id, passed):
    """Message for a successful run. A broken summary must not hide that the run passed."""
    try:
        weather = today_weather()
    except Exception:
        log.exception("could not build the weather summary")
        weather = "Weather summary unavailable, see logs/etl_log.txt."
    return (f"{weather}\n✅ <b>Data verified:</b> {passed} of {passed} checks passed\n"
            f"<i>Run {run_id} · {config.tashkent_now():%d.%m at %H:%M}, Tashkent time</i>")


def failure_report(run_id, status, reason):
    # cut before escaping, so no HTML entity or tag is ever split
    return (f"🔴 <b>Weather ETL failed</b>\nRun {run_id or '(not logged)'} · {status}\n\n"
            f"{html.escape(reason[:1000])}\n\n<i>Details: logs/etl_log.txt</i>")


def send(text):
    """Send Telegram HTML. True if accepted. Never raises: a message must not change how a run ends."""
    token, chat = os.getenv("WEATHER_TELEGRAM_TOKEN"), os.getenv("WEATHER_TELEGRAM_CHAT")
    if not (token and chat):
        return False
    try:
        response = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                 data={"chat_id": chat, "text": text, "parse_mode": "HTML"}, timeout=30)
        response.raise_for_status()
    except requests.RequestException as error:
        # the error text holds the URL, and the URL holds the token
        log.error("alert not sent: %s", str(error).replace(token, "***"))
        return False
    return True


if __name__ == "__main__":
    sent = send("Weather ETL: test alert")
    print("sent" if sent else "not sent: set both variables, then see logs/etl_log.txt")
    sys.exit(0 if sent else 1)
