"""Number, month, and date formatting shared by page builders, plus small helpers for articles and tables."""

from __future__ import annotations

import datetime
import email.utils
import json
import re
from pathlib import Path
from typing import Any

from build.context import DAY_DATA, ROOT, WEB_DATA
from core.dates_fr import date_fr
from core.paths import cache_path as _cache_path

# Shared unit constants for the builders (see the named constants of each module for the rest).
PERCENT = 100  # a ratio multiplied by 100 gives a percentage
INDEX_BASE = 100  # `basket()` index: the first quote of every line is worth 100
ISO_YEAR_LENGTH = 4  # "2026" is the first 4 characters of an ISO date
ISO_MONTH_SLICE = slice(5, 7)  # "11" inside "2026-11-24"
HH_MM_LENGTH = 5  # "08:30" is 5 characters long
SHORT_DATE_PARTS_WITHOUT_YEAR = 2  # "11 oct." has day and month only
SHORT_DATE_PARTS_WITH_YEAR = 3  # a day, a month and a year
ISO_SHORT_YEAR_SLICE = slice(2, 4)  # "26" inside "2026-11-24"
HH_MM_HOUR_SLICE = slice(0, 2)  # "08" inside "08:30"
HH_MM_MINUTE_SLICE = slice(3, 5)  # "30" inside "08:30"
THOUSAND = 1000  # amounts and step counts are shown in thousands

# Calendar arithmetic shared by the builders.
DAYS_PER_WEEK = 7
MONTHS_PER_YEAR = 12
SUNDAY = 6  # `date.weekday()` of Sunday, also the offset from a Monday to the Sunday of its week
DAYS_TO_NEXT_MONTH = 32  # first of the month + 32 days always lands in the following month
ISO_MONTH_LENGTH = 7  # "2026-11" is the first 7 characters of an ISO date
ISO_DATE_LENGTH = 10  # "2026-11-24" is the first 10 characters of an ISO timestamp
ISO_TIME_HHMM = slice(11, 16)  # "08:30" inside "2026-11-24T08:30:00"
DAY_OF_MONTH_SLICE = slice(8, 10)  # "24" inside "2026-11-24"
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
SECONDS_PER_HOUR = 3600
METERS_PER_KM = 1000
NO_DAY_SORTS_LAST = 99  # sort key of a debit without a day of the month
LAST_COMMON_MONTH_DAY = 28  # every month has a 28th: later debit days are clamped to it
DEFAULT_SIMULATION_DAYS = (90, 60, 30)
NEXT_YEAR_GRACE_DAYS = 7
IMAGE_CACHE_RETENTION_DAYS = 10
WEEKDAY_PREFIXES = ("lun", "mar", "mer", "jeu", "ven", "sam", "dim")

MONTH_NAMES = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]

MONTH_ABBREVIATIONS = [
    "janv.",
    "févr.",
    "mars",
    "avril",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
]

MONTH_SHORT_FORMS = {
    "janv": 1,
    "févr": 2,
    "fév": 2,
    "mars": 3,
    "avr": 4,
    "mai": 5,
    "juin": 6,
    "juil": 7,
    "août": 8,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "déc": 12,
}


def plural(count: int, word: str) -> str:
    """Format a simple French count + noun phrase ('1 mail', '3 mails')."""
    return f"{count} {word}{'s' if count > 1 else ''}"


def euros(amount: float) -> str:
    """Format an integer euro amount with French space grouping ('1 250 €')."""
    return f"{amount:,.0f} €".replace(",", " ")


def percent(value: float, decimals: int = 1) -> str:
    """Format a signed percentage with French decimal comma and typographic minus ('+2,5 %', '−0,25 %')."""
    return f"{value:+.{decimals}f} %".replace(".", ",").replace("-", "\u2212")


def basket(lines: list[dict[str, Any]]) -> list[list[Any]]:
    """Compute a base-100 index weighted by monthly contributions over shared quote dates."""
    series = [dict(line["serie"]) for line in lines]
    dates = sorted(set.intersection(*(set(points) for points in series)))
    total_weight = sum(line["mensualite"] for line in lines)
    return [
        [
            date_iso,
            round(
                sum(line["mensualite"] * points[date_iso] / points[dates[0]] for line, points in zip(lines, series))
                / total_weight
                * INDEX_BASE,
                2,
            ),
        ]
        for date_iso in dates
    ]


def simulation(lines: list[dict[str, Any]], days: tuple[int, ...] = DEFAULT_SIMULATION_DAYS) -> tuple[float, float]:
    """Return `(invested, current_value)` for recurring contributions made `days` ago at closing prices."""
    invested = value = 0.0
    for line in lines:
        latest = datetime.date.fromisoformat(line["serie"][-1][0])
        for offset in days:
            target = (latest - datetime.timedelta(days=offset)).isoformat()
            price = next((quote for date_iso, quote in line["serie"] if date_iso >= target), line["serie"][0][1])
            invested += line["mensualite"]
            value += line["mensualite"] * line["dernier"] / price
    return invested, value


def short_date(text: str, reference: datetime.date) -> datetime.date | None:
    """Parse a French short date ('11 oct.', '1er nov.', 'dim. 22 nov.', '6 déc. 2026'); None if unrecognized.

    When the year is omitted, picks the next occurrence relative to `reference` (with a 7-day past grace window).
    """
    parts = text.replace(".", "").replace("1er", "1").split()
    if parts and parts[0].lower() in WEEKDAY_PREFIXES:
        parts = parts[1:]
    if (
        len(parts) not in (SHORT_DATE_PARTS_WITHOUT_YEAR, SHORT_DATE_PARTS_WITH_YEAR)
        or not parts[0].isdigit()
        or parts[1].lower() not in MONTH_SHORT_FORMS
    ):
        return None
    day_num, month_num = int(parts[0]), MONTH_SHORT_FORMS[parts[1].lower()]
    year = int(parts[2]) if len(parts) == SHORT_DATE_PARTS_WITH_YEAR and parts[2].isdigit() else reference.year
    try:
        parsed = datetime.date(year, month_num, day_num)
    except ValueError:
        return None
    if len(parts) == 2 and parsed < reference - datetime.timedelta(days=NEXT_YEAR_GRACE_DAYS):
        parsed = parsed.replace(year=year + 1)
    return parsed


def sort_tables_by_date(blocks: list[dict[str, Any]]) -> None:
    """Sort any table block whose first column is 'Date' chronologically; leave rows untouched if any date fails."""
    reference = datetime.date.fromisoformat(DAY_DATA["date"])
    for block in blocks:
        if block["type"] == "deux":
            sort_tables_by_date(block["blocs"])
        elif block["type"] == "table" and block.get("colonnes") and block["colonnes"][0].get("libelle") == "Date":
            dates = [short_date(str(row[0]), reference) for row in block.get("lignes", []) if row]
            if dates and all(dates):
                block["lignes"] = [
                    row for _, row in sorted(zip(dates, block["lignes"]), key=lambda pair: pair[0] or datetime.date.min)
                ]


def bare_link(url: str | None) -> str:
    """Strip query strings, fragments, and trailing slashes so articles match across tracking-parameter changes."""
    return re.sub(r"[#?].*$", "", str(url or "")).rstrip("/")


def article_date(text: str, link: str | None = None) -> str:
    """Format an article RFC-2822 timestamp as '22 oct. 8 h 02' in local time, preferring the live feed timestamp."""
    from_feed = next(
        (
            entry.get("date", "")
            for items in WEB_DATA.get("flux", {}).values()
            for entry in items
            if link and bare_link(entry.get("lien")) == bare_link(link)
        ),
        None,
    )
    for raw in (from_feed, text):
        if not raw:
            continue
        try:
            dt = email.utils.parsedate_to_datetime(raw)
        except (TypeError, ValueError, LookupError):
            continue
        dt = dt.astimezone() if dt.tzinfo else dt
        return f"{dt.day} {MONTH_ABBREVIATIONS[dt.month - 1]} {date_fr(f'{dt.hour}:{dt.minute:02d}')}"
    return text


def attach_images(blocks: list[dict[str, Any]], cache_file: Path | None = None) -> None:
    """Attach unique feed images to link blocks using a rolling 10-day `images-cache.json` cache."""
    if cache_file is not None:
        target = cache_file
        target.parent.mkdir(parents=True, exist_ok=True)
    else:
        target = _cache_path("images-cache.json", root=ROOT, ensure=True)
    cache: dict[str, dict[str, str]] = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    today_iso = DAY_DATA["date"]
    for items in WEB_DATA["flux"].values():
        for entry in items:
            if entry.get("image"):
                cache[bare_link(entry["lien"])] = {"image": entry["image"], "le": today_iso}
    cutoff = (datetime.date.fromisoformat(today_iso) - datetime.timedelta(days=IMAGE_CACHE_RETENTION_DAYS)).isoformat()
    cache = {key: value for key, value in cache.items() if value.get("le", "") >= cutoff}
    target.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    all_images = {key: value["image"] for key, value in cache.items()}
    image_values = list(all_images.values())
    unique_images = {link: image for link, image in all_images.items() if image_values.count(image) == 1}
    for block in blocks:
        if block["type"] == "deux":
            attach_images(block["blocs"], cache_file=cache_file)
        elif block["type"] == "liens":
            for item in block["items"]:
                if not item.get("image") and unique_images.get(bare_link(item.get("lien"))):
                    item["image"] = unique_images[bare_link(item.get("lien"))]


def last_known_index(values: list[Any]) -> int | None:
    """Position of the last value that is not None (a night not read yet leaves a hole at the end), None without any."""
    return next((i for i in range(len(values) - 1, -1, -1) if values[i] is not None), None)
