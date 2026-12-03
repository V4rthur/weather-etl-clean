-- "Expected" side of the KPI check: business rules applied to raw data in plain SQL.
-- Each block is tagged "-- name: <key>" and read by kpi_verification.py.

-- name: total_cities
SELECT COUNT(DISTINCT city) FROM dbo.vw_raw_latest;

-- name: latest_tashkent_max_temp
SELECT TOP 1 temp_max FROM dbo.vw_raw_latest WHERE city = N'Tashkent' ORDER BY forecast_date DESC;

-- name: latest_samarkand_max_temp
SELECT TOP 1 temp_max FROM dbo.vw_raw_latest WHERE city = N'Samarkand' ORDER BY forecast_date DESC;

-- name: average_max_temp
SELECT AVG(temp_max) FROM dbo.vw_raw_latest;

-- name: hot_days_count
SELECT COUNT(*) FROM dbo.vw_raw_latest WHERE temp_max >= 30;

-- name: rainy_days_count
SELECT COUNT(*) FROM dbo.vw_raw_latest WHERE precipitation > 0;

-- name: last_refresh_date
SELECT CONVERT(varchar(10), MAX(loaded_at), 23) FROM dbo.vw_raw_latest;

-- name: row_count
SELECT COUNT(*) FROM dbo.vw_raw_latest;
