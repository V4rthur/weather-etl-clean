# Weather dashboard

The report is a Power BI project: `Weather.pbip` with `Weather.SemanticModel/` and `Weather.Report/`.

1. Run `python run_pipeline.py` (and once, `python model_accuracy.py --days 365`).
2. Open `Weather.pbip` in Power BI Desktop and click **Refresh**. Server and database are the model parameters
   `Server` (`.`) and `Database` (`WeatherETL`); use Windows credentials.
3. For the TZ hand-in: **File > Save as** > `powerbi/weather.pbix`.

## Pages
| Page | Contents |
|---|---|
| Overview | dark one-screen view: city buttons, current conditions and hourly strip, metric tiles, 7 day cards, map, chart with a measure switch, city comparison (SVG measures) |
| Forecast | city and forecast date buttons, 7 KPI cards, average temperature by city, daily table with range bars, rain bars and weather icons (TZ section 10) |
| Trends | city and date buttons, seven-day temperature calendar (SVG cells), city map, temperature trend, weather category donut, top 5 hottest city-days |
| Accuracy | city buttons, 5 score cards, forecast-against-station table with miss bars, miss by days ahead and by city; shows "nothing scored yet" until a forecast date has passed |
| Models | ECMWF, GFS, ICON: city and days-ahead buttons, best-model grid by city and lead, scoreboard, miss by month (last 13) and by days ahead (SVG measures, common sample only) |
| Pipeline health | five status cards, run history by duration and result, the last run's checks (`kpi_result`), run log (SVG measures) |

Temperature is scored against airport stations; rain against model reanalysis, which likely favours ECMWF.
The map is an Azure Maps visual; sign in to Power BI Desktop, and if it is still blank allow Azure Maps visuals in Power BI options.
Forecast and Trends share synced city and date buttons (Accuracy and Models share the city choice); click a selected button again to show all. The Trends calendar always shows every city and day, and its trend line ignores the date. The Models best-model grid ignores both its buttons; its days-ahead grid follows only the city.
Overview: pick a city with the buttons, then click a day card to see that day (the cards are a button slicer limited by `dim_date[next_week]`). It needs the extra data, which
`run_pipeline.py` loads only when run online; humidity and pressure are always the latest reading.

## Check before submitting
With no slicer selected, every card must equal the `computed` column of `kpi_results.csv`.
Take a screenshot of both side by side.

`measures.dax` is a readable copy of the model's measures.

All pages use the dark theme in `Weather.Report/StaticResources/RegisteredResources/WeatherDark.json`.
