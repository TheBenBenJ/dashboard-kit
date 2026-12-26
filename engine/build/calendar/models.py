"""Typed shapes of `build/calendar/__init__.py`: the home 'Aujourd'hui' card, the 7-day strip, weather, weekly tasks.

Wire keys stay French because `src/js` reads them (see `src/js/core/00-types.js`); the attributes are
English. Some keys exist only on some call sites, so a field left at `OMITTED` is not written: this keeps
the JSON key set and key order of the former hand-built dicts byte for byte.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

from build.wire_fields import OMITTED, add_set


@dataclass(slots=True)
class TodayPriority:
    """One line of the 'priorites' list of the today card, sorted by ascending `weight` (0 = most urgent).

    Mirrors the `priorites` entries read by `src/js` (home card). Wire key order is fixed in `to_dict`:
    titre, montant, detail, theme, cat, cle, heure, poids, lien. Every former call site respected that
    relative order, so one canonical order reproduces them all.
    """

    title: str
    detail: str
    theme: str | None
    cat: str
    weight: int
    amount: Any = OMITTED
    key: Any = OMITTED
    time: Any = OMITTED
    link: Any = OMITTED

    @property
    def sort_time(self) -> str:
        """Time used as the tie-breaker of the sort; priorities without a time go last."""
        return self.time if isinstance(self.time, str) and self.time else "99"

    @property
    def amount_text(self) -> str:
        """Amount text for the duplicate check, empty when the priority carries none."""
        return self.amount if isinstance(self.amount, str) else ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the optional keys that were never set."""
        out: dict[str, Any] = {"titre": self.title}
        if self.amount is not OMITTED:
            out["montant"] = self.amount
        out.update({"detail": self.detail, "theme": self.theme, "cat": self.cat})
        if self.key is not OMITTED:
            out["cle"] = self.key
        if self.time is not OMITTED:
            out["heure"] = self.time
        out["poids"] = self.weight
        if self.link is not OMITTED:
            out["lien"] = self.link
        return out


def _truthy(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Keep the pairs whose value is truthy, in order: the grid never ships empty fields."""
    return {key: value for key, value in pairs if value}


@dataclass(slots=True)
class GridEvent:
    """One entry of a day of the Agenda calendar grid: holiday, birthday, TV slot, appointment or debit.

    Wire keys (read by `src/js`) in order: cat, titre, court, detail, lieu, itineraire, trajet_min,
    depart, organisme, heure, fin. Empty values are dropped, and `court` is dropped when it repeats `titre`.
    """

    cat: str
    title: str
    short_title: str = ""
    detail: str = ""
    place: str | None = None
    route: Any = None
    travel_minutes: Any = None
    departure: Any = None
    organization: str | None = None
    time: str | None = None
    end: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict (empty fields dropped)."""
        short = "" if self.short_title == self.title else self.short_title
        return _truthy(
            [
                ("cat", self.cat),
                ("titre", self.title),
                ("court", short),
                ("detail", self.detail),
                ("lieu", self.place),
                ("itineraire", self.route),
                ("trajet_min", self.travel_minutes),
                ("depart", self.departure),
                ("organisme", self.organization),
                ("heure", self.time),
                ("fin", self.end),
            ]
        )


@dataclass(slots=True)
class SportGridEvent:
    """A sports entry of the calendar grid (match, race, MMA evening), which lists its hours before its title.

    Wire keys in order: cat, ico, heure, fin, titre, court, detail, lieu, logos, score. Empty values are
    dropped, and `court` is dropped when it repeats `titre`.
    """

    time: str
    end: str
    title: str
    cat: str = "sport"
    icon: str = ""
    short_title: str = ""
    detail: str = ""
    place: str | None = None
    logos: list[Any] | None = None
    score: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict (empty fields dropped)."""
        short = "" if self.short_title == self.title else self.short_title
        return _truthy(
            [
                ("cat", self.cat),
                ("ico", self.icon),
                ("heure", self.time),
                ("fin", self.end),
                ("titre", self.title),
                ("court", short),
                ("detail", self.detail),
                ("lieu", self.place),
                ("logos", self.logos),
                ("score", self.score),
            ]
        )


@dataclass(slots=True)
class WeekMarker:
    """One marker of a day of the home 7-day strip (appointment, session, debit, match, alert).

    Wire keys (read by `src/js`) in order: cat, ico, heure, fin, titre, detail, lien, fait, etat, tache, theme.
    `icon`, `end`, `link`, `done`, `state` and `task` (a dated task, as `WeekTaskItem` writes it) are written
    only when set (None counts as set), as each former call site did.
    """

    cat: str
    time: str
    title: str
    detail: str
    theme: str
    icon: Any = OMITTED
    end: Any = OMITTED
    link: Any = OMITTED
    done: Any = OMITTED
    state: Any = OMITTED
    task: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the optional keys that were never set."""
        out: dict[str, Any] = {"cat": self.cat}
        if self.icon is not OMITTED:
            out["ico"] = self.icon
        out["heure"] = self.time
        if self.end is not OMITTED:
            out["fin"] = self.end
        out["titre"] = self.title
        out["detail"] = self.detail
        for name, value in (("lien", self.link), ("fait", self.done), ("etat", self.state), ("tache", self.task)):
            if value is not OMITTED:
                out[name] = value
        out["theme"] = self.theme
        return out


@dataclass(slots=True)
class ScheduleItem:
    """One timed entry of the 'items' of the today card (departure, appointment, run slot, groceries stop).

    Wire keys (read by `src/js`) in order: heure, fin, titre, detail, theme, cat, lien. `end` and `link`
    are written only when set (None counts as set), as each former call site did.
    """

    time: str
    title: str
    detail: str
    theme: str
    cat: str
    end: Any = OMITTED
    link: Any = OMITTED

    @property
    def link_or_none(self) -> Any:
        """The link, or None when the entry carries none."""
        return None if self.link is OMITTED else self.link

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the optional keys that were never set."""
        out: dict[str, Any] = {"heure": self.time}
        if self.end is not OMITTED:
            out["fin"] = self.end
        out.update({"titre": self.title, "detail": self.detail, "theme": self.theme, "cat": self.cat})
        if self.link is not OMITTED:
            out["lien"] = self.link
        return out


@dataclass(slots=True)
class WeatherHour:
    """One hour of a curve. Wire keys in order: h, t, p, code, t_exact (the last two only on the 7-day strip)."""

    hour: str
    temperature: Any
    rain: Any
    code: Any = OMITTED
    exact_temperature: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        out: dict[str, Any] = {"h": self.hour, "t": self.temperature, "p": self.rain}
        add_set(out, ("code", self.code), ("t_exact", self.exact_temperature))
        return out


@dataclass(slots=True)
class WeatherDay:
    """Forecast of a day for the Agenda panel. Wire keys in order: tmin, tmax, libelle, pluie_pct, then moment,
    lever, coucher, heures for today only.
    """

    tmin: Any
    tmax: Any
    label: Any
    rain_percent: Any
    moment: Any = OMITTED
    sunrise: Any = OMITTED
    sunset: Any = OMITTED
    hours: list[WeatherHour] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict; tomorrow carries the first four keys only."""
        out: dict[str, Any] = {
            "tmin": self.tmin,
            "tmax": self.tmax,
            "libelle": self.label,
            "pluie_pct": self.rain_percent,
        }
        add_set(out, ("moment", self.moment), ("lever", self.sunrise), ("coucher", self.sunset))
        if self.hours is not None:
            out["heures"] = [hour.to_dict() for hour in self.hours]
        return out


@dataclass(slots=True)
class WeatherSummary:
    """Today and tomorrow weather of the Agenda panel. Wire keys in order: ville, aujourdhui, demain, releve_a."""

    city: Any
    today: WeatherDay
    tomorrow: WeatherDay | None
    read_at: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "ville": self.city,
            "aujourdhui": self.today.to_dict(),
            "demain": self.tomorrow.to_dict() if self.tomorrow else None,
            "releve_a": self.read_at,
        }


@dataclass(slots=True)
class StripDayWeather:
    """Forecast shown on a day of the home 7-day strip. Wire keys in order: tmax, tmin, libelle, pluie."""

    tmax: Any
    tmin: Any
    label: Any
    rain_percent: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"tmax": self.tmax, "tmin": self.tmin, "libelle": self.label, "pluie": self.rain_percent}


@dataclass(slots=True)
class StripTodayWeather:
    """Today's detailed weather on the home 7-day strip.

    Wire keys in order: ville, tmin, tmax, libelle, pluie, mm, lever, coucher, heures, then mentions when the service
    asks to be named.
    """

    city: Any
    tmin: Any
    tmax: Any
    label: Any
    rain_percent: Any
    rain_mm: Any
    sunrise: Any
    sunset: Any
    hours: list[WeatherHour]
    credits: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        out: dict[str, Any] = {
            "ville": self.city,
            "tmin": self.tmin,
            "tmax": self.tmax,
            "libelle": self.label,
            "pluie": self.rain_percent,
            "mm": self.rain_mm,
            "lever": self.sunrise,
            "coucher": self.sunset,
            "heures": [hour.to_dict() for hour in self.hours],
        }
        add_set(out, ("mentions", self.credits))
        return out


@dataclass(slots=True)
class RunProjection:
    """Race time projected from the best recent run. Wire keys in order: distance_km, temps, allure, cible, ecart_s,
    ref, texte.
    """

    distance_km: Any
    duration: str
    pace: str
    target_pace: str
    gap_s: int
    reference_run: dict[str, Any]
    text: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "distance_km": self.distance_km,
            "temps": self.duration,
            "allure": self.pace,
            "cible": self.target_pace,
            "ecart_s": self.gap_s,
            "ref": self.reference_run,
            "texte": self.text,
        }


@dataclass(slots=True)
class WeekTaskItem:
    """One task of the weekly checklist.

    Wire keys in order: cle, libelle, fait, auto, supprimable, ponctuelle, note, sous, echeance, liste (`note` when a
    Drive order ticked it, `sous` for a task kept until ticked, `echeance` for a task that can move to another day, null
    without a date yet, `liste` for the products of a shopping reminder).
    """

    key: Any
    label: Any
    done: bool
    auto: bool
    removable: bool
    one_off: bool
    note: Any = OMITTED
    subtitle: Any = OMITTED
    due: Any = OMITTED
    products: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the keys that do not apply to this task."""
        out: dict[str, Any] = {
            "cle": self.key,
            "libelle": self.label,
            "fait": self.done,
            "auto": self.auto,
            "supprimable": self.removable,
            "ponctuelle": self.one_off,
        }
        add_set(out, ("note", self.note), ("sous", self.subtitle), ("echeance", self.due), ("liste", self.products))
        return out


@dataclass(slots=True)
class WeekTasks:
    """The weekly checklist of the home page. Wire keys in order: semaine, semaine_iso, libelle, items, faits."""

    iso_week: str
    label: str
    items: list[WeekTaskItem]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict; `semaine` and `semaine_iso` both carry the ISO week."""
        return {
            "semaine": self.iso_week,
            "semaine_iso": self.iso_week,
            "libelle": self.label,
            "items": [item.to_dict() for item in self.items],
            "faits": sum(1 for item in self.items if item.done),
        }


@dataclass(slots=True)
class TodayFigure:
    """One key metric of the home banner. Wire keys in order: theme, libelle, valeur, note, then the
    optional ico, teinte, visuel and sans_visuel carried over from the theme's own KPI, so that the
    home cell draws the same pictogram and mini-chart as in its theme."""

    theme: str
    label: str
    value: Any
    note: Any
    icon: Any = OMITTED
    tint: Any = OMITTED
    visual: Any = OMITTED
    no_visual: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        payload: dict[str, Any] = {"theme": self.theme, "libelle": self.label, "valeur": self.value, "note": self.note}
        add_set(
            payload,
            ("ico", self.icon),
            ("teinte", self.tint),
            ("visuel", self.visual),
            ("sans_visuel", self.no_visual),
        )
        return payload


@dataclass(slots=True)
class DailyFigure:
    """The figure of the day of the today card. Wire keys in order: libelle, valeur, texte, theme."""

    label: str
    value: Any
    text: Any
    theme: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"libelle": self.label, "valeur": self.value, "texte": self.text, "theme": self.theme}


@dataclass(slots=True)
class WeekStripDay:
    """A day of the home 7-day strip before its markers are added.

    Wire keys in order: date, jour, nom, num, auj, marques (`meteo` is added later on the dict when forecast).
    """

    date: str
    short_name: str
    name: str
    number: int
    is_today: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict with an empty marker list."""
        return {
            "date": self.date,
            "jour": self.short_name,
            "nom": self.name,
            "num": self.number,
            "auj": self.is_today,
            "marques": [],
        }


@dataclass(slots=True)
class WeekOverview:
    """The home 7-day strip and today's weather. Wire keys in order: meteo, jours."""

    weather: dict[str, Any] | None
    days: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"meteo": self.weather, "jours": self.days}


@dataclass(slots=True)
class TodayOverview:
    """The home 'Aujourd'hui' card. Wire keys in order: items, sans_heure, priorites, rituels, chiffre, prenom."""

    items: list[ScheduleItem]
    priorities: list[TodayPriority]
    rituals: Any
    figure: dict[str, Any] | None
    first_name: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict (`sans_heure` is always empty)."""
        return {
            "items": [item.to_dict() for item in self.items],
            "sans_heure": [],
            "priorites": [priority.to_dict() for priority in self.priorities],
            "rituels": self.rituals,
            "chiffre": self.figure,
            "prenom": self.first_name,
        }


@dataclass(slots=True)
class MmaAgendaEvening:
    """An MMA evening placed in the agenda; `debut` stays a datetime for the calendar grid."""

    date: str
    start: str
    end: str
    title: str
    short: str
    detail: str
    place: str
    starts_at: datetime.datetime
    names: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "date": self.date,
            "heure": self.start,
            "fin": self.end,
            "titre": self.title,
            "court": self.short,
            "detail": self.detail,
            "lieu": self.place,
            "debut": self.starts_at,
            "noms": self.names,
        }
