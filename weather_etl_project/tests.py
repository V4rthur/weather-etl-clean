import json
import unittest
from unittest import mock

import pandas as pd
import requests

import config
import extras
import extract_to_raw as ex
import kpi_verification as kpi
import model_accuracy as ma
import notify
import run_pipeline
import stations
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


STATION_ROW = ("INSERT INTO dbo.station_daily (city, station, obs_date, temp_max, temp_min, hours)"
               " VALUES (N'ZZTest', 'ZZZZ', '2000-01-03', ?, 1, 24)")


class StationTests(unittest.TestCase):
    def test_daily_needs_22_hours_and_ignores_missing(self):
        lines = ["station,valid,tmpc"]
        lines += [f"UZTT,2000-01-01 {h:02d}:00,{h}.00" for h in range(22)]
        lines += ["UZTT,2000-01-01 22:00,M"]
        lines += [f"UZTT,2000-01-02 {h:02d}:00,5.00" for h in range(21)]
        out = stations.daily_from_csv("Tashkent", "UZTT", "\n".join(lines))
        self.assertEqual(len(out), 1)
        row = out.iloc[0]
        self.assertEqual((str(row.obs_date), row.temp_max, row.temp_min, row.hours), ("2000-01-01", 21.0, 0.0, 22))

    def test_non_csv_answer_raises(self):
        with self.assertRaises(ValueError):
            stations.daily_from_csv("Tashkent", "UZTT", "<html>busy</html>")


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
            conn.execute(STATION_ROW, 9.0)
            rows = conn.execute("SELECT days_ahead, error_temp_max, rain_hit FROM dbo.fact_forecast_accuracy"
                                " WHERE city = N'ZZTest' ORDER BY days_ahead").fetchall()
        finally:
            conn.rollback()
            conn.close()
        self.assertEqual([tuple(r) for r in rows], [(1, 2.0, 1), (2, 3.0, 0)])  # against the station's 9


def hourly_payload():
    """Two days; the second day has one missing temperature for model 'icon_seamless'."""
    hourly = {"time": [f"2000-01-0{d}T{h:02d}:00" for d in (1, 2) for h in range(24)]}
    for model in config.MODELS:
        for lead in config.LEADS:
            hourly[f"temperature_2m_previous_day{lead}_{model}"] = [float(h % 24 + lead) for h in range(48)]
            hourly[f"precipitation_previous_day{lead}_{model}"] = [0.5] * 48
    hourly["temperature_2m_previous_day1_icon_seamless"][30] = None
    return {"hourly": hourly}


class ModelTests(unittest.TestCase):
    def test_daily_from_hourly(self):
        out = ma.daily_from_hourly("Tashkent", hourly_payload())
        self.assertEqual(len(out), len(config.MODELS) * len(config.LEADS) * 2 - 1)
        row = out[(out.model == "gfs_seamless") & (out.days_ahead == 2)].iloc[0]
        self.assertEqual((row.temp_max, row.temp_min, row.precipitation), (25.0, 2.0, 12.0))

    def test_missing_hourly_raises(self):
        with self.assertRaises(ValueError):
            ma.daily_from_hourly("Tashkent", {"error": True})

    def test_common_sample_needs_every_model(self):
        config.init_db()
        conn = config.get_connection()
        try:
            for model, lead in [(m, 1) for m in config.MODELS] + [(config.MODELS[0], 2)]:
                conn.execute("INSERT INTO dbo.model_forecast_daily (city, model, forecast_date, days_ahead, temp_max,"
                             " temp_min, precipitation) VALUES (N'ZZTest', ?, '2000-01-03', ?, 12, 1, 0)", model, lead)
            conn.execute("INSERT INTO dbo.raw_actual_weather (city, latitude, longitude, weather_date, temp_max,"
                         " temp_min, precipitation, windspeed_max, weathercode, loaded_at, source_system, raw_json)"
                         " VALUES (N'ZZTest', 0, 0, '2000-01-03', 10, 1, 0, 1, 0, '2000-01-05', 'TEST', '{}')")
            conn.execute(STATION_ROW, 9.0)
            rows = conn.execute("SELECT days_ahead, SUM(in_common_sample), COUNT(*), MAX(error_temp_max),"
                                " MAX(reanalysis_error_temp_max)"
                                " FROM dbo.fact_model_accuracy WHERE city = N'ZZTest'"
                                " GROUP BY days_ahead ORDER BY days_ahead").fetchall()
        finally:
            conn.rollback()
            conn.close()
        self.assertEqual([tuple(r) for r in rows], [(1, 3, 3, 3.0, 2.0), (2, 0, 1, 3.0, 2.0)])


def extra_payload():
    return {"current": {"time": "2026-01-01T10:15", "temperature_2m": 3.0, "apparent_temperature": 1.0,
                        "relative_humidity_2m": 80, "surface_pressure": 960.0, "weathercode": 71},
            "hourly": {"time": ["2026-01-01T00:00", "2026-01-01T01:00"], "temperature_2m": [1.0, None],
                       "precipitation_probability": [10, None], "weathercode": [0, 61]},
            "daily": {"time": ["2026-01-01"], "uv_index_max": [1.5], "sunrise": ["2026-01-01T07:50"],
                      "sunset": ["2026-01-01T17:05"], "precipitation_probability_max": [40]}}


class ExtrasTests(unittest.TestCase):
    def test_parse_gives_rows_for_all_three_tables(self):
        rows = extras.parse("Tashkent", extra_payload())
        self.assertEqual([len(rows[t]) for t in extras.TABLES], [1, 2, 1])
        self.assertEqual(rows["current_weather"][0][-1], "Snow")
        self.assertIsNone(rows["hourly_forecast"][1][2])

    def test_unequal_lists_raise(self):
        payload = extra_payload()
        payload["hourly"]["weathercode"].pop()
        with self.assertRaises(ValueError):
            extras.parse("Tashkent", payload)

    def test_store_replaces_the_snapshot(self):
        config.init_db()
        conn = config.get_connection()
        try:
            cursor = conn.cursor()
            rows = extras.parse("Testville", extra_payload())
            extras.store(cursor, [("Testville", config.tashkent_now(), "{}", None)], rows)
            extras.store(cursor, [("Testville", config.tashkent_now(), "{}", None)], rows)
            cursor.execute("SELECT COUNT(*) FROM dbo.hourly_forecast")
            self.assertEqual(cursor.fetchone()[0], 2)
        finally:
            conn.rollback()
            conn.close()


class KpiTests(unittest.TestCase):
    def test_compare_tolerance(self):
        self.assertEqual(kpi.compare("x", 1.000001, 1.0)["status"], "PASS")
        self.assertEqual(kpi.compare("x", 1.1, 1.0)["status"], "FAIL")

    def test_kpis_count_only_the_current_forecast(self):
        old = dict(city="Tashkent", forecast_date=pd.Timestamp("2026-01-01").date(), temp_max=40.0,
                   precipitation=5.0, is_hot_day=1, is_rainy=1, loaded_at=pd.Timestamp("2026-01-01 10:00"))
        new = dict(old, forecast_date=pd.Timestamp("2026-01-02").date(), temp_max=10.0, precipitation=0.0,
                   is_hot_day=0, is_rainy=0, loaded_at=pd.Timestamp("2026-01-02 10:00"))
        got = kpi.computed_values(pd.DataFrame([old, new]))
        self.assertEqual((got["row_count"], got["average_max_temp"], got["hot_days_count"], got["rainy_days_count"]),
                         (1, 10.0, 0, 0))

    def test_compare_none_fails(self):
        self.assertEqual(kpi.compare("x", None, None)["status"], "FAIL")

    def test_save_keeps_every_check_of_a_run(self):
        config.init_db()
        conn = config.get_connection()
        try:
            kpi.save(conn, -1, [kpi.compare("b", 4.792857, 4.8), kpi.compare("a", None, "2000-01-01")])
            rows = conn.execute("SELECT kpi, computed, expected, status FROM dbo.kpi_result"
                                " WHERE run_id = -1 ORDER BY check_order").fetchall()
        finally:
            conn.rollback()
            conn.close()
        self.assertEqual([tuple(r) for r in rows],
                         [("b", "4.79", "4.8", "FAIL"), ("a", None, "2000-01-01", "FAIL")])


TELEGRAM = {"WEATHER_TELEGRAM_TOKEN": "SECRET", "WEATHER_TELEGRAM_CHAT": "1"}


class NotifyTests(unittest.TestCase):
    """No message leaves the machine: requests and the database are replaced."""

    def test_does_nothing_without_settings(self):
        with mock.patch.dict("os.environ", {}, clear=True), mock.patch("requests.post") as post:
            self.assertFalse(notify.send("x"))
        post.assert_not_called()

    def test_send_error_is_logged_without_the_token(self):
        error = requests.ConnectionError("no route to /botSECRET/sendMessage")
        post = mock.patch("requests.post", side_effect=error)
        with mock.patch.dict("os.environ", TELEGRAM), post, self.assertLogs("weather_etl.notify") as logged:
            self.assertFalse(notify.send("x"))
        self.assertNotIn("SECRET", " ".join(logged.output))

    def test_failed_run_sends_the_reason(self):
        database = mock.patch.object(config, "init_db", side_effect=RuntimeError("database down"))
        with database, mock.patch.object(notify, "send") as send, self.assertLogs("weather_etl.pipeline"):
            self.assertEqual(run_pipeline.main(), 1)
        self.assertIn("database down", send.call_args.args[0])

    def test_weather_blocks_follow_city_order_and_skip_missing_values(self):
        rows = [("Samarkand", None, -0.4, 9.4, "Clear", None, 12.0, 0.0),
                ("Tashkent", 7.2, 3.0, 12.0, "Rain", 80, 20.4, 2.0)]
        text = notify.format_weather(config.tashkent_now().date(), rows)
        self.assertIn("🌧️ <b>TASHKENT</b> · Rain\nNow <b>7°</b>  ·  Low 3°  ·  High 12°\n"
                      "Precipitation 80%  ·  Wind 20 km/h", text)
        self.assertIn("☀️ <b>SAMARKAND</b> · Clear\nLow 0°  ·  High 9°\nWind 12 km/h", text)
        self.assertIn("Precipitation likely in <b>1 of 2</b> cities\nWarmest: Tashkent, high 12°\n"
                      "Coldest: Samarkand, low 0°", text)
        self.assertLess(text.index("TASHKENT"), text.index("SAMARKAND"))

    def test_warnings_start_at_their_thresholds(self):
        calm = ("Bukhara", 1, -4.9, 37.9, "Clear", 0, 39.9, 9.9)
        self.assertEqual(notify.format_warnings([calm]), "")
        text = notify.format_warnings([calm, ("Nukus", 1, -5.0, 38.0, "Snow", 0, 40.0, 10.0)])
        for line in ("Hard frost: Nukus -5°", "Extreme heat: Nukus 38°", "Heavy precipitation: Nukus 10 mm",
                     "Strong wind: Nukus 40 km/h"):
            self.assertIn(line, text)
        self.assertNotIn("Bukhara", text)
        message = notify.format_weather(config.tashkent_now(), [calm, ("Nukus", 1, -9, 0, "Snow", 0, 1, 0)])
        self.assertTrue(message.startswith("<blockquote>⚠️ <b>WEATHER WARNINGS</b>"))
        self.assertIn("<b>NUKUS</b> · Snow  ⚠️", message)
        self.assertIn("<b>BUKHARA</b> · Clear\n", message)

    def test_failure_reason_is_escaped(self):
        self.assertIn("&lt;urlopen error&gt;", notify.failure_report(5, "ERROR", "<urlopen error>"))

    def test_report_survives_a_broken_summary(self):
        broken = mock.patch.object(notify, "today_weather", side_effect=RuntimeError("database down"))
        with broken, self.assertLogs("weather_etl.notify"):
            self.assertIn("14 of 14 checks passed\n<i>Run 5 ·", notify.run_report(5, 14))


if __name__ == "__main__":
    unittest.main()
