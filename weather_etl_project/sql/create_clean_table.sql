-- Clean layer for analytics and Power BI. One row per (city, forecast_date).
IF OBJECT_ID(N'dbo.clean_weather_data', N'U') IS NULL
CREATE TABLE dbo.clean_weather_data (
    clean_id         INT IDENTITY(1,1) PRIMARY KEY,
    city             NVARCHAR(50) NOT NULL,
    forecast_date    DATE         NOT NULL,
    temp_max         FLOAT        NOT NULL,
    temp_min         FLOAT        NOT NULL,
    temp_avg         FLOAT        NOT NULL,
    temp_range       FLOAT        NOT NULL,
    precipitation    FLOAT        NOT NULL,
    windspeed_max    FLOAT        NOT NULL,
    weather_category NVARCHAR(30) NOT NULL,
    comfort_level    NVARCHAR(20) NOT NULL,
    is_rainy         BIT          NOT NULL,
    is_hot_day       BIT          NOT NULL,
    loaded_at        DATETIME2(0) NOT NULL,
    CONSTRAINT uq_clean_city_date UNIQUE (city, forecast_date)
);
