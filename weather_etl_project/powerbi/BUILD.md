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
- Map: use latitude/longitude from `dim_city` (see the Level 2 model below).

## Level 2 model
Also load `fact_forecast_accuracy`, `dim_city`, `dim_date`, `etl_run` (drop the `dbo ` prefix from names).
Relationships (one to many, single direction):
- `dim_city[city]` -> `clean_weather_data[city]` and `fact_forecast_accuracy[city]`
- `dim_date[date]` -> `clean_weather_data[forecast_date]` and `fact_forecast_accuracy[forecast_date]`

Use `dim_city[city]` and `dim_date[date]` in slicers; mark `dim_date` as the date table.
`dim_city` has latitude/longitude, so the map needs no extra import.
The two "Latest ... Max Temp" measures keep working with these slicers' date filter.

| Page | Visuals |
|---|---|
| Forecast | the TZ visuals above |
| Accuracy | cards `MAE Max Temp`, `Bias Max Temp`, `Rain Hit Rate`, `Scored Forecasts`; line `days_ahead` x `MAE Max Temp`; bar `city` x `MAE Max Temp`. Note on the page: temperature actuals are airport stations, rain is model reanalysis. |
| Pipeline health | cards `Last Run Status`, `Success Rate`; table of `etl_run` newest first |

## Model comparison page
Load `fact_model_accuracy`; relate `dim_city[city]` and `dim_date[date]` to it as above.
Filter the page to `in_common_sample = 1`.

| Visual | Fields |
|---|---|
| Line | `days_ahead` x `Model MAE Max Temp`, legend `model` |
| Matrix | rows `city`, columns `model`, value `Model MAE Max Temp` (conditional formatting) |
| Bar | `model` x `Model Bias Max Temp` |
| Slicers | `days_ahead`, `dim_date[month_name]` |

Put this on the page: "Temperature: against airport station readings. Rain: against model reanalysis, which likely favours ECMWF."

The Accuracy page is blank until at least one forecast date has passed.

## Check before submitting
With no slicer selected, every card must equal the `computed` column of `kpi_results.csv`.
Take a screenshot of both side by side. Save as `powerbi/weather.pbix`.
