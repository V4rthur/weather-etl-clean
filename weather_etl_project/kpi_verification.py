"""Compare every KPI two ways: computed (clean table, as the dashboard does) vs expected (SQL on raw)."""
import re
import sys

import pandas as pd

import config
from logger import get_logger
from transform_to_clean import read_table

log = get_logger("kpi")

TOLERANCE = 0.005


def compare(name, computed, expected):
    if pd.isna(computed) or pd.isna(expected):
        passed = False
    elif isinstance(computed, str) or isinstance(expected, str):
        passed = computed == expected
    else:
        passed = abs(computed - expected) <= TOLERANCE
    return {"kpi": name, "computed": computed, "expected": expected, "status": "PASS" if passed else "FAIL"}


def expected_values(conn):
    text = (config.SQL_DIR / "kpi_queries.sql").read_text(encoding="utf-8")
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)[1:]
    values = {}
    for name, query in zip(parts[::2], parts[1::2]):
        row = conn.execute(query).fetchone()
        values[name] = row[0] if row else None
    return values


def current_window(clean):
    """Days from the date of the latest load onward: the forecast the KPIs describe."""
    first_day = pd.Timestamp(clean["loaded_at"].max()).date()
    return clean[clean["forecast_date"] >= first_day]


def computed_values(clean):
    clean = current_window(clean)

    def latest_max(city):
        rows = clean[clean["city"] == city]
        return None if rows.empty else float(rows.loc[rows["forecast_date"].idxmax(), "temp_max"])

    return {
        "total_cities": int(clean["city"].nunique()),
        "latest_tashkent_max_temp": latest_max("Tashkent"),
        "latest_samarkand_max_temp": latest_max("Samarkand"),
        "average_max_temp": float(clean["temp_max"].mean()),
        "hot_days_count": int(clean["is_hot_day"].sum()),
        "rainy_days_count": int(clean["is_rainy"].sum()),
        "last_refresh_date": clean["loaded_at"].max().strftime("%Y-%m-%d"),
        "row_count": len(clean),
    }


def integrity_violations(clean):
    """Number of offending rows per check; every one must be 0."""
    return {
        "temp_avg_formula": ((clean["temp_avg"] - (clean["temp_max"] + clean["temp_min"]) / 2).abs() > TOLERANCE),
        "temp_range_formula": ((clean["temp_range"] - (clean["temp_max"] - clean["temp_min"])).abs() > TOLERANCE),
        "is_hot_day_flag": clean["is_hot_day"].astype(int) != (clean["temp_max"] >= 30).astype(int),
        "is_rainy_flag": clean["is_rainy"].astype(int) != (clean["precipitation"] > 0).astype(int),
        "null_in_key_columns": clean[["city", "forecast_date", "temp_max", "temp_min"]].isna().any(axis=1),
        "duplicate_city_date": clean.duplicated(["city", "forecast_date"]),
    }


def verify(conn):
    expected = expected_values(conn)
    clean = read_table(conn, "clean_weather_data")
    if clean.empty:
        return [compare(name, None, value) for name, value in expected.items()]
    computed = computed_values(clean)
    results = [compare(name, computed.get(name), value) for name, value in expected.items()]
    results += [compare(name, int(bad.sum()), 0) for name, bad in integrity_violations(clean).items()]
    return results


def shown(value):
    if pd.isna(value):
        return None
    return value if isinstance(value, str) else f"{round(float(value), 2):g}"


def save(conn, run_id, results):
    """Keep each check of a pipeline run, for the report. The caller commits."""
    for order, r in enumerate(results, 1):
        conn.execute("INSERT INTO dbo.kpi_result (run_id, check_order, kpi, computed, expected, status)"
                     " VALUES (?, ?, ?, ?, ?, ?)",
                     run_id, order, r["kpi"], shown(r["computed"]), shown(r["expected"]), r["status"])


def run(run_id=None):
    """Print the PASS/FAIL table, write the CSV, return (passed, failed) counts."""
    conn = config.get_connection()
    try:
        results = verify(conn)
        if run_id is not None:
            save(conn, run_id, results)
            conn.commit()
        table = pd.DataFrame(results)
    finally:
        conn.close()
    table.to_csv(config.KPI_CSV, index=False)
    print(table.to_string(index=False))
    failed = table.loc[table["status"] == "FAIL", "kpi"].tolist()
    if failed:
        log.error("KPI verification FAILED: %s", ", ".join(failed))
    else:
        log.info("KPI verification passed: %d/%d", len(table), len(table))
    return len(table) - len(failed), len(failed)


if __name__ == "__main__":
    try:
        sys.exit(1 if run()[1] else 0)
    except Exception:
        log.exception("KPI verification crashed")
        sys.exit(1)
