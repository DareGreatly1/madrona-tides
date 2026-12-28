# Madrona Beach high tide

A rough, automatic estimate of the **actual** high tide at Madrona Beach on Camano Island, Washington. Once a day it reads the public tide, weather, and river feeds, rebuilds this page, and keeps the inputs so a later piling photo can be compared with the forecast.

**These are VERY rough estimates and should not be used to reduce your concern for your safety or property.**

**This is for informational purposes only. Do not make decisions based on this data.**

The page, after GitHub Pages is enabled:

https://daregreatly1.github.io/madrona-tides/

## The estimate

Coefficients are all in [`config.json`](config.json). Change those numbers and run the workflow again. Nothing else is hard-coded.

1. **Tide.** NOAA predicted high tide, station `9447929` (Coupeville, Penn Cove), datum MLLW, feet.
2. **Pressure.** Add `0.3937` inches of water for every millibar that sea-level pressure is below `1013.21`, and subtract the same amount when pressure is higher. That is the owner's formula `((mb - 1013.21) × -0.3937)`.
3. **Westerly wind.** Add `4` inches for every `10` mph of the westerly component in the forecast at Madrona Beach, 279 Alder St, Camano Island, WA 98282.
4. **Skagit River.** Add `1.2` inches for every foot the Mount Vernon gauge (USGS `12200500`) is above `20` ft. At or below 20 ft the river term is zero. Flood stage is 28 ft.

The four pieces are added, then `height_offset_ft` (`-0.3` ft) is applied, and the result is the predicted actual height. Each high tide for about the next five days is listed with the tide and the adjustments.

Pressure, westerly wind, Skagit River, and ETSS storm surge are read at the **lagoon high** (`evaluate_inputs_at`: `lagoon_high_time`), which is `lagoon_lag_minutes` after the Coupeville open-water high (85 minutes). The astronomical NOAA tide itself stays the Coupeville `9447929` high.

### Westerly component

Wind direction is the direction the wind **comes from**, in degrees clockwise from north.

The part that counts is the eastward component of that wind (air moving toward the east, which is a wind from the west):

```text
westerly mph = max(0, -speed × sin(direction))
```

- A west wind counts in full. Twenty mph from the west adds 8 inches.
- A southwest or northwest wind counts only its west-east part.
- Wind from the south, east, or southeast adds nothing. It is not subtracted. Madrona faces west onto Saratoga Passage, and the notes only add water for wind from the west.
- The sustained wind is used. Gusts are shown on the page and are not added.

Forecast wind and sea-level pressure are for the beach, not for the airport. The coordinates are in `config.json`: latitude `48.221356`, longitude `-122.533162` (279 Alder St, Camano Island, WA 98282).

Wind speed and direction come from the [api.weather.gov](https://api.weather.gov/) forecast grid for that point (office SEW, grid 124,98). If that grid has no wind, the build uses the NWS hourly forecast at the same point. If that is also empty, it uses the KNUW grid and the page says the wind is from Ault Field.

The National Weather Service grid for the beach does not currently publish pressure. A lagoon high within two hours of an Ault Field (KNUW) observation uses that station's sea-level pressure from [api.weather.gov observations](https://api.weather.gov/stations/KNUW/observations). Later hours use the Open-Meteo forecast at the beach, interpolated to the lagoon high. Open-Meteo is retried with backoff on HTTP 429 and on timeouts, and if it fails at the beach the same request is tried at the KNUW coordinates. If Open-Meteo is still unavailable, later hours keep the latest KNUW pressure. If Ault Field and Open-Meteo both fail, the run still publishes and uses standard pressure (1013.21 mb), which adds no pressure adjustment. The page says so. If the beach grid starts publishing pressure, forecast hours use that automatically.

KNUW (Ault Field / NAS Whidbey) is still the closest official station, about 11 miles from the beach. The historical backtest stays on the KNUW archive. The page labels this as forecast at Madrona Beach, observations from Ault Field.

The times on the day tiles and the tide cards are the lagoon high, `lagoon_lag_minutes` after the open-water high (85 minutes). The open-water time stays on the page in smaller type, and in `high_tide_time`. Forecast inputs are also read at that lagoon high. Set `lagoon_lag_minutes` to `0` to show the open-water time again.

### Surge

`surge_enabled` in `config.json` turns this term on. Set it to `false` and run the daily workflow again to remove it. Nothing else has to change.

The term is extra water that is not already in the pressure adjustment. The pressure term stays as it is.

The live part is the Seattle gauge [9447130](https://tidesandcurrents.noaa.gov/waterlevels.html?id=9447130) (Port Townsend 9444900 if Seattle has no recent hour). For the last three hours the build reads 6-minute observed water level and 6-minute tide predictions, datum MLLW, GMT, feet. The residual is the average of observed minus predicted over the latest hour of that window. The inverse barometer at the gauge is `(1013.21 - pressure mb) × 0.0328` feet, using that station's CO-OPS air pressure when it is there and the latest KNUW pressure otherwise. Non-IB surge is residual minus that inverse barometer.

The forecast part is the [ETSS](https://slosh.nws.noaa.gov/etsurge2.0/) surge (`ss`) at the same station, in feet, read at the lagoon high. ETSS surge is the model's wind-and-pressure rise, so each hour's inverse barometer, from the pressure already used for that lagoon high, is subtracted. That leaves the non-IB part and does not replace the existing pressure term. Atmospheric pressure is counted once.

From the time of the residual, the live non-IB surge fades in a straight line to the ETSS non-IB value over 24 hours. A lagoon high at or before the residual keeps the measured surge. Twenty-four hours later only the forecast remains. A straight line is used because the next day's high is about that far out, and it does not invent a second time scale. If the live residual is missing, the forecast is used on its own, or the term is 0 when the forecast is missing too. If ETSS is missing and `surge_persist_without_etss` is true, the latest live non-IB surge is held steady instead of fading to zero, and the page says so. Set that flag to `false` to restore the fade to zero. A failed feed does not stop the build.

On 30 Nov 2026 the published model, without surge, gave **13.16 ft** for the 10:27 AM PST high. Seattle's hour ending 18:30 UTC had a residual of 1.84 ft and a gauge pressure of 990.1 mb, so the inverse barometer was 0.76 ft and the non-IB surge was 1.08 ft. That high is inside the residual hour, so the blend does not yet move toward ETSS. Adding 1.08 ft gives **14.25 ft**.

The Skagit height for a future high tide is the [National Water Prediction Service](https://api.water.noaa.gov/nwps/v1/gauges/MVEW1/stageflow) forecast for gauge `MVEW1` at the lagoon high when the forecast covers that time. Otherwise the page uses the current USGS reading and says so.

### Calibration offset

`height_offset_ft` in `config.json` is **−0.3 ft**. It is added to the predicted actual height after the tide, pressure, wind, river, and surge terms. Piling steps (lowest step 10.4 ft), inches below the berm (`berm.crest_ft` 15.55 ft), flood flags (14.0 ft likely, 15.0 ft photographed), and `latest.json` all use that adjusted height. The two photographed-flood hindcasts stay on the original formula without this live calibration.

### Flood flag

Both photographed floods (15 Nov 2021, 3:02 PM, and 27 Dec 2022, 8:45 AM) left **5 of 10** piling steps showing, which the owner recorded as **15.0 ft**. On the calibrated scale, the lowest step is about a 10.4 ft tide and the steps are about a foot apart, so 5 steps showing is **15.4 ft**.

`likely_flood_ft` in `config.json` is **14.0 ft**: one foot below those photos, because the water was already over the berm and the formula only roughly fits. The flag is a highlight on this page, not a warning from any agency.

### Berm

`berm.crest_ft` in `config.json` is the beachfront berm crest, **15.55 ft MLLW**. On 26 Dec 2026 at the 7:37 AM Coupeville high, the owner measured the crest 12 inches above the open water. Live Seattle and Port Townsend gauges put that open water near 14.5–14.6 ft MLLW, so the crest is stored as the midpoint 15.55 ft. Each high-tide card shows `(crest − predicted actual height) × 12` inches. Change `crest_ft` and run the daily workflow again if the berm is re-measured.

## Record a piling reading

Edit [`observations.csv`](observations.csv). One row per photo:

```csv
observed_at,steps_showing,actual_height_ft,notes
2026-10-21T15:10:00-07:00,8,,"Water around the 8th step. Count from the top."
```

- `observed_at` is Pacific time. Include the offset (`-07:00` in summer, `-08:00` in winter) so the comparison lands on the right high tide.
- `steps_showing` is how many of the 10 steps are still above the water.
- `actual_height_ft` can be left blank. The page then uses the owner's scale: height = 10.4 ft + (10 − steps) × 1 ft. You can also type the height yourself.
- Commit the file to `main` (or use the edit link on the page), then run **Daily forecast** from the Actions tab. The next scheduled run will pick it up if you don't run it by hand.

The comparison uses a hindcast for the two historical photos, and `data/history.csv` for any later reading. That log has one row per high tide per day: the predicted tide, pressure, wind, river height, each adjustment, and the predicted actual height.

## Daily update

[`.github/workflows/daily-forecast.yml`](.github/workflows/daily-forecast.yml) publishes overnight so the page is ready by morning. GitHub often starts a scheduled job hours late, or skips it, so there are three chances. All times are UTC:

- `15 8 * * *` is 12:15 AM PST and 1:15 AM PDT. This is the primary run, just after local midnight.
- `15 10 * * *` is 2:15 AM PST and 3:15 AM PDT.
- `15 12 * * *` is 4:15 AM PST and 5:15 AM PDT.

The forecast day is the America/Los_Angeles date, not the runner's UTC date. A run at 12:15 AM Pacific therefore includes that day's high tides and the following days, the same window as a daytime run.

A scheduled run reads the live `version.json` on GitHub Pages, not only the copy in git. If that live file is already today's Pacific date, the job exits successfully and does not rebuild or redeploy. If git already has today's forecast but the live page does not, the job deploys the committed `site/` folder without fetching the feeds again. That covers a forecast whose commit succeeded and whose Pages deploy did not. **Run workflow** always rebuilds and deploys, and that manual run still replaces the day's rows in the history log.

The job fetches the feeds, rebuilds `site/index.html`, writes that day's rows to `data/history.csv` and `data/history.jsonl`, commits the result, and deploys the `site/` folder with GitHub Pages.

A browser left open on the page reloads itself after that publish. It requests the small `version.json` file every few minutes, and again when the tab becomes visible, using a new address each time so GitHub Pages' cache cannot keep serving the previous timestamp. When the timestamp in that file differs from the page, the browser loads the new forecast. The last-updated time is shown under the title and in the footer. The check pauses while the tab is in the background.

No API keys are required.

### Turn the page on

The workflow has to be on `main`, and Pages has to use the Actions source. In the repository:

**Settings → Pages → Build and deployment → Source: GitHub Actions**

Then open **Actions → Daily forecast → Run workflow**. The live URL is printed on that run and is [https://daregreatly1.github.io/madrona-tides/](https://daregreatly1.github.io/madrona-tides/).

If the “Commit the forecast history” step fails and says the token cannot push, set **Settings → Actions → General → Workflow permissions → Read and write permissions** and run the workflow again. The page can still deploy without that step; the history file in the repo will not update until the push is allowed.

## Backtest

`python scripts/backtest.py` rebuilds [`data/backtest.json`](data/backtest.json) from NOAA predictions, the Ault Field / KNUW hourly archive (Iowa Environmental Mesonet), and the USGS gauge. Those historical hours stay on KNUW, the closest official station. The page recomputes both events with the current coefficients. The forecast on the main page is separate: it uses the beach coordinates.

The owner's spreadsheet and the retrieved observations are both shown. With the original coefficients:

| Event | What was used | Estimate | Photographed | Estimate − photo |
| --- | --- | --- | --- | --- |
| 15 Nov 2021, 3:02 PM | Owner's sheet: tide 11.50 ft, 997.63 mb, west 48 mph, Skagit 33.93 ft | 15.00 ft | 15.0 ft | 0.00 ft |
| 15 Nov 2021 | NOAA high 11.70 ft at 2:31 PM; KNUW at 2:56 PM was 1005.0 mb and 45 mph from 260°; USGS at 3:00 PM was 33.66 ft and about 101,000 cfs | 14.80 ft | 15.0 ft | −0.20 ft |
| 27 Dec 2022, 8:45 AM | Owner's sheet: tide 12.90 ft, 977.31 mb, SSE 30 mph, Skagit 24.97 ft | 14.57 ft | 15.0 ft | −0.43 ft |
| 27 Dec 2022 | NOAA high 13.03 ft at 8:56 AM; KNUW at 8:53 AM was 978.0 mb and 26 mph from 140° (no westerly component); USGS at 8:45 AM was 24.95 ft and about 52,200 cfs | 14.68 ft | 15.0 ft | −0.32 ft |

November lines up with the owner's own inputs because those inputs, run through the written rules, add up to the 3.50 ft gap between the sheet's tide and the 15 ft piling. December does not: pressure and the river explain about 1.68 ft, and a SSE wind adds nothing under the westerly-component rule, leaving about 5 inches unaccounted for. The owner's tide column is also a bit below the NOAA high (11.50 vs 11.70, and 12.90 vs 13.03). The retrieved rows are the fairer check, because they do not reuse the numbers already written into the sheet. On those rows the formula was 2 inches low in November and 4 inches low in December. The sheet's Skagit heights are close to USGS (33.93 vs 33.66 ft, and 24.97 vs 24.95 ft). The November pressure in the sheet, 997.63 mb, matches the late morning rather than 3 PM, when KNUW had already risen to 1005 mb.

These are the only two floods in the notes. A close result is not a calibration.

## Run it locally

Python 3.11 or newer. The scripts use only the standard library.

```bash
python scripts/test_model.py
python scripts/backtest.py
python scripts/build_site.py
```

Open `site/index.html`.

## Sources

- [NOAA CO-OPS tide predictions, station 9447929](https://tidesandcurrents.noaa.gov/noaatidepredictions.html?id=9447929)
- [NWS forecast grid for Madrona Beach](https://api.weather.gov/points/48.221356,-122.533162) (279 Alder St, Camano Island, WA 98282)
- [Ault Field (KNUW) observations](https://api.weather.gov/stations/KNUW/observations), about 11 miles from the beach, used for a lagoon high within two hours, as the held pressure when Open-Meteo is down, and for the historical backtest
- [Open-Meteo](https://open-meteo.com/) sea-level pressure at the beach when the NWS grid has none
- [NOAA Seattle 9447130](https://tidesandcurrents.noaa.gov/waterlevels.html?id=9447130) 6-minute water level, predictions, and air pressure for the live non-IB surge. Port Townsend 9444900 is the fallback.
- [ETSS](https://slosh.nws.noaa.gov/etsurge2.0/) surge forecast for station 9447130 (the `ss` series). Its pressure part is removed before it is added.
- [USGS 12200500](https://waterdata.usgs.gov/monitoring-location/12200500/), Skagit River near Mount Vernon
- [NWS river forecast MVEW1](https://water.noaa.gov/gauges/mvew1)
- Historical Ault Field wind and pressure for the backtest: Iowa Environmental Mesonet ASOS archive, station NUW
