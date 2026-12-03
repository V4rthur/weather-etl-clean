import json
import unittest

import pandas as pd

import config
import extract_to_raw as ex
import kpi_verification as kpi
import transform_to_clean as tr


def sample():
    return json.loads(config.SAMPLE_FILE.read_text(encoding="utf-8"))["Tashkent"]


class ExtractTests(unittest.TestCase):
    def test_parse_daily_gives_one_row_per_day(self):
        payload = sample()
        payload["daily"]["temperature_2m_max"][2] = None
        rows = ex.parse_daily("Tashkent", 41.2995, 69.2401, payload)
        self.assertEqual(len(rows), 7)
        self.assertIsNone(rows[2]["temp_max"])
        self.assertEqual(json.loads(rows[0]["raw_json"]), payload)

    def test_missing_daily_raises(self):
        with self.assertRaises(ValueError):
            ex.parse_daily("Tashkent", 0, 0, {"error": True})


def raw_row(raw_id, loaded_at, temp_max=20.0, rain=0.0, date="2026-01-01"):
    return dict(raw_id=raw_id, city="Tashkent", forecast_date=date, temp_max=temp_max, temp_min=10.0,
                precipitation=rain, windspeed_max=5.0, weathercode=0, loaded_at=pd.Timestamp(loaded_at))


class TransformTests(unittest.TestCase):
    def test_comfort_boundaries(self):
        got = [tr.comfort_level(t) for t in (-0.1, 0, 15, 25, 32)]
        self.assertEqual(got, ["Very Cold", "Cold", "Comfortable", "Warm", "Hot"])

    def test_categories(self):
        got = [tr.weather_category(c) for c in (0, 3, 48, 67, 77, 99, 4)]
        self.assertEqual(got, ["Clear", "Partly Cloudy", "Fog", "Rain", "Snow", "Showers/Thunderstorm", "Other"])

    def test_transform_keeps_latest_and_drops_nulls(self):
        df = pd.DataFrame([raw_row(1, "2026-01-01 09:00", 20.0), raw_row(2, "2026-01-02 09:00", 22.0),
                           raw_row(3, "2026-01-02 09:00", None, date="2026-01-02")])
        out = tr.transform(df)
        self.assertEqual(len(out), 1)
        self.assertEqual(out.iloc[0]["temp_max"], 22.0)
        self.assertEqual(out.iloc[0]["temp_avg"], 16.0)
        self.assertEqual(out.iloc[0]["temp_range"], 12.0)

    def test_latest_null_does_not_fall_back_to_older_load(self):
        df = pd.DataFrame([raw_row(1, "2026-01-01 09:00"), raw_row(2, "2026-01-02 09:00", None)])
        self.assertEqual(len(tr.transform(df)), 0)

    def test_flags(self):
        df = pd.DataFrame([raw_row(1, "2026-01-01", 30.0, 0.0, "2026-01-01"),
                           raw_row(2, "2026-01-01", 29.9, 0.1, "2026-01-02")])
        out = tr.transform(df)
        self.assertEqual(list(out["is_hot_day"]), [1, 0])
        self.assertEqual(list(out["is_rainy"]), [0, 1])


class ActualTests(unittest.TestCase):
    def test_parse_actual_uses_weather_date(self):
        rows = ex.parse_daily("Tashkent", 41.2995, 69.2401, sample(), "weather_date", config.ACTUAL_SOURCE)
        self.assertIn("weather_date", rows[0])
        self.assertEqual(rows[0]["source_system"], config.ACTUAL_SOURCE)


class DatabaseTests(unittest.TestCase):
    """Needs SQL Server. All inserted rows are rolled back."""

    def test_accuracy_view_scores_last_forecast_of_each_issue_day(self):
        config.init_db()
        conn = config.get_connection()
        try:
            forecast = ("INSERT INTO dbo.raw_weather_data (city, latitude, longitude, forecast_date, temp_max, temp_min,"
                        " precipitation, windspeed_max, weathercode, loaded_at, source_system, raw_json)"
                        " VALUES (N'ZZTest', 0, 0, ?, ?, 1, ?, 1, 0, ?, 'TEST', '{}')")
            conn.execute(forecast, "2000-01-03", 99.0, 0.0, "2000-01-01T09:00:00")
            conn.execute(forecast, "2000-01-03", 12.0, 0.0, "2000-01-01T18:00:00")
            conn.execute(forecast, "2000-01-03", 11.0, 2.0, "2000-01-02T09:00:00")
            conn.execute(forecast, "2000-01-03", 50.0, 2.0, "2000-01-04T09:00:00")  # after the fact: not a forecast
            conn.execute("INSERT INTO dbo.raw_actual_weather (city, latitude, longitude, weather_date, temp_max,"
                         " temp_min, precipitation, windspeed_max, weathercode, loaded_at, source_system, raw_json)"
                         " VALUES (N'ZZTest', 0, 0, '2000-01-03', 10, 1, 3, 1, 61, '2000-01-05', 'TEST', '{}')")
            rows = conn.execute("SELECT days_ahead, error_temp_max, rain_hit FROM dbo.fact_forecast_accuracy"
                                " WHERE city = N'ZZTest' ORDER BY days_ahead").fetchall()
        finally:
            conn.rollback()
            conn.close()
        self.assertEqual([tuple(r) for r in rows], [(1, 1.0, 1), (2, 2.0, 0)])


class KpiTests(unittest.TestCase):
    def test_compare_tolerance(self):
        self.assertEqual(kpi.compare("x", 1.000001, 1.0)["status"], "PASS")
        self.assertEqual(kpi.compare("x", 1.1, 1.0)["status"], "FAIL")

    def test_compare_none_fails(self):
        self.assertEqual(kpi.compare("x", None, None)["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
