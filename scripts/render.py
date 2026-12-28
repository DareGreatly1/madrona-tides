"""Render the static Madrona Beach page."""

from __future__ import annotations

import html
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import model

PACIFIC = ZoneInfo("America/Los_Angeles")

DISCLAIMER_ROUGH = (
    "These are VERY rough estimates and should not be used to reduce "
    "your concern for your safety or property."
)
DISCLAIMER_INFO = (
    "This is for informational purposes only. Do not make decisions based on this data."
)

# GitHub Pages caches files for about ten minutes and often ignores
# Cache-Control on the request. A new query string is a different cache
# key, so this poll reads the live version.json instead of yesterday's copy.
REFRESH_SCRIPT = """
<script>
(function () {
  var POLL_MS = 180000;
  var meta = document.querySelector('meta[name="forecast-generated-at"]');
  var current = meta ? meta.getAttribute("content") : "";
  var note = document.getElementById("refresh-note");
  var timer = null;

  function setNote(text) {
    if (note) note.textContent = text;
  }

  function check() {
    if (document.visibilityState === "hidden") return;
    fetch("version.json?t=" + Date.now(), {
      cache: "no-store",
      headers: { "Accept": "application/json" }
    }).then(function (response) {
      if (!response.ok) throw new Error(String(response.status));
      return response.json();
    }).then(function (data) {
      var published = data && data.generated_at;
      if (!published || published === current) {
        setNote("This page checks for the morning update every few minutes.");
        var here = new URL(window.location.href);
        if (here.searchParams.has("v")) {
          here.searchParams.delete("v");
          history.replaceState(null, "", here.pathname + here.search + here.hash);
        }
        return;
      }
      var now = Date.now();
      var previous = Number(sessionStorage.getItem("madrona-tide-reload-at") || 0);
      if (previous && now - previous < 45000) return;
      sessionStorage.setItem("madrona-tide-reload-at", String(now));
      setNote("A new forecast is published. Refreshing.");
      var next = new URL(window.location.href);
      next.searchParams.set("v", String(published) + "-" + now);
      window.location.replace(next.toString());
    }).catch(function () {
      setNote("Could not check for a new forecast. Trying again shortly.");
    });
  }

  function start() {
    if (timer !== null) return;
    timer = setInterval(check, POLL_MS);
  }

  function stop() {
    if (timer === null) return;
    clearInterval(timer);
    timer = null;
  }

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") {
      stop();
    } else {
      check();
      start();
    }
  });
  window.addEventListener("pageshow", function (event) {
    if (event.persisted) check();
  });
  if (document.visibilityState !== "hidden") start();
  setTimeout(check, 4000);
})();
</script>
"""

# If a published page is missing the berm line, fill it from the
# configured crest and the predicted actual height. A latest.json
# without inches_below_berm still works: the height is enough.
BERM_SCRIPT = """
<script>
(function () {
  var meta = document.querySelector('meta[name="berm-crest-ft"]');
  var crest = meta ? Number(meta.getAttribute("content")) : NaN;

  function nearestInch(inches) {
    return inches >= 0 ? Math.floor(inches + 0.5) : -Math.floor(-inches + 0.5);
  }

  function phrase(inches) {
    var rounded = nearestInch(inches);
    if (rounded > 0) return rounded + " in below berm";
    if (rounded < 0) return Math.abs(rounded) + " in above berm";
    return "0 in below berm (at berm)";
  }

  function inchesFromHeight(actual) {
    if (!isFinite(crest) || !isFinite(actual)) return null;
    return (crest - actual) * 12;
  }

  function storedInches(tide) {
    if (!tide) return null;
    if (tide.inches_below_berm !== undefined && tide.inches_below_berm !== null && tide.inches_below_berm !== "") {
      var stored = Number(tide.inches_below_berm);
      return isFinite(stored) ? stored : null;
    }
    if (tide.predicted_actual_ft === undefined || tide.predicted_actual_ft === null || tide.predicted_actual_ft === "") {
      return null;
    }
    return inchesFromHeight(Number(tide.predicted_actual_ft));
  }

  function fillCard(card, inches) {
    if (inches === null || !isFinite(inches) || card.querySelector(".berm")) return;
    var label = card.querySelector(".actual-label");
    if (!label) return;
    var line = document.createElement("p");
    line.className = "berm";
    line.textContent = phrase(inches);
    label.parentNode.insertBefore(line, label.nextSibling);
    var rows = card.querySelectorAll("dl div");
    var last = rows.length ? rows[rows.length - 1] : null;
    var lastLabel = last && last.querySelector("dt") ? last.querySelector("dt").textContent : "";
    if (lastLabel === "Piling steps") {
      var row = document.createElement("div");
      var term = document.createElement("dt");
      var detail = document.createElement("dd");
      term.textContent = "Berm";
      detail.textContent = phrase(inches);
      row.appendChild(term);
      row.appendChild(detail);
      last.parentNode.appendChild(row);
    }
  }

  function fillTilesFromHeights() {
    document.querySelectorAll(".day-tile").forEach(function (tile) {
      if (tile.querySelector(".day-berm")) return;
      var height = tile.querySelector(".day-height");
      var actual = height ? parseFloat(height.textContent) : NaN;
      var inches = inchesFromHeight(actual);
      if (inches === null) return;
      var line = document.createElement("p");
      line.className = "day-berm";
      line.textContent = phrase(inches);
      height.parentNode.insertBefore(line, height.nextSibling);
    });
  }

  function fillCardsFromHeights() {
    document.querySelectorAll("article.tide").forEach(function (card) {
      var actualEl = card.querySelector(".actual");
      var actual = actualEl ? parseFloat(actualEl.textContent) : NaN;
      fillCard(card, inchesFromHeight(actual));
    });
  }

  function fillFromLatest(payload) {
    var tides = (payload && payload.tides) || [];
    var cards = document.querySelectorAll("article.tide");
    for (var i = 0; i < cards.length && i < tides.length; i++) {
      fillCard(cards[i], storedInches(tides[i]));
    }
  }

  fillTilesFromHeights();
  fillCardsFromHeights();
  fetch("latest.json?t=" + Date.now(), {
    cache: "no-store",
    headers: { "Accept": "application/json" }
  }).then(function (response) {
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  }).then(fillFromLatest).catch(function () {});
})();
</script>
"""


def version_payload(generated_at: datetime, run_date: str) -> dict:
    """Tiny file the open page polls. Keep it separate from latest.json."""
    return {
        "generated_at": generated_at.isoformat(),
        "run_date": run_date,
    }


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def fmt_ft(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f} ft"


def fmt_in(value: float | None) -> str:
    if value is None:
        return "—"
    if abs(value) < 0.05:
        return "0 in"
    sign = "+" if value > 0 else "−"
    return f"{sign}{abs(value):.1f} in"


def fmt_signed_ft(value: float | None) -> str:
    if value is None:
        return "—"
    sign = "+" if value > 0 else "−" if value < 0 else ""
    return f"{sign}{abs(value):.2f} ft"


def as_pacific(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment
    return moment.astimezone(PACIFIC)


def fmt_when(moment: datetime) -> str:
    moment = as_pacific(moment)
    hour = moment.strftime("%I").lstrip("0") or "0"
    clock = f"{hour}:{moment.strftime('%M %p')}"
    zone = moment.tzname() or ""
    return f"{moment.strftime('%A, %B')} {moment.day} · {clock} {zone}".strip()


def fmt_short(moment: datetime) -> str:
    moment = as_pacific(moment)
    hour = moment.strftime("%I").lstrip("0") or "0"
    return f"{moment.strftime('%b')} {moment.day}, {hour}:{moment.strftime('%M %p')}"


def fmt_clock(moment: datetime) -> str:
    moment = as_pacific(moment)
    hour = moment.strftime("%I").lstrip("0") or "0"
    return f"{hour}:{moment.strftime('%M %p')}"


def shown_high_time(tide: dict, lag_minutes: int = 0) -> datetime:
    """Lagoon time when the page is shifted, otherwise the open-water time."""
    if tide.get("lagoon_time") is not None:
        return tide["lagoon_time"]
    when = tide["time"]
    minutes = int(lag_minutes or 0)
    if minutes:
        return when + timedelta(minutes=minutes)
    return when


def day_peaks(tides: list[dict], lag_minutes: int = 0) -> list[dict]:
    """One tide per Pacific calendar day: the highest predicted actual height.

    The day is the lagoon day when a lag is set, so a late open-water high
    can fall on the next tile after the 85-minute shift.
    """
    grouped: dict = {}
    for tide in tides:
        when = as_pacific(shown_high_time(tide, lag_minutes))
        grouped.setdefault(when.date(), []).append(tide)
    peaks = []
    for day in sorted(grouped):
        choices = [tide for tide in grouped[day] if tide.get("predicted_actual_ft") is not None]
        peak = max(choices, key=lambda tide: tide["predicted_actual_ft"]) if choices else None
        peaks.append({"date": day, "tide": peak})
    return peaks


# Yellow starts here. Red starts at the flood line (14.0 ft in config).
YELLOW_TIDE_FT = 13.5


def tide_band(actual: float | None, flood_ft: float) -> str:
    """green below 13.5, yellow up to the flood line, red at or above it."""
    if actual is None:
        return ""
    if actual >= flood_ft:
        return "red"
    if actual >= YELLOW_TIDE_FT:
        return "yellow"
    return "green"


def tide_berm_inches(tide: dict, cfg: dict) -> float | None:
    """Use the stored inches when present; otherwise compute from the high."""
    stored = tide.get("inches_below_berm")
    if stored is not None and stored != "":
        return float(stored)
    actual = tide.get("predicted_actual_ft")
    if actual is None or actual == "":
        return None
    return model.inches_below_berm(float(actual), cfg)


def berm_line(tide: dict, cfg: dict, css_class: str = "berm") -> str:
    inches = tide_berm_inches(tide, cfg)
    if inches is None:
        return ""
    return f'<p class="{css_class}">{esc(model.berm_phrase(inches))}</p>'


def day_row(tides: list[dict], flood_ft: float, lag_minutes: int = 0, cfg: dict | None = None) -> str:
    peaks = day_peaks(tides, lag_minutes)
    if not peaks:
        return ""
    tiles = []
    for item in peaks:
        day = item["date"]
        tide = item["tide"]
        weekday = day.strftime("%A")
        date_label = f"{day.strftime('%b')} {day.day}"
        if tide is None:
            tiles.append(
                f'<article class="day-tile" role="listitem">'
                f'<p class="day-name">{esc(weekday)}</p>'
                f'<p class="day-date">{esc(date_label)}</p>'
                f'<p class="day-height">—</p>'
                f'<p class="day-time">No estimate</p>'
                f"</article>"
            )
            continue
        when = as_pacific(shown_high_time(tide, lag_minutes))
        open_water = as_pacific(tide["time"])
        actual = tide["predicted_actual_ft"]
        band = tide_band(actual, flood_ft)
        kind = "day-tile level-red flood" if band == "red" else f"day-tile level-{band}"
        if int(lag_minutes or 0):
            time_html = (
                f'<time class="day-time" datetime="{esc(when.isoformat())}">Lagoon high {esc(fmt_clock(when))}</time>'
                f'<p class="open-water">open water {esc(fmt_clock(open_water))}</p>'
            )
        else:
            time_html = (
                f'<time class="day-time" datetime="{esc(when.isoformat())}">{esc(fmt_clock(when))}</time>'
            )
        tiles.append(
            f'<article class="{kind}" role="listitem">'
            f'<p class="day-name">{esc(weekday)}</p>'
            f'<p class="day-date">{esc(date_label)}</p>'
            f'<p class="day-height">{esc(fmt_ft(actual))}</p>'
            f"{'' if cfg is None else berm_line(tide, cfg, 'day-berm')}"
            f"{time_html}"
            f"</article>"
        )
    return (
        '<div class="day-row" role="list" aria-label="Highest predicted tide each day">'
        + "".join(tiles)
        + "</div>"
    )


def fmt_num(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def steps_phrase(steps: float | None, cfg: dict) -> str:
    if steps is None:
        return "—"
    count = cfg["pilings"]["step_count"]
    if steps > count + 0.05:
        return f"water below the lowest step (all {count} showing)"
    if steps < -0.05:
        return "water above the top step"
    shown = max(0.0, steps)
    return f"about {shown:.1f} of {count} steps showing"


def meter(actual: float | None, threshold: float, scale: float = 16.0) -> str:
    if actual is None:
        return ""
    percent = max(0.0, min(100.0, actual / scale * 100.0))
    mark = max(0.0, min(100.0, threshold / scale * 100.0))
    return (
        f'<div class="meter" aria-hidden="true">'
        f'<span class="meter-fill" style="width:{percent:.1f}%"></span>'
        f'<span class="meter-mark" style="left:{mark:.1f}%"></span>'
        f"</div>"
    )


def tide_card(tide: dict, cfg: dict, featured: bool = False) -> str:
    actual = tide.get("predicted_actual_ft")
    flood = bool(tide.get("likely_flood"))
    classes = "card tide"
    if featured:
        classes += " featured"
    if flood:
        classes += " flood"
    if tide.get("passed"):
        classes += " passed"
    status = ""
    if tide.get("incomplete"):
        status = '<p class="status incomplete">Incomplete. A source was missing, so this is not a full estimate.</p>'
    elif flood:
        status = '<p class="status flood-label">Likely flooding on this rough scale.</p>'
    elif tide.get("passed"):
        status = '<p class="status quiet">Already passed.</p>'
    else:
        status = '<p class="status quiet">Below the flood flag.</p>'

    wind_detail = "—"
    if tide.get("wind_mph") is not None:
        gust = ""
        if tide.get("wind_gust_mph") is not None:
            gust = f", gusts {tide['wind_gust_mph']:.0f} mph"
        westerly = tide.get("westerly_mph")
        westerly_text = "—" if westerly is None else f"{westerly:.0f} mph"
        source = tide.get("wind_source") or ""
        wind_detail = (
            f"{tide['wind_mph']:.0f} mph from {esc(tide.get('wind_compass'))} "
            f"({tide['wind_dir_deg']:.0f}°){gust}. "
            f"Westerly part {westerly_text}."
            + (f" {esc(source)}" if source else "")
        )
    river_detail = "—"
    if tide.get("river_ft") is not None:
        river_detail = f"{tide['river_ft']:.2f} ft · {esc(tide.get('river_source'))}"

    lag_minutes = int(cfg.get("lagoon_lag_minutes") or 0)
    shown = shown_high_time(tide, lag_minutes)
    if lag_minutes:
        when_line = f"Lagoon high {fmt_when(shown)}"
        open_line = f'<p class="fine open-water">open water {esc(fmt_clock(tide["time"]))}</p>'
    else:
        when_line = fmt_when(tide["time"])
        open_line = ""

    return f"""
<article class="{classes}">
  <p class="when">{esc(when_line)}</p>
  {open_line}
  <p class="actual">{esc(fmt_ft(actual))}</p>
  <p class="actual-label">predicted actual height</p>
  {berm_line(tide, cfg)}
  {meter(actual, cfg['flood']['likely_flood_ft'])}
  {status}
  <dl>
    <div><dt>NOAA predicted tide</dt><dd>{esc(fmt_ft(tide.get('predicted_tide_ft')))}</dd></div>
    <div><dt>Pressure</dt><dd>{esc(fmt_in(tide.get('pressure_adjust_in')))}<span>{esc(fmt_num(tide.get('pressure_mb'), 1))} mb · {esc(tide.get('pressure_source'))}</span></dd></div>
    <div><dt>Westerly wind</dt><dd>{esc(fmt_in(tide.get('wind_adjust_in')))}<span>{wind_detail}</span></dd></div>
    <div><dt>Skagit River</dt><dd>{esc(fmt_in(tide.get('river_adjust_in')))}<span>{river_detail}</span></dd></div>
    {'' if not cfg.get('surge_enabled') else f'<div><dt>Surge</dt><dd>{esc(fmt_signed_ft(tide.get("surge_ft")))}<span>{esc(tide.get("surge_source") or "")}</span></dd></div>'}
    {'' if not tide.get('height_offset_ft') else f'<div><dt>Calibration</dt><dd>{esc(fmt_signed_ft(tide.get("height_offset_ft")))}<span>Applied to the predicted actual height after the other terms.</span></dd></div>'}
    <div><dt>Piling steps</dt><dd>{esc(steps_phrase(tide.get('steps_showing'), cfg))}</dd></div>
    <div><dt>Berm</dt><dd>{esc(model.berm_phrase(tide_berm_inches(tide, cfg)))}</dd></div>
  </dl>
</article>
"""


def formula_block(result: dict) -> str:
    return (
        "<ul class=\"parts\">"
        f"<li>Tide {esc(fmt_ft(result['predicted_tide_ft']))}</li>"
        f"<li>Pressure {esc(fmt_in(result['pressure_adjust_in']))} ({esc(fmt_num(result['pressure_mb'], 1))} mb)</li>"
        f"<li>Wind {esc(fmt_in(result['wind_adjust_in']))} "
        f"({esc(fmt_num(result['westerly_mph'], 0))} mph westerly, from {esc(result['wind_compass'])})</li>"
        f"<li>Skagit {esc(fmt_in(result['river_adjust_in']))} (gauge {esc(fmt_ft(result['river_ft']))})</li>"
        f"<li><strong>Estimate {esc(fmt_ft(result['predicted_actual_ft']))}</strong></li>"
        "</ul>"
    )


def backtest_section(backtest: dict | None, cfg: dict) -> str:
    if not backtest:
        return "<section><h2>Past floods</h2><p>No backtest file has been generated yet.</p></section>"
    observation = cfg["weather"]["observation"]
    obs_name = f"{observation['short_label']} ({observation['station_id']})"
    cards = []
    for event in backtest.get("events") or []:
        owner = event["owner_inputs"]
        retrieved = event["retrieved"]
        owner_now = model.apply_formula(
            owner["predicted_tide_ft"], owner["pressure_mb"], owner["wind_mph"],
            owner["wind_dir_deg"], owner["river_ft"], cfg, apply_height_offset=False,
        )
        retrieved_now = model.apply_formula(
            retrieved["predicted_tide_ft"], retrieved["pressure_mb"], retrieved["wind_mph"],
            retrieved["wind_dir_deg"], retrieved["river_ft"], cfg, apply_height_offset=False,
        )
        observed = event["observed_height_ft"]
        cards.append(f"""
<article class="card event">
  <h3>{esc(event['label'])}</h3>
  <p>{esc(event['narrative'])}</p>
  <figure>
    <img src="{esc(event['image'])}" alt="Piling photo from {esc(event['label'])} used to read the actual tide.">
    <figcaption>Reference photo from the owner's notes. The spreadsheet reads this as {esc(event['observed_steps'])} steps showing, {esc(fmt_ft(observed))}.</figcaption>
  </figure>
  <h4>Using the numbers in the owner's spreadsheet</h4>
  <p class="fine">Tide {esc(fmt_ft(owner['predicted_tide_ft']))}, pressure {esc(fmt_num(owner['pressure_mb'], 2))} mb ({esc(owner['pressure_inhg'])} inHg), wind {esc(owner['wind_text'])}, Skagit {esc(fmt_ft(owner['river_ft']))}.</p>
  {formula_block(owner_now)}
  <p>Photographed height {esc(fmt_ft(observed))}. Estimate minus photographed height: <strong>{esc(fmt_signed_ft(owner_now['predicted_actual_ft'] - observed))}</strong>.</p>
  <h4>Using data retrieved for that hour</h4>
  <p class="fine">NOAA high at {esc(fmt_short(datetime.fromisoformat(retrieved['tide_time'])))} was {esc(fmt_ft(retrieved['predicted_tide_ft']))}. {esc(obs_name)} at {esc(fmt_short(datetime.fromisoformat(retrieved['weather_time'])))}: sea-level pressure {esc(fmt_num(retrieved['pressure_mb'], 1))} mb, wind {esc(fmt_num(retrieved['wind_mph'], 0))} mph from {esc(model.compass(retrieved['wind_dir_deg']))} ({esc(fmt_num(retrieved['wind_dir_deg'], 0))}°). USGS gauge {esc(fmt_ft(retrieved['river_ft']))}{('' if retrieved.get('river_cfs') is None else ', about ' + format(retrieved['river_cfs'], ',.0f') + ' cfs')}.</p>
  {formula_block(retrieved_now)}
  <p>Photographed height {esc(fmt_ft(observed))}. Estimate minus photographed height: <strong>{esc(fmt_signed_ft(retrieved_now['predicted_actual_ft'] - observed))}</strong>.</p>
</article>
""")
    return f"""
<section id="backtest">
  <h2>The two photographed floods</h2>
  <p>{esc(backtest.get('observed_height_note') or '')} A negative difference means the formula came in low. These two days are the only floods the formula was built from, so a close result is a check that the arithmetic matches the notes, not proof that the next storm will match.</p>
  {''.join(cards)}
</section>
"""


def as_float(value):
    if value is None or value == "":
        return None
    return float(value)


def observation_rows(observations: list[dict], history: list[dict], backtest: dict | None, cfg: dict) -> str:
    backtest_by_id = {}
    if backtest:
        for event in backtest.get("events") or []:
            backtest_by_id[event["photo_time"]] = event
    rows = []
    if not observations:
        return "<p>No readings in observations.csv yet.</p>"
    for obs in observations:
        when = obs["observed_at"]
        predicted = None
        source = "No stored forecast for that high tide yet."
        matched_event = backtest_by_id.get(when.isoformat())
        if matched_event is None:
            # Match on the clock time even if the offset formatting differs.
            for event in (backtest or {}).get("events") or []:
                event_time = datetime.fromisoformat(event["photo_time"])
                if abs((event_time - when).total_seconds()) < 60:
                    matched_event = event
                    break
        if matched_event:
            retrieved = matched_event["retrieved"]
            result = model.apply_formula(
                retrieved["predicted_tide_ft"], retrieved["pressure_mb"], retrieved["wind_mph"],
                retrieved["wind_dir_deg"], retrieved["river_ft"], cfg, apply_height_offset=False,
            )
            predicted = result["predicted_actual_ft"]
            obs = cfg["weather"]["observation"]
            source = (
                f"Hindcast from NOAA, {obs['short_label']} ({obs['station_id']}), and USGS for that hour."
            )
        else:
            best = None
            best_key = None
            for run in history:
                for tide in run.get("tides") or []:
                    tide_time = datetime.fromisoformat(tide["high_tide_time"])
                    gap = abs((tide_time - when).total_seconds())
                    if gap > 6 * 3600 or tide.get("predicted_actual_ft") is None:
                        continue
                    same_day = run.get("run_date") == tide_time.astimezone(when.tzinfo).date().isoformat()
                    key = (0 if same_day else 1, gap)
                    if best_key is None or key < best_key:
                        best_key = key
                        best = tide
            if best is not None:
                predicted = as_float(best.get("predicted_actual_ft"))
                source = f"Forecast stored for the {fmt_short(datetime.fromisoformat(best['high_tide_time']))} high tide."
        diff = None if predicted is None or obs.get("actual_height_ft") is None else predicted - obs["actual_height_ft"]
        rows.append(f"""
<tr>
  <td>{esc(fmt_when(when))}</td>
  <td>{esc(obs.get('steps_showing') if obs.get('steps_showing') is not None else '—')}</td>
  <td>{esc(fmt_ft(obs.get('actual_height_ft')))}</td>
  <td>{esc(fmt_ft(predicted))}<span class="fine">{esc(source)}</span></td>
  <td>{esc(fmt_signed_ft(diff))}</td>
</tr>
""")
    return f"""
<div class="table-wrap">
<table>
  <thead>
    <tr><th>Observed</th><th>Steps</th><th>Height</th><th>Predicted actual</th><th>Predicted − observed</th></tr>
  </thead>
  <tbody>
    {''.join(rows)}
  </tbody>
</table>
</div>
"""


def learned_callout() -> str:
    """Owner-approved write-up of lagoon timing, berm overtopping, and flood examples."""
    return """
  <section class="learned" id="learned">
    <h2>What We Learned About Madrona Beach Tides and Lagoon Flooding</h2>
    <p>Over the past few weeks of matching piling photos, lagoon shed marks, and NOAA tide gauges against our forecast model, a clear picture has emerged of how water moves into the lagoon—and when real flooding starts.</p>
    <p><strong>Normal high tides: delayed and about a foot lower</strong></p>
    <p>On a typical high tide, water enters the lagoon slowly enough that the lagoon peaks about <strong>85 minutes after</strong> the open-water high tide and finishes roughly <strong>1 foot lower</strong> than open water. For example, on December 26, open water peaked around 14.5 ft MLLW (12 inches below the top of the beach berm), while the lagoon peaked about 85 minutes later at roughly 13.4 ft MLLW—well below the surveyed downstairs floor at 16.0 ft MLLW.</p>
    <p><strong>When the berm tops: faster, higher flooding</strong></p>
    <p>That natural 1-foot cushion depends on the beach berm holding back the open water. From our December 26 measurement, the top of the berm sits at roughly <strong>15.55 ft MLLW</strong>. Once open water rises over the berm, water no longer trickles in through the normal path—it spills straight over the crest into the lagoon. That lets the lagoon fill much faster and climb higher than the usual ~1-foot dampened peak, which is when water can quickly close the gap toward the <strong>16.0 ft MLLW</strong> downstairs floor.</p>
    <p><strong>Examples of when the berm could be topped</strong></p>
    <ul>
      <li><strong>A winter king tide plus moderate storm surge:</strong> A ~13.6–14.0 ft astronomical high tide (common in late December and January) paired with 1.8–2.0 ft of storm surge from a Puget Sound low-pressure system puts open water at 15.4–16.0 ft MLLW—right at or over the berm.</li>
      <li><strong>A strong high tide plus a deep storm and westerly winds:</strong> Even if the still-water level only reaches ~15.0–15.5 ft MLLW during a deep low-pressure system, strong onshore westerly winds and wave run-up can push water over the 15.55 ft berm crest and rapidly add volume to the lagoon.</li>
      <li><strong>Back-to-back storm tides with high Skagit River flow:</strong> When heavy Skagit River runoff is already lifting local water levels and consecutive high tides keep the lagoon from fully draining between cycles, any overtopping during the second peak leaves much less room before water reaches the house.</li>
    </ul>
  </section>
"""


def render_page(context: dict) -> str:
    cfg = context["config"]
    tides = context["tides"]
    upcoming = [tide for tide in tides if not tide.get("passed")]
    featured = upcoming[0] if upcoming else (tides[-1] if tides else None)
    cards = []
    for tide in tides:
        cards.append(tide_card(tide, cfg, featured=featured is tide))
    current = context.get("current") or {}
    knuw = current.get("knuw") or {}
    usgs = current.get("usgs") or {}
    warnings = context.get("warnings") or []
    warning_html = ""
    if warnings:
        items = "".join(f"<li>{esc(item)}</li>" for item in warnings)
        warning_html = f'<ul class="warnings">{items}</ul>'
    repo = cfg.get("repository", "DareGreatly1/madrona-tides")
    edit_url = f"https://github.com/{repo}/edit/main/observations.csv"
    generated = context["generated_at"]
    station = context.get("station_name") or cfg["tide"]["station_id"]
    flood_ft = cfg["flood"]["likely_flood_ft"]
    photo_ft = cfg["flood"]["photographed_flood_ft"]
    per_mb = cfg["pressure"]["inches_per_mb"]
    reference = cfg["pressure"]["reference_mb"]
    per_10 = cfg["wind"]["inches_per_10_mph"]
    per_foot = cfg["river"]["inches_per_foot_above_baseline"]
    baseline = cfg["river"]["baseline_ft"]
    flood_stage = cfg["river"]["flood_stage_ft"]
    offset_ft = model.height_offset_ft(cfg)
    inputs_at = str(cfg.get("evaluate_inputs_at") or "open_water_high")
    lag_minutes = int(cfg.get("lagoon_lag_minutes") or 0)

    forecast = cfg["weather"]["forecast"]
    observation = cfg["weather"]["observation"]
    source_line = f"Forecast at {forecast['label']}, observations from {observation['short_label']}."
    knuw_bits = f"Latest {observation['short_label']} observation was not available."
    if knuw.get("time"):
        wind = "calm" if not knuw.get("wind_mph") else (
            f"{knuw['wind_mph']:.0f} mph from {knuw.get('wind_compass') or 'an unknown direction'}"
        )
        pressure = fmt_num(knuw.get("pressure_mb"), 1)
        distance = observation.get("distance_note") or ""
        knuw_bits = (
            f"Observations from {observation['short_label']} ({observation['station_id']}) "
            f"at {fmt_short(knuw['time'])}: sea-level pressure {pressure} mb, wind {wind}. {distance}"
        )
    river_bits = "Current Skagit gauge reading was not available."
    if usgs.get("stage_ft") is not None:
        flow = ""
        if usgs.get("flow_cfs") is not None:
            flow = f", {usgs['flow_cfs']:,.0f} cfs"
        river_bits = (
            f"Skagit at Mount Vernon {usgs['stage_ft']:.2f} ft{flow} "
            f"at {fmt_short(usgs['time'])}. Flood stage is {flood_stage:.0f} ft."
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Madrona Beach high tide</title>
<meta name="description" content="A rough daily estimate of the actual high tide at Madrona Beach, Camano Island, Washington.">
<meta name="forecast-generated-at" content="{esc(generated.isoformat())}">
<meta name="berm-crest-ft" content="{esc('' if model.berm_crest_ft(cfg) is None else model.berm_crest_ft(cfg))}">
<style>
:root {{
  --bg: #f3f0e8;
  --card: #fffdf8;
  --ink: #1d2430;
  --muted: #5e6874;
  --line: #e3dcd0;
  --water: #1c4d5e;
  --flood-bg: #fff0e4;
  --flood: #8d3412;
  --warn-bg: #fff6df;
  --warn: #6d3d10;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font: 17px/1.5 "Iowan Old Style", Palatino, "Palatino Linotype", Georgia, serif;
}}
main {{
  max-width: 42rem;
  margin: 0 auto;
  padding: 1rem 1rem 3rem;
}}
h1, h2, h3, h4 {{ font-weight: 600; line-height: 1.2; }}
h1 {{ font-size: 2rem; margin: 0.2rem 0; }}
h2 {{ font-size: 1.4rem; margin: 2rem 0 0.6rem; }}
h3 {{ margin: 0 0 0.4rem; font-size: 1.2rem; }}
h4 {{ margin: 1rem 0 0.3rem; font-size: 1rem; }}
p {{ margin: 0.5rem 0; }}
a {{ color: var(--water); }}
.banner {{
  background: var(--warn-bg);
  color: var(--warn);
  border: 2px solid #e2c48a;
  border-radius: 12px;
  padding: 0.9rem 1rem;
  margin: 0 0 1rem;
}}
.banner strong {{ display: block; font-size: 1.05rem; margin-bottom: 0.25rem; }}
.learned {{
  background: #000000;
  color: #f3f3f3;
  border: 1px solid #2c2c2c;
  border-radius: 14px;
  padding: 1.35rem 1.4rem 1.2rem;
  margin: 0 0 1.15rem;
}}
.learned h2 {{
  color: #ffffff;
  font-size: 1.35rem;
  margin: 0 0 0.85rem;
  line-height: 1.25;
}}
.learned p {{
  color: #ececec;
  margin: 0.55rem 0;
}}
.learned strong {{
  color: #ffffff;
  font-weight: 700;
}}
.learned ul {{
  margin: 0.35rem 0 0.15rem;
  padding-left: 1.2rem;
  color: #ececec;
}}
.learned li {{
  margin: 0.55rem 0;
  color: #ececec;
}}
.learned li strong {{
  color: #ffffff;
}}
.lede {{ color: var(--muted); margin-top: 0; }}
.updated {{ margin: 0.15rem 0 0; font-weight: 600; }}
#refresh-note {{ margin-top: 0.1rem; }}
.day-row {{
  display: flex;
  flex-wrap: nowrap;
  gap: 0.55rem;
  overflow-x: auto;
  overscroll-behavior-x: contain;
  -webkit-overflow-scrolling: touch;
  scroll-snap-type: x mandatory;
  margin: 0 0 0.2rem;
  padding-bottom: 0.35rem;
}}
.day-tile {{
  flex: 0 0 8.75rem;
  scroll-snap-align: start;
  background: var(--card);
  border: 3px solid var(--line);
  border-radius: 14px;
  padding: 0.7rem 0.75rem 0.65rem;
}}
.day-tile.level-green {{
  border-color: #1f7a3a;
}}
.day-tile.level-yellow {{
  border-color: #c48a00;
}}
.day-tile.level-red {{
  background: var(--flood-bg);
  border-color: #b42318;
}}
.day-name {{ margin: 0; font-weight: 600; }}
.day-date, .day-time, .open-water {{ margin: 0; color: var(--muted); font-size: 0.92rem; }}
.open-water {{ font-size: 0.82rem; }}
.day-height {{
  margin: 0.35rem 0 0.1rem;
  font-size: 1.45rem;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}}
.day-berm {{
  margin: 0.1rem 0 0.15rem;
  color: var(--muted);
  font-size: 0.78rem;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}}
.card {{
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 1rem 1rem 0.8rem;
  margin: 0.8rem 0;
}}
.tide.featured {{ border-color: #b7c9c6; }}
.tide.flood {{ background: var(--flood-bg); border-color: #efc2a4; }}
.tide.passed {{ opacity: 0.78; }}
.when {{ margin: 0; color: var(--muted); }}
.actual {{
  font-size: 2.6rem;
  line-height: 1;
  margin: 0.35rem 0 0;
  letter-spacing: -0.03em;
  font-variant-numeric: tabular-nums;
}}
.featured .actual {{ font-size: 3.4rem; }}
.actual-label {{ margin: 0.2rem 0 0.15rem; color: var(--muted); }}
.berm {{
  margin: 0.1rem 0 0.55rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}}
.status {{ font-weight: 600; }}
.status.quiet {{ color: var(--muted); font-weight: 500; }}
.status.flood-label {{ color: var(--flood); }}
.status.incomplete {{ color: var(--flood); }}
dl {{ margin: 0.4rem 0 0; }}
dl div {{
  display: grid;
  grid-template-columns: 9.5rem 1fr;
  gap: 0.4rem;
  padding: 0.45rem 0;
  border-top: 1px solid var(--line);
}}
dt {{ color: var(--muted); }}
dd {{ margin: 0; }}
dd span, .fine {{
  display: block;
  color: var(--muted);
  font-size: 0.92rem;
}}
.meter {{
  position: relative;
  height: 0.55rem;
  background: #ece4d6;
  border-radius: 99px;
  margin: 0.3rem 0 0.7rem;
}}
.meter-fill {{
  display: block;
  height: 100%;
  background: var(--water);
  border-radius: 99px;
}}
.flood .meter-fill {{ background: var(--flood); }}
.meter-mark {{
  position: absolute;
  top: -0.2rem;
  width: 2px;
  height: 0.95rem;
  background: var(--flood);
}}
.warnings {{
  background: var(--flood-bg);
  border-radius: 12px;
  padding: 0.6rem 0.9rem 0.6rem 1.6rem;
}}
.table-wrap {{ overflow-x: auto; }}
table {{
  width: 100%;
  border-collapse: collapse;
  background: var(--card);
  font-size: 0.95rem;
}}
th, td {{
  text-align: left;
  vertical-align: top;
  padding: 0.55rem 0.45rem;
  border-bottom: 1px solid var(--line);
}}
th {{ color: var(--muted); font-weight: 600; }}
.parts {{ margin: 0.3rem 0 0.4rem; padding-left: 1.1rem; }}
figure {{ margin: 0.6rem 0; }}
img {{ width: 100%; height: auto; border-radius: 10px; }}
figcaption {{ color: var(--muted); font-size: 0.92rem; }}
footer {{ color: var(--muted); font-size: 0.95rem; margin-top: 2rem; }}
code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.9em; }}
@media (max-width: 36rem) {{
  dl div {{ grid-template-columns: 1fr; gap: 0.1rem; }}
  .actual, .featured .actual {{ font-size: 2.5rem; }}
  .day-tile {{ flex-basis: 8.4rem; }}
  .learned {{
    padding: 1.1rem 1rem 1rem;
  }}
  .learned h2 {{
    font-size: 1.18rem;
  }}
}}
</style>
</head>
<body>
<main>
  <div class="banner">
    <strong>{esc(DISCLAIMER_ROUGH)}</strong>
    {esc(DISCLAIMER_INFO)}
  </div>
  {warning_html}
  <p class="lede">{esc(cfg['location_name'])}, {esc(cfg['location_detail'])}</p>
  <p class="lede">{esc(source_line)}</p>
  <h1>Actual high tide</h1>
  <p class="updated">Last updated <time id="last-updated" datetime="{esc(generated.isoformat())}">{esc(fmt_when(generated))}</time></p>
  <p class="fine" id="refresh-note">This page checks for the morning update every few minutes.</p>
  <noscript><p class="fine">Reload this page to see a newer forecast.</p></noscript>
  <p class="lede">Astronomical tide plus rough allowances for air pressure, westerly wind, and the Skagit River. Potential flooding above 14 ft.{' Time Displayed is Lagoon High.' if int(cfg.get('lagoon_lag_minutes') or 0) else ''}</p>
  <p class="lede"><a href="https://ronstrandin.blogspot.com/2023/03/recent-flooding-in-lagoon-at-madrona.html" target="_blank" rel="noopener noreferrer">Background: Madrona Beach Storm Surge Flooding (blog)</a></p>
  {f'<p class="fine" id="pressure-note">{esc(current.get("pressure_alert"))}</p>' if current.get("pressure_alert") else ""}
  {f'<p class="fine" id="surge-note">{esc(current.get("surge_alert"))}</p>' if current.get("surge_alert") else ""}
  {learned_callout()}
  <section id="forecast">
    <h2>High tides</h2>
    {day_row(tides, flood_ft, int(cfg.get("lagoon_lag_minutes") or 0), cfg)}
    {''.join(cards) if cards else '<p>No high tides were returned.</p>'}
    <p class="fine">The mark on each bar is the {esc(fmt_ft(flood_ft, 1))} flood flag. The photographed floods were about {esc(fmt_ft(photo_ft, 1))}.</p>
    {'' if model.berm_crest_ft(cfg) is None else f'<p class="fine">Inches below the berm use a crest of {esc(fmt_ft(model.berm_crest_ft(cfg)))} MLLW.</p>'}
  </section>

  <section id="now">
    <h2>Right now</h2>
    <div class="card">
      <p>{esc(knuw_bits)}</p>
      <p>{esc(river_bits)}</p>
      <p class="fine">{esc(current.get('pressure_note') or '')} {esc(current.get('wind_note') or '')} {esc(current.get('river_note') or '')}</p>
    </div>
  </section>

  <section id="compare">
    <h2>Predicted and observed</h2>
    <p>The pilings have {esc(cfg['pilings']['step_count'])} steps about a foot apart. The lowest step is about a {esc(fmt_ft(cfg['pilings']['feet_at_lowest_step'], 1))} tide, so 9 steps showing is about {esc(fmt_ft(model.height_from_steps(9, cfg), 1))} and 5 steps showing is about {esc(fmt_ft(model.height_from_steps(5, cfg), 1))}. Photograph the steps at a high tide and add a row to <code>observations.csv</code>.</p>
    {observation_rows(context.get('observations') or [], context.get('history') or [], context.get('backtest'), cfg)}
    <p><a href="{esc(edit_url)}">Add a reading on GitHub</a>. Use Pacific time, for example <code>2026-10-21T15:10:00-07:00</code>. You can leave the height blank and enter only the steps still showing. Then run the “Daily forecast” workflow, or wait for the next morning, and the comparison will include it. Past forecasts are kept in <code>data/history.csv</code>.</p>
  </section>

  {backtest_section(context.get('backtest'), cfg)}

  <section id="method">
    <h2>How the estimate is made</h2>
    <p>The working hypothesis, with the numbers currently in <code>config.json</code>:</p>
    <ul>
      <li>Start with the NOAA predicted high tide at station {esc(cfg['tide']['station_id'])} ({esc(station)}), datum MLLW, in feet. That astronomical tide stays the Coupeville open-water high.</li>
      {'<li>Pressure, westerly wind, Skagit River, and ETSS storm surge are read at the lagoon high, ' + esc(str(lag_minutes)) + ' minutes after the open-water high. The page still shows both clocks.</li>' if inputs_at == 'lagoon_high_time' and lag_minutes else '<li>Pressure, westerly wind, Skagit River, and ETSS storm surge are read at the open-water high.</li>'}
      <li>Pressure. Add {esc(per_mb)} inches of water for every millibar that sea-level pressure is below {esc(reference)} mb, and subtract the same amount when pressure is higher.</li>
      <li>Westerly wind. Add {esc(per_10)} inches for every 10 mph of the westerly component in the forecast at {esc(forecast['label'])} ({esc(forecast['address'])}). Direction is where the wind comes from. Due west counts in full. Southwest or northwest counts only the part that is from the west. South, east, and southeast count as zero and are not subtracted. Sustained wind is used. Gusts are shown and not added. The forecast wind is the National Weather Service grid for that address. If that grid has no wind, the hourly forecast at the same point is used. If that is also empty, the {esc(observation['short_label'])} grid is used and the page says so.</li>
      <li>Skagit River. Add {esc(per_foot)} inches for every foot the Mount Vernon gauge is above {esc(f'{baseline:.0f}')} ft. At or below {esc(f'{baseline:.0f}')} ft the river term is zero. Flood stage on that gauge is {esc(f'{flood_stage:.0f}')} ft. A future high tide uses the National Water Prediction Service forecast for {esc(cfg['river']['nws_lid'])} when it covers that time, and the current USGS reading otherwise.</li>
      {'<li>Storm surge. The live Seattle residual and the ETSS forecast both have the inverse-barometer pressure part removed, using the pressure already chosen for that lagoon high, so atmospheric pressure is counted once. The live non-IB surge then blends toward the ETSS non-IB value over 24 hours.</li>' if cfg.get('surge_enabled') else ''}
      {'' if not offset_ft else f'<li>Calibration. Add {esc(fmt_signed_ft(offset_ft))} to the predicted actual height. Piling steps, inches below the berm, and the flood flag all use that adjusted height.</li>'}
    </ul>
    <p>{esc(cfg['flood']['basis'])}</p>
    <p>Change the coefficients in <code>config.json</code> and run the daily workflow again. The page and the flood comparison both use that file.</p>
  </section>

  <section id="sources">
    <h2>Sources</h2>
    <ul>
      <li><a href="https://tidesandcurrents.noaa.gov/noaatidepredictions.html?id={esc(cfg['tide']['station_id'])}">NOAA tide predictions, station {esc(cfg['tide']['station_id'])}</a></li>
      <li><a href="https://api.weather.gov/points/{forecast['latitude']},{forecast['longitude']}">NWS forecast grid for {esc(forecast['label'])}</a> ({esc(forecast['address'])})</li>
      <li><a href="https://api.weather.gov/stations/{esc(observation['station_id'])}/observations/latest">Latest {esc(observation['label'])} observation</a>. {esc(observation.get('distance_note') or '')}</li>
      <li><a href="https://open-meteo.com/">Open-Meteo</a> sea-level pressure at {esc(forecast['label'])}, used when the NWS grid does not publish pressure. If that request fails, the same forecast at the {esc(observation['short_label'])} coordinates is used and labeled.</li>
      <li><a href="https://waterdata.usgs.gov/monitoring-location/{esc(cfg['river']['usgs_site'])}/">USGS {esc(cfg['river']['usgs_site'])}, Skagit River near Mount Vernon</a></li>
      <li><a href="https://water.noaa.gov/gauges/{esc(cfg['river']['nws_lid']).lower()}">NWS / NWRFC forecast, {esc(cfg['river']['nws_lid'])}</a></li>
    </ul>
  </section>

  <footer>
    <div class="banner">
      <strong>{esc(DISCLAIMER_ROUGH)}</strong>
      {esc(DISCLAIMER_INFO)}
    </div>
    <p>Last updated <time datetime="{esc(generated.isoformat())}">{esc(fmt_when(generated))}</time>. Not a NOAA product and not a flood warning. The two historical floods are the whole calibration set.</p>
  </footer>
</main>
{REFRESH_SCRIPT}
{BERM_SCRIPT}
</body>
</html>
"""
