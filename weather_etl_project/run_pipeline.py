"""Full ETL run. Exit code 0 only if every stage succeeded and every KPI passed.

Usage: python run_pipeline.py [--offline]   (--offline loads data/sample_weather.json instead of the API)
"""
import sys

import config
import extract_to_raw
import extras
import kpi_verification
import model_accuracy
import notify
import stations
import transform_to_clean
from logger import get_logger

log = get_logger("pipeline")


def execute(sql, *params):
    conn = config.get_connection(autocommit=True)
    try:
        cursor = conn.execute(sql, *params)
        return cursor.fetchone()[0] if cursor.description else None
    finally:
        conn.close()


def main(offline=False):
    log.info("pipeline started")
    run_id = None
    stats = dict.fromkeys(("forecast_rows", "clean_rows", "actual_rows", "kpi_passed", "kpi_failed", "error_message"))
    try:
        config.init_db()
        run_id = execute("INSERT INTO dbo.etl_run (started_at, status) OUTPUT INSERTED.run_id VALUES (?, 'RUNNING')",
                         config.tashkent_now())
        stats["forecast_rows"] = extract_to_raw.run(offline=offline, run_id=run_id)
        stats["clean_rows"] = transform_to_clean.run()
        stats["kpi_passed"], stats["kpi_failed"] = kpi_verification.run(run_id=run_id)
        # Last, so an archive outage cannot block the forecast, which cannot be fetched again later.
        stats["actual_rows"] = extract_to_raw.run_actuals(offline=offline, run_id=run_id)
        if not offline:
            model_accuracy.run(run_id=run_id)
            stations.run(run_id=run_id)
            extras.run(run_id=run_id)
        status = "KPI_FAIL" if stats["kpi_failed"] else "OK"
    except Exception as error:
        log.exception("pipeline failed")
        status, stats["error_message"] = "ERROR", f"{type(error).__name__}: {error}"
    if run_id is not None:
        try:
            execute(f"UPDATE dbo.etl_run SET finished_at = ?, status = ?, {', '.join(k + ' = ?' for k in stats)} "
                    "WHERE run_id = ?", config.tashkent_now(), status, *stats.values(), run_id)
        except Exception:
            log.exception("could not write the run log")
            status = "ERROR"
    log.info("pipeline finished: %s", status)
    if status == "OK":
        notify.send(notify.run_report(run_id, stats["kpi_passed"]))
    else:
        reason = stats["error_message"] or f"{stats['kpi_failed']} KPI checks failed"
        notify.send(notify.failure_report(run_id, status, reason))
    return 0 if status == "OK" else 1


if __name__ == "__main__":
    sys.exit(main(offline="--offline" in sys.argv))
