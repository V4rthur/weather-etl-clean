-- Extra data for the Overview page. Safe to run repeatedly.

IF OBJECT_ID(N'dbo.raw_extra_response', N'U') IS NULL
CREATE TABLE dbo.raw_extra_response (
    raw_id    INT IDENTITY(1,1) PRIMARY KEY,
    city      NVARCHAR(50)  NOT NULL,
    loaded_at DATETIME2(0)  NOT NULL,
    raw_json  NVARCHAR(MAX) NOT NULL,
    run_id    INT           NULL
);

-- The three tables below hold only the latest load.
IF OBJECT_ID(N'dbo.current_weather', N'U') IS NULL
CREATE TABLE dbo.current_weather (
    city             NVARCHAR(50) NOT NULL PRIMARY KEY,
    observed_at      DATETIME2(0) NOT NULL,
    temperature      FLOAT        NULL,
    apparent         FLOAT        NULL,
    humidity         FLOAT        NULL,
    pressure         FLOAT        NULL,  -- surface pressure, at city altitude
    weather_category NVARCHAR(30) NOT NULL
);

IF OBJECT_ID(N'dbo.hourly_forecast', N'U') IS NULL
CREATE TABLE dbo.hourly_forecast (
    city             NVARCHAR(50) NOT NULL,
    forecast_time    DATETIME2(0) NOT NULL,
    temperature      FLOAT        NULL,
    rain_probability FLOAT        NULL,
    weather_category NVARCHAR(30) NOT NULL,
    PRIMARY KEY (city, forecast_time)
);

IF OBJECT_ID(N'dbo.daily_extra', N'U') IS NULL
CREATE TABLE dbo.daily_extra (
    city             NVARCHAR(50) NOT NULL,
    forecast_date    DATE         NOT NULL,
    uv_max           FLOAT        NULL,
    sunrise          DATETIME2(0) NULL,
    sunset           DATETIME2(0) NULL,
    rain_probability FLOAT        NULL,
    PRIMARY KEY (city, forecast_date)
);
