# Building weather.pbix

1. Run `python run_pipeline.py` so the clean table has data.
2. Power BI Desktop: **Get data > SQL Server**. Server `.`, database `WeatherETL`, mode Import, Windows credentials.
   If asked about encryption support, accept the unencrypted connection (local server).
3. Select `clean_weather_data`, load, and make sure the table is named exactly `clean_weather_data`.
4. Data view: check that `forecast_date` has type Date.
5. Create the measures from `measures.dax`.

## Required visuals (TZ section 10)
| Visual | Fields |
|---|---|
| 7 cards | the first seven measures |
| Clustered bar chart | axis `city`, value `Average Temperature` |
| Table | `city`, `forecast_date`, `temp_max`, `temp_min`, `precipitation`, `weather_category`, `comfort_level` (set number fields to "Don't summarize") |
| Slicer | `city` |
| Slicer | `forecast_date` |

## Optional visuals
- Line chart: `forecast_date` x `Average Temperature`, legend `city`.
- Donut: legend `weather_category`, value count of `city`.
- Top 5 hottest: add a calculated column
  `hot_rank = RANKX ( clean_weather_data, clean_weather_data[temp_max] + clean_weather_data[clean_id] / 1000000000 )`,
  then a table of `city`, `forecast_date`, `temp_max` filtered to `hot_rank <= 5` (ties cannot add a sixth row).
  The rank covers all data and does not change with slicers.
- Map: needs latitude/longitude, which the clean table does not hold (the TZ column list omits them).
  Import `SELECT DISTINCT city, latitude, longitude FROM dbo.raw_weather_data` as a second table and relate on `city`.

## Check before submitting
With no slicer selected, every card must equal the `computed` column of `kpi_results.csv`.
Take a screenshot of both side by side. Save as `powerbi/weather.pbix`.
