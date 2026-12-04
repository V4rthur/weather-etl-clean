-- Model comparison: past forecasts of several weather models from the Open-Meteo Previous Runs API.

IF OBJECT_ID(N'dbo.raw_model_response', N'U') IS NULL
CREATE TABLE dbo.raw_model_response (
    response_id   INT IDENTITY(1,1) PRIMARY KEY,
    city          NVARCHAR(50)  NOT NULL,
    start_date    DATE          NOT NULL,
    end_date      DATE          NOT NULL,
    loaded_at     DATETIME2(0)  NOT NULL,
    source_system NVARCHAR(50)  NOT NULL,
    raw_json      NVARCHAR(MAX) NOT NULL,  -- original hourly response
    run_id        INT           NULL
);

IF OBJECT_ID(N'dbo.model_forecast_daily', N'U') IS NULL
CREATE TABLE dbo.model_forecast_daily (
    city          NVARCHAR(50) NOT NULL,
    model         NVARCHAR(30) NOT NULL,
    forecast_date DATE         NOT NULL,
    days_ahead    INT          NOT NULL,
    temp_max      FLOAT        NOT NULL,
    temp_min      FLOAT        NOT NULL,
    precipitation FLOAT        NOT NULL,
    CONSTRAINT pk_model_forecast_daily PRIMARY KEY (city, model, forecast_date, days_ahead)
);

-- Temperature truth is the airport station; rain (and reanalysis_* columns) come from the archive reanalysis.
-- in_common_sample = 1 only where all 3 models (config.MODELS) have that city, date and lead: compare models on these.
EXEC(N'CREATE OR ALTER VIEW dbo.fact_model_accuracy AS
SELECT f.city, f.model, f.forecast_date, f.days_ahead,
       f.temp_max AS forecast_temp_max, s.temp_max AS actual_temp_max, f.temp_max - s.temp_max AS error_temp_max,
       f.temp_min AS forecast_temp_min, s.temp_min AS actual_temp_min, f.temp_min - s.temp_min AS error_temp_min,
       f.temp_max - a.temp_max AS reanalysis_error_temp_max, f.temp_min - a.temp_min AS reanalysis_error_temp_min,
       f.precipitation AS forecast_precipitation, a.precipitation AS actual_precipitation,
       CASE WHEN SIGN(f.precipitation) = SIGN(a.precipitation) THEN 1 ELSE 0 END AS rain_hit,
       CASE WHEN COUNT(*) OVER (PARTITION BY f.city, f.forecast_date, f.days_ahead) = 3 THEN 1 ELSE 0 END AS in_common_sample
FROM dbo.model_forecast_daily AS f
JOIN dbo.vw_actual_latest AS a ON a.city = f.city AND a.weather_date = f.forecast_date
JOIN dbo.station_daily AS s ON s.city = f.city AND s.obs_date = f.forecast_date');

EXEC(N'CREATE OR ALTER VIEW dbo.model_summary AS
SELECT city, model, days_ahead, COUNT(*) AS days_scored,
       AVG(ABS(error_temp_max)) AS mae_temp_max, AVG(ABS(error_temp_min)) AS mae_temp_min,
       AVG(error_temp_max) AS bias_temp_max, AVG(CAST(rain_hit AS FLOAT)) AS rain_hit_rate
FROM dbo.fact_model_accuracy
WHERE in_common_sample = 1
GROUP BY city, model, days_ahead');
