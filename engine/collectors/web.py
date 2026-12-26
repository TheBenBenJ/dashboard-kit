#!/usr/bin/env python3
"""Deterministic collector for public brief sources: Yahoo Finance quotes, RSS feeds, weather, and TV guide.

Writes `web-data.json` at the repo root. No API keys or accounts required; individual source
errors are recorded in `erreurs` without blocking the remaining collectors.
"""

from __future__ import annotations

import datetime
import email.utils
import http.client
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.given.web import given_articles, given_weather  # noqa: E402
from collectors.shared.weather import WeatherDay, WeatherForecast, WeatherHour  # noqa: E402
from collectors.tv_schedule import ENGLISH_TEAM_NAMES, TV_RULES_VERSION, collect_tv_schedule  # noqa: E402
from core.clock import PARIS_ZONE_NAME, paris_wall_now  # noqa: E402
from core.given import given  # noqa: E402
from core.market_series import (  # noqa: E402
    INTRADAY_KEPT_DAYS,
    Point,
    Split,
    apply_missing_splits,
    fill_missing_closes,
    intraday_span,
    saved_closes,
    window,
)
from core.paths import config_path, store_path  # noqa: E402
from core.rss import parse_feed  # noqa: E402

CONFIG = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
# Hosts that refuse a browser's User-Agent from a script: api.jolpi.ca (the F1 calendar) answers 403 to it and 200 to a
# name that says what is asking.
PLAIN_UA_HOSTS = frozenset({"api.jolpi.ca"})
PLAIN_UA = {"User-Agent": "Dashboard perso (tableau de bord personnel, usage privé)"}
HTTP_TIMEOUT_S = 15
SECONDS_PER_DAY = 86400
QUARTER_WINDOW_DAYS = 92  # the 3 months of `serie` and of the quarter figures
TREND_WINDOW_DAYS = 30  # the one-month variation compares with the close this many days before the last one
PERCENT = 100
PRICE_DECIMALS = 4  # decimals kept for a quote
ISO_DATE_CHARS = 10  # YYYY-MM-DD
CLOCK_START, CLOCK_END = 11, 16  # HH:MM inside an ISO timestamp
DEFAULT_FEED_MAX_ITEMS = 12  # items read per feed when the source does not set `max`
# Feeds read even when `flux` does not name them: the live server keeps its own configuration across deployments.
DEFAULT_FEEDS: dict[str, dict[str, Any]] = {
    "mma": {"url": "https://rmcsport.bfmtv.com/rss/sports-de-combat/mma/", "max": 20},
}
GENERAL_NEWS = ("actu_une", "actu_monde")
GIVEN_FEED = "choisis"  # the articles of the newspapers the person chose, with their sections (`news_pipeline.py`)

__all__ = [
    "CONFIG",
    "ROOT",
    "ENGLISH_TEAM_NAMES",
    "TV_RULES_VERSION",
    "WMO",
    "fetch_feed",
    "fetch_feeds",
    "fetch_quote",
    "fetch_tv_schedule",
    "fetch_weather",
    "http_get_bytes",
    "main",
]


def http_get_bytes(url: str, timeout_s: int = HTTP_TIMEOUT_S) -> bytes:
    """Fetch raw bytes from a public HTTP(S) URL with a browser User-Agent (a plain one where it is refused)."""
    headers = PLAIN_UA if urllib.parse.urlsplit(url).hostname in PLAIN_UA_HOSTS else UA
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout_s) as response:
        return response.read()


@dataclass(slots=True)
class QuoteHistory:
    """The price histories of a market line, for the time scales of the Finances charts."""

    intraday: list[list[Any]]  # 7 days, one point per 15 minutes
    year: list[list[Any]]  # daily closes
    five_years: list[list[Any]]  # weekly closes
    five_years_read_on: str  # ISO day: read once a day, its points move once a week

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of web-data.json (`cours[].historique`)."""
        return {
            "intraday": self.intraday,
            "annee": self.year,
            "cinq_ans": self.five_years,
            "cinq_ans_du": self.five_years_read_on,
        }


@dataclass(slots=True)
class _Chart:
    """A Yahoo chart answer: its meta data, its prices (None on a day without close) and its splits."""

    meta: dict[str, Any]
    points: list[tuple[int, float | None]]
    splits: list[Split]

    def prices(self) -> list[Point]:
        """The points that hold a price, unapplied splits corrected."""
        return apply_missing_splits([(t, c) for t, c in self.points if c is not None], self.splits)


@dataclass(slots=True)
class Quote:
    """One market line of web-data.json (`cours`): last price, changes in percent, 3-month range and daily closes."""

    symbol: str
    currency: str | None
    exchange: str | None
    last: float
    timestamp: str
    day_change_pct: float
    month_change_pct: float
    quarter_change_pct: float
    quarter_high: float
    quarter_low: float
    series: list[list[Any]]
    history: QuoteHistory

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of web-data.json; main() then adds the config's name, class and logo."""
        return {
            "symbole": self.symbol,
            "devise": self.currency,
            "place": self.exchange,
            "dernier": self.last,
            "horodatage": self.timestamp,
            "var_jour_pct": self.day_change_pct,
            "var_1m_pct": self.month_change_pct,
            "var_3m_pct": self.quarter_change_pct,
            "plus_haut_3m": self.quarter_high,
            "plus_bas_3m": self.quarter_low,
            "serie": self.series,
            "historique": self.history.to_dict(),
        }


def _splits(events: dict[str, Any]) -> list[Split]:
    """The usable splits of a chart: Yahoo may send one without a ratio, which must not stop the quote."""
    announced = ((event.get("numerator") or 0, event.get("denominator") or 0, event) for event in events.values())
    return [
        Split(event["date"], numerator / denominator)
        for numerator, denominator, event in announced
        if numerator > 0 and denominator > 0
    ]


def _fetch_chart(symbol: str, span: str, interval: str) -> _Chart:
    """Read a Yahoo Finance chart of a symbol (`span` and `interval` in Yahoo's notation)."""
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}"
        f"?range={span}&interval={interval}&events=split"
    )
    res = json.loads(http_get_bytes(url))["chart"]["result"][0]
    closes = res["indicators"]["quote"][0].get("close") or []
    splits = (res.get("events") or {}).get("splits") or {}
    return _Chart(
        meta=res["meta"],
        points=list(zip(res.get("timestamp") or [], closes)),
        splits=_splits(splits),
    )


def _stamped(points: list[Point], *, timespec: str) -> list[list[Any]]:
    """Wire points of a history: ISO days (`days`) or ISO local minutes (`minutes`), prices rounded."""
    moments = [(datetime.datetime.fromtimestamp(t), price) for t, price in points]
    if timespec == "days":
        return [[moment.date().isoformat(), round(price, PRICE_DECIMALS)] for moment, price in moments]
    return [[moment.isoformat(timespec=timespec), round(price, PRICE_DECIMALS)] for moment, price in moments]


def _secondary_prices(symbol: str, span: str, interval: str, errors: list[str]) -> list[Point]:
    """Prices of a secondary chart, empty when it fails: the quote itself must not depend on it."""
    try:
        return _fetch_chart(symbol, span, interval).prices()
    except _FETCH_ERRORS as exc:
        errors.append(f"historique {symbol} ({span}) : {exc}")
        return []


def _five_years(symbol: str, today: str, saved: dict[str, Any], errors: list[str]) -> tuple[list[list[Any]], str]:
    """Weekly closes and the day they were read: the saved ones when read today or when the read fails."""
    if saved.get("cinq_ans") and saved.get("cinq_ans_du") == today:
        return saved["cinq_ans"], today
    weekly = _stamped(_secondary_prices(symbol, "5y", "1wk", errors), timespec="days")
    if weekly:
        return weekly, today
    return saved.get("cinq_ans") or [], saved.get("cinq_ans_du") or ""


def fetch_quote(symbol: str, today: str, saved: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    """Fetch the quote of a Yahoo Finance symbol and its histories (7 days, 1 year, 5 years).

    `saved` is the last `historique` written for the symbol: it replaces a secondary history that fails, and fills
    the daily closes Yahoo no longer gives.
    """
    yearly = _fetch_chart(symbol, "1y", "1d")
    if sum(close is not None for _, close in yearly.points) < 2:
        raise ValueError("série trop courte")
    intraday = _secondary_prices(symbol, intraday_span(yearly.points), "15m", errors)
    closes = saved_closes(saved.get("annee") or [], yearly.splits)
    year = apply_missing_splits(fill_missing_closes(yearly.points, intraday, saved=closes), yearly.splits)
    recent = window(_stamped(intraday, timespec="minutes"), INTRADAY_KEPT_DAYS)
    five_years, read_on = _five_years(symbol, today, saved, errors)
    history = QuoteHistory(
        intraday=recent or saved.get("intraday") or [],
        year=_stamped(year, timespec="days"),
        five_years=five_years,
        five_years_read_on=read_on,
    )
    return _quote(symbol, yearly.meta, year, history).to_dict()


def _quote(symbol: str, meta: dict[str, Any], year: list[Point], history: QuoteHistory) -> Quote:
    """The quote figures of a symbol from its daily closes."""
    quarter_start = year[-1][0] - QUARTER_WINDOW_DAYS * SECONDS_PER_DAY
    series = [(t, c) for t, c in year if t >= quarter_start]
    latest = meta.get("regularMarketPrice") or series[-1][1]
    prev_day = year[-2][1]
    cutoff = series[-1][0] - TREND_WINDOW_DAYS * SECONDS_PER_DAY
    one_month_ago = next((c for t, c in reversed(series) if t <= cutoff), series[0][1])
    return Quote(
        symbol=symbol,
        currency=meta.get("currency"),
        exchange=meta.get("fullExchangeName") or meta.get("exchangeName"),
        last=round(latest, PRICE_DECIMALS),
        timestamp=datetime.datetime.fromtimestamp(meta.get("regularMarketTime") or series[-1][0]).isoformat(
            timespec="minutes"
        ),
        day_change_pct=round((latest / prev_day - 1) * PERCENT, 2),
        month_change_pct=round((latest / one_month_ago - 1) * PERCENT, 2),
        quarter_change_pct=round((latest / series[0][1] - 1) * PERCENT, 2),
        quarter_high=round(max(c for _, c in series), PRICE_DECIMALS),
        quarter_low=round(min(c for _, c in series), PRICE_DECIMALS),
        series=_stamped(series, timespec="days"),
        history=history,
    )


def fetch_feed(url: str, maximum: int) -> list[dict[str, Any]]:
    """The articles of an RSS feed, in the wire shape of web-data.json."""
    return [article.to_dict() for article in parse_feed(http_get_bytes(url), maximum)]


WMO = {
    0: "ciel clair",
    1: "peu nuageux",
    2: "nuageux",
    3: "couvert",
    45: "brouillard",
    48: "brouillard givrant",
    51: "bruine",
    53: "bruine",
    55: "bruine",
    56: "bruine verglaçante",
    57: "bruine verglaçante",
    61: "pluie faible",
    63: "pluie",
    65: "pluie forte",
    66: "pluie verglaçante",
    67: "pluie verglaçante",
    71: "neige",
    73: "neige",
    75: "neige",
    77: "neige",
    80: "averses",
    81: "averses",
    82: "fortes averses",
    85: "neige",
    86: "neige",
    95: "orage",
    96: "orage",
    99: "orage",
}
FORECAST_DAYS = 7  # one per day of the home strip
HOURLY_FORECAST_DAYS = 3  # beyond, the hours are neither shown nor reliable


def fetch_weather(cfg: dict[str, Any]) -> dict[str, Any]:
    """Fetch the forecast of the home week strip from Open-Meteo; only the first days keep their hours."""
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={cfg['latitude']}&longitude={cfg['longitude']}"
        "&hourly=temperature_2m,precipitation_probability,precipitation,weather_code,wind_speed_10m"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,weather_code,sunrise,sunset"
        f"&timezone={urllib.parse.quote(PARIS_ZONE_NAME, safe='')}&forecast_days={FORECAST_DAYS}"
    )
    data = json.loads(http_get_bytes(url))
    hourly = data["hourly"]
    hours = [
        WeatherHour(
            time=t[CLOCK_START:CLOCK_END],
            day=t[:ISO_DATE_CHARS],
            temperature=hourly["temperature_2m"][i],
            rain_chance=hourly["precipitation_probability"][i],
            rain_mm=hourly["precipitation"][i],
            code=hourly["weather_code"][i],
            wind=round(hourly["wind_speed_10m"][i]),
        ).to_dict()
        for i, t in enumerate(hourly["time"])
    ]
    detailed = set(data["daily"]["time"][:HOURLY_FORECAST_DAYS])
    days = [
        WeatherDay(
            date=t,
            low=round(data["daily"]["temperature_2m_min"][i]),
            high=round(data["daily"]["temperature_2m_max"][i]),
            rain_chance=data["daily"]["precipitation_probability_max"][i],
            rain_mm=data["daily"]["precipitation_sum"][i],
            label=WMO.get(data["daily"]["weather_code"][i], "variable"),
            sunrise=data["daily"]["sunrise"][i][CLOCK_START:CLOCK_END],
            sunset=data["daily"]["sunset"][i][CLOCK_START:CLOCK_END],
            hours=[x for x in hours if x["jour"] == t and t in detailed],
        ).to_dict()
        for i, t in enumerate(data["daily"]["time"])
    ]
    return WeatherForecast(
        city=cfg.get("ville", ""),
        read_at=datetime.datetime.now().isoformat(timespec="minutes"),
        days=days,
    ).to_dict()


def fetch_tv_schedule(cfg: dict[str, Any]) -> dict[str, Any]:
    """Collect live sports broadcasts from xmltvfr.fr via `collectors.tv_schedule`."""
    return collect_tv_schedule(cfg, fetch_url=http_get_bytes, root=ROOT, config=CONFIG)


FEED_NAMES = [
    ("rmcsport", "RMC Sport"),
    ("lemonde", "Le Monde"),
    ("20minutes", "20 Minutes"),
    ("lequipe", "L'Équipe"),
    ("motorsport", "Motorsport.com"),
    ("ouest-france", "Ouest-France"),
]


def feed_name(url: str) -> str:
    """Map an RSS feed URL host to its French media display name."""
    host = urllib.parse.urlsplit(url).netloc.lower()
    return next((name for key, name in FEED_NAMES if key in host), host.replace("www.", ""))


_FETCH_ERRORS = (
    OSError,
    urllib.error.URLError,
    http.client.HTTPException,
    ET.ParseError,
    ValueError,
    KeyError,
    TypeError,
    IndexError,
    RuntimeError,
)


def _emit(*parts: object) -> None:
    """Write one line to stdout (the refresh journal shows it)."""
    sys.stdout.write(" ".join(str(p) for p in parts) + "\n")


def pubdate_timestamp(txt: str | None) -> float:
    """Parse an RSS pubDate string to a UNIX timestamp (0.0 on error)."""
    try:
        return email.utils.parsedate_to_datetime(txt).timestamp()  # type: ignore[arg-type]  # None raises TypeError, caught below
    except (ValueError, TypeError, OverflowError, AttributeError):
        return 0.0


def fetch_feeds(source: dict[str, Any], errors: list[str], key: str) -> list[dict[str, Any]]:
    """Fetch one or several RSS URLs, deduplicate by link, and sort newest-first."""
    urls = source.get("urls") or [source["url"]]
    images_only = bool(source.get("images_uniquement"))
    batch = []
    for url in urls:
        try:
            for item in fetch_feed(url, source.get("max", DEFAULT_FEED_MAX_ITEMS)):
                if images_only and not item.get("image"):
                    continue
                item["flux"] = feed_name(url)
                batch.append(item)
        except _FETCH_ERRORS as exc:
            if len(urls) == 1:
                raise
            errors.append(f"flux {key} ({feed_name(url)}) : {exc}")
    if len(urls) == 1:
        return batch
    seen, output = set(), []
    for item in sorted(batch, key=lambda x: -pubdate_timestamp(x.get("date", ""))):
        if item["lien"] in seen:
            continue
        seen.add(item["lien"])
        output.append(item)
    return output[: source.get("max", DEFAULT_FEED_MAX_ITEMS)]


def main() -> None:
    """Run all public web collectors and write `web-data.json`."""
    payload: dict[str, Any] = {
        "genere_a": datetime.datetime.now().isoformat(timespec="minutes"),
        "cours": [],
        "flux": {},
        "erreurs": [],
    }
    saved = _saved_histories()
    quote_fields = ("nom", "classe", "mensualite", "valeur", "plus_value", "plus_value_pct", "logo")
    for line in CONFIG["finances"]["lignes"] + CONFIG["finances"]["indices"]:
        try:
            symbol = line["symbole"]
            quote = fetch_quote(symbol, payload["genere_a"][:ISO_DATE_CHARS], saved.get(symbol, {}), payload["erreurs"])
            quote.update({k: line[k] for k in quote_fields if k in line})
            payload["cours"].append(quote)
        except _FETCH_ERRORS as exc:
            payload["erreurs"].append(f"cours {line['symbole']} : {exc}")
    articles = given("news")
    for key, source in _feeds_to_read(has_newspapers=articles is not None).items():
        try:
            payload["flux"][key] = fetch_feeds(source, payload["erreurs"], key)
        except _FETCH_ERRORS as exc:
            payload["erreurs"].append(f"flux {key} : {exc}")
    if articles is not None:
        payload["flux"][GIVEN_FEED] = given_articles(articles)
    weather = _weather(payload["erreurs"])
    if weather:
        payload["meteo"] = weather
    if CONFIG.get("tv"):
        try:
            payload["tv"] = fetch_tv_schedule(CONFIG["tv"])
        except _FETCH_ERRORS as exc:
            payload["erreurs"].append(f"programme tv : {exc}")
            cache_path = store_path("programme-tv.json")
            if cache_path.exists():
                payload["tv"] = json.loads(cache_path.read_text(encoding="utf-8"))
    store_path("web-data.json", ensure=True).write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    _emit(
        "{} cours, {} titres ({}), erreurs : {}".format(
            len(payload["cours"]),
            sum(len(v) for v in payload["flux"].values()),
            ", ".join(f"{k} {len(v)}" for k, v in payload["flux"].items()),
            payload["erreurs"] or "aucune",
        )
    )


def _feeds_to_read(*, has_newspapers: bool) -> dict[str, dict[str, Any]]:
    """The feeds of the settings; the general news come from the newspapers the person chose when they chose some."""
    feeds = {**DEFAULT_FEEDS, **CONFIG["flux"]}
    return {key: source for key, source in feeds.items() if not (has_newspapers and key in GENERAL_NEWS)}


def _weather(errors: list[str]) -> dict[str, Any] | None:
    """The forecast a plugged service gives, else Open-Meteo's for the place of the settings, else the last one."""
    plugged = given("weather")
    if plugged:
        return given_weather(plugged, WMO, paris_wall_now())
    if CONFIG.get("meteo", {}).get("latitude") is None:  # no place given, no weather to ask
        return None
    try:
        return fetch_weather(CONFIG["meteo"])
    except _FETCH_ERRORS as exc:
        errors.append(f"météo : {exc}")
        return _saved_weather()


def _saved_payload() -> dict[str, Any]:
    """The last `web-data.json`, empty when missing or damaged."""
    try:
        saved = json.loads(store_path("web-data.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def _saved_weather() -> dict[str, Any] | None:
    """Keep the last successful forecast when a transient weather provider failure occurs."""
    weather = _saved_payload().get("meteo")
    return weather if isinstance(weather, dict) and weather.get("jours") else None


def _saved_histories() -> dict[str, dict[str, Any]]:
    """The last `historique` of each symbol, reused for a history that is fresh or cannot be read."""
    quotes = _saved_payload().get("cours") or []
    return {quote["symbole"]: quote["historique"] for quote in quotes if quote.get("historique")}


if __name__ == "__main__":
    main()
