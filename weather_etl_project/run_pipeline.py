"""Full ETL run. Exit code 0 only if every stage succeeded and every KPI passed.

Usage: python run_pipeline.py [--offline]   (--offline loads data/sample_weather.json instead of the API)
"""
import sys

import config
import extract_to_raw
import kpi_verification
import transform_to_clean
from logger import get_logger

log = get_logger("pipeline")


def main(offline=False):
    log.info("pipeline started")
    try:
        config.init_db()
        extract_to_raw.run(offline=offline)
        transform_to_clean.run()
        passed = kpi_verification.run()
    except Exception:
        log.exception("pipeline failed")
        return 1
    log.info("pipeline finished: %s", "OK" if passed else "KPI FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(offline="--offline" in sys.argv))
