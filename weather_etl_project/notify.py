"""Telegram message when a pipeline run fails. Off unless WEATHER_TELEGRAM_TOKEN and WEATHER_TELEGRAM_CHAT are set.

Usage: python notify.py   (sends a test message)
"""
import os
import sys

import requests

from logger import get_logger

log = get_logger("notify")


def send(text):
    """True if Telegram accepted the message. Never raises: an alert must not change how a run ends."""
    token, chat = os.getenv("WEATHER_TELEGRAM_TOKEN"), os.getenv("WEATHER_TELEGRAM_CHAT")
    if not (token and chat):
        return False
    try:
        response = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                 data={"chat_id": chat, "text": text[:4000]}, timeout=30)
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
