-- Raw layer: values exactly as received. Append-only, one row per (city, day) per run.
IF OBJECT_ID(N'dbo.raw_weather_data', N'U') IS NULL
CREATE TABLE dbo.raw_weather_data (
    raw_id        INT IDENTITY(1,1) PRIMARY KEY,
    city          NVARCHAR(50)  NOT NULL,
    latitude      FLOAT         NOT NULL,
    longitude     FLOAT         NOT NULL,
    forecast_date DATE          NOT NULL,
    temp_max      FLOAT         NULL,
    temp_min      FLOAT         NULL,
    precipitation FLOAT         NULL,
    windspeed_max FLOAT         NULL,
    weathercode   INT           NULL,
    loaded_at     DATETIME2(0)  NOT NULL,
    source_system NVARCHAR(50)  NOT NULL,
    raw_json      NVARCHAR(MAX) NOT NULL
);

-- Latest load per (city, date), keeping only complete rows. Used by sql/kpi_queries.sql.
EXEC(N'CREATE OR ALTER VIEW dbo.vw_raw_latest AS
SELECT city, forecast_date, temp_max, temp_min, precipitation, loaded_at
FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY city, forecast_date ORDER BY loaded_at DESC, raw_id DESC) AS rn
      FROM dbo.raw_weather_data) AS r
WHERE rn = 1 AND temp_max IS NOT NULL AND temp_min IS NOT NULL AND precipitation IS NOT NULL
      AND windspeed_max IS NOT NULL AND weathercode IS NOT NULL');

-- The current forecast window: days from the date of the latest load onward (7 days after a normal run).
EXEC(N'CREATE OR ALTER VIEW dbo.vw_raw_current AS
SELECT * FROM dbo.vw_raw_latest
WHERE forecast_date >= (SELECT CAST(MAX(loaded_at) AS date) FROM dbo.vw_raw_latest)');
