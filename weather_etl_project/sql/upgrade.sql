-- Level 2: actual weather, forecast accuracy, star schema, run log. Safe to run repeatedly.

IF COL_LENGTH('dbo.raw_weather_data', 'run_id') IS NULL
    ALTER TABLE dbo.raw_weather_data ADD run_id INT NULL;

IF OBJECT_ID(N'dbo.raw_actual_weather', N'U') IS NULL
CREATE TABLE dbo.raw_actual_weather (
    raw_id        INT IDENTITY(1,1) PRIMARY KEY,
    city          NVARCHAR(50)  NOT NULL,
    latitude      FLOAT         NOT NULL,
    longitude     FLOAT         NOT NULL,
    weather_date  DATE          NOT NULL,
    temp_max      FLOAT         NULL,
    temp_min      FLOAT         NULL,
    precipitation FLOAT         NULL,
    windspeed_max FLOAT         NULL,
    weathercode   INT           NULL,
    loaded_at     DATETIME2(0)  NOT NULL,
    source_system NVARCHAR(50)  NOT NULL,
    raw_json      NVARCHAR(MAX) NOT NULL,
    run_id        INT           NULL
);

IF OBJECT_ID(N'dbo.etl_run', N'U') IS NULL
CREATE TABLE dbo.etl_run (
    run_id        INT IDENTITY(1,1) PRIMARY KEY,
    started_at    DATETIME2(0)  NOT NULL,
    finished_at   DATETIME2(0)  NULL,
    status        NVARCHAR(10)  NOT NULL,  -- RUNNING, OK, KPI_FAIL, ERROR
    forecast_rows INT           NULL,
    clean_rows    INT           NULL,
    actual_rows   INT           NULL,
    kpi_passed    INT           NULL,
    kpi_failed    INT           NULL,
    error_message NVARCHAR(MAX) NULL
);

IF OBJECT_ID(N'dbo.kpi_result', N'U') IS NULL
CREATE TABLE dbo.kpi_result (
    run_id      INT          NOT NULL,
    check_order INT          NOT NULL,
    kpi         NVARCHAR(50) NOT NULL,
    computed    NVARCHAR(50) NULL,  -- as shown on the report: numbers rounded to 2 decimals
    expected    NVARCHAR(50) NULL,
    status      NVARCHAR(4)  NOT NULL,  -- PASS, FAIL
    CONSTRAINT pk_kpi_result PRIMARY KEY (run_id, kpi)
);

IF OBJECT_ID(N'dbo.raw_station_response', N'U') IS NULL
CREATE TABLE dbo.raw_station_response (
    response_id   INT IDENTITY(1,1) PRIMARY KEY,
    city          NVARCHAR(50)  NOT NULL,
    station       NVARCHAR(10)  NOT NULL,
    start_date    DATE          NOT NULL,
    end_date      DATE          NOT NULL,
    loaded_at     DATETIME2(0)  NOT NULL,
    source_system NVARCHAR(50)  NOT NULL,
    raw_text      NVARCHAR(MAX) NOT NULL,  -- original CSV of METAR temperature reports
    run_id        INT           NULL
);

IF OBJECT_ID(N'dbo.station_daily', N'U') IS NULL
CREATE TABLE dbo.station_daily (
    city     NVARCHAR(50) NOT NULL,
    station  NVARCHAR(10) NOT NULL,
    obs_date DATE         NOT NULL,
    temp_max FLOAT        NOT NULL,
    temp_min FLOAT        NOT NULL,
    hours    INT          NOT NULL,
    CONSTRAINT pk_station_daily PRIMARY KEY (city, obs_date)
);

EXEC(N'CREATE OR ALTER VIEW dbo.vw_actual_latest AS
SELECT city, weather_date, temp_max, temp_min, precipitation, windspeed_max, weathercode
FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY city, weather_date ORDER BY loaded_at DESC, raw_id DESC) AS rn
      FROM dbo.raw_actual_weather) AS r
WHERE rn = 1 AND temp_max IS NOT NULL AND temp_min IS NOT NULL AND precipitation IS NOT NULL');

-- One row per city, target date and issue date (the last forecast made that day), only where the actual is known.
-- Temperature truth is the airport station; rain (and reanalysis_* columns) come from the archive reanalysis.
EXEC(N'CREATE OR ALTER VIEW dbo.fact_forecast_accuracy AS
SELECT f.city, f.forecast_date, f.issue_date,
       DATEDIFF(day, f.issue_date, f.forecast_date) AS days_ahead,
       f.temp_max AS forecast_temp_max, s.temp_max AS actual_temp_max,
       f.temp_max - s.temp_max AS error_temp_max,
       f.temp_min AS forecast_temp_min, s.temp_min AS actual_temp_min,
       f.temp_min - s.temp_min AS error_temp_min,
       f.temp_max - a.temp_max AS reanalysis_error_temp_max, f.temp_min - a.temp_min AS reanalysis_error_temp_min,
       f.precipitation AS forecast_precipitation, a.precipitation AS actual_precipitation,
       CASE WHEN SIGN(f.precipitation) = SIGN(a.precipitation) THEN 1 ELSE 0 END AS rain_hit
FROM (SELECT *, CAST(loaded_at AS date) AS issue_date,
             ROW_NUMBER() OVER (PARTITION BY city, forecast_date, CAST(loaded_at AS date)
                                ORDER BY loaded_at DESC, raw_id DESC) AS rn
      FROM dbo.raw_weather_data) AS f
JOIN dbo.vw_actual_latest AS a ON a.city = f.city AND a.weather_date = f.forecast_date
JOIN dbo.station_daily AS s ON s.city = f.city AND s.obs_date = f.forecast_date
WHERE f.rn = 1 AND f.temp_max IS NOT NULL AND f.temp_min IS NOT NULL AND f.precipitation IS NOT NULL
      AND f.forecast_date >= f.issue_date');

EXEC(N'CREATE OR ALTER VIEW dbo.dim_city AS
SELECT city, latitude, longitude
FROM (SELECT city, latitude, longitude, ROW_NUMBER() OVER (PARTITION BY city ORDER BY raw_id DESC) AS rn
      FROM dbo.raw_weather_data) AS r
WHERE rn = 1');

EXEC(N'CREATE OR ALTER VIEW dbo.dim_date AS
WITH bounds AS (
    SELECT MIN(d) AS first_date, MAX(d) AS last_date
    FROM (SELECT forecast_date AS d FROM dbo.raw_weather_data
          UNION ALL SELECT weather_date FROM dbo.raw_actual_weather) AS x),
numbers AS (
    SELECT TOP (20000) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) - 1 AS n
    FROM sys.all_objects AS a CROSS JOIN sys.all_objects AS b)
SELECT DATEADD(day, n, first_date) AS [date],
       YEAR(DATEADD(day, n, first_date)) AS [year],
       MONTH(DATEADD(day, n, first_date)) AS month_number,
       DATENAME(month, DATEADD(day, n, first_date)) AS month_name,
       DATENAME(weekday, DATEADD(day, n, first_date)) AS weekday_name
FROM bounds JOIN numbers ON n <= DATEDIFF(day, first_date, last_date)');
