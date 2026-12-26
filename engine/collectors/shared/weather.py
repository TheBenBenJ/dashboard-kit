"""The forecast as web-data.json keeps it, whichever service gives it (Open-Meteo, or `collectors/given`)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class WeatherHour:
    """One hour of the forecast: local HH:MM, day, °C, rain chance in percent, rain in mm, WMO code, wind km/h.

    `temperature` is as told by the service: the page writes whole degrees but draws the tenths, whole degrees
    alone turn the curve into steps.
    """

    time: str
    day: str
    temperature: float
    rain_chance: Any
    rain_mm: Any
    code: Any
    wind: int | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the short wire keys of web-data.json (`heures`)."""
        return {
            "h": self.time,
            "jour": self.day,
            "t": round(self.temperature),
            "t_exact": round(self.temperature, 1),
            "p": self.rain_chance,
            "mm": self.rain_mm,
            "code": self.code,
            "vent": self.wind,
        }


@dataclass(slots=True)
class WeatherDay:
    """One day of the forecast with its hours; sunrise and sunset as local HH:MM."""

    date: str
    low: int
    high: int
    rain_chance: Any
    rain_mm: Any
    label: str
    sunrise: str
    sunset: str
    hours: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of web-data.json (`meteo.jours`)."""
        return {
            "date": self.date,
            "tmin": self.low,
            "tmax": self.high,
            "pluie_pct": self.rain_chance,
            "pluie_mm": self.rain_mm,
            "libelle": self.label,
            "lever": self.sunrise,
            "coucher": self.sunset,
            "heures": self.hours,
        }


@dataclass(slots=True)
class WeatherForecast:
    """The `meteo` section of web-data.json; `credits` names the services that ask for it, with their address."""

    city: str
    read_at: str
    days: list[dict[str, Any]]
    credits: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of web-data.json."""
        named = {"mentions": self.credits} if self.credits else {}
        return {"ville": self.city, "releve_a": self.read_at, "jours": self.days, **named}
