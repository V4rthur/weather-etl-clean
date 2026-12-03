import logging

import config


def get_logger(name):
    root = logging.getLogger("weather_etl")
    if not root.handlers:
        config.LOG_FILE.parent.mkdir(exist_ok=True)
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        for handler in (logging.FileHandler(config.LOG_FILE, encoding="utf-8"), logging.StreamHandler()):
            handler.setFormatter(fmt)
            root.addHandler(handler)
        root.setLevel(logging.INFO)
    return root.getChild(name)
