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
| Forecast | 7 KPI cards, city and forecast date slicers, average temperature by city, daily table (TZ section 10) |
| Trends | temperature trend, weather categories, city map, top 5 hottest city-days |
| Accuracy | forecasts saved by this pipeline against station temperature; blank until a forecast date has passed |
| Models | ECMWF, GFS, ICON error by days ahead and city, bias, slicers (common sample only) |
| Pipeline health | last run status, success rate, run log |

Temperature is scored against airport stations; rain against model reanalysis, which likely favours ECMWF.
The map is an Azure Maps visual; if it is blank, allow Azure Maps visuals in Power BI options.
The city and date slicers on Forecast and Trends are synced.
Overview: pick a city with the buttons, then click a day card to see that day. It needs the extra data, which
`run_pipeline.py` loads only when run online; humidity and pressure are always the latest reading.

## Check before submitting
With no slicer selected, every card must equal the `computed` column of `kpi_results.csv`.
Take a screenshot of both side by side.

`measures.dax` is a readable copy of the model's measures.
