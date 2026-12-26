"""The weather and the articles given, in the shapes of web-data.json."""

from __future__ import annotations

import datetime
import email.utils
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from collectors.shared.weather import WeatherDay, WeatherForecast, WeatherHour

ISO_DATE_CHARS = 10  # YYYY-MM-DD
CLOCK_START, CLOCK_END = 11, 16  # HH:MM inside an ISO timestamp


def given_weather(data: dict[str, Any], labels: Mapping[int, str], now: datetime.datetime) -> dict[str, Any]:
    """The forecast of `weather.json`; `labels` names the WMO codes. A service without hours gives days alone."""
    hours = [
        WeatherHour(
            time=hour["moment"][CLOCK_START:CLOCK_END],
            day=hour["moment"][:ISO_DATE_CHARS],
            temperature=hour["temperature"],
            rain_chance=hour.get("rain_chance"),
            rain_mm=None,
            code=hour["code"],
            wind=None,
        ).to_dict()
        for hour in data.get("hours", [])
    ]
    days = [
        WeatherDay(
            date=day["day"],
            low=round(day["low"]),
            high=round(day["high"]),
            rain_chance=day.get("rain_chance"),
            rain_mm=day.get("rain_mm"),
            label=labels.get(day["code"], "variable"),
            sunrise=(day.get("sunrise") or "")[CLOCK_START:CLOCK_END],
            sunset=(day.get("sunset") or "")[CLOCK_START:CLOCK_END],
            hours=[hour for hour in hours if hour["jour"] == day["day"]],
        ).to_dict()
        for day in data.get("days", [])
    ]
    credits = [{"nom": credit["name"], "lien": credit["link"]} for credit in data.get("credits", [])]
    read_at = now.isoformat(timespec="minutes")
    return WeatherForecast(city=data["place"], read_at=read_at, days=days, credits=credits).to_dict()


@dataclass(frozen=True, slots=True)
class GivenArticle:
    """One article of a newspaper the person chose, with the section they put it in."""

    title: str
    summary: str
    link: str
    date: str
    image: str | None
    source: str
    section: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the keys of a feed's item, plus the section and the newspaper."""
        return {
            "titre": self.title,
            "resume": self.summary,
            "lien": self.link,
            "date": self.date,
            "image": self.image,
            "source": self.source,
            "rubrique": self.section,
        }


def given_articles(data: dict[str, Any]) -> list[dict[str, Any]]:
    """The articles of `news.json`, their date as a feed writes it (RFC 2822)."""
    return [
        GivenArticle(
            title=article["title"],
            summary=article.get("summary") or "",
            link=article["url"],
            date=_feed_date(article.get("published") or ""),
            image=article.get("image") or None,
            source=article.get("source") or "",
            section=article.get("section") or "",
        ).to_dict()
        for article in data.get("articles", [])
    ]


def _feed_date(text: str) -> str:
    return email.utils.format_datetime(datetime.datetime.fromisoformat(text)) if text else ""
