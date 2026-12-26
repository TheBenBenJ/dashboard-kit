"""Demo Accueil of the captures: an invented week, the reminders and one reading per section.

Why a module of its own: Accueil is not a theme but day-level data (`semaine`, `tuiles`), and the page is only judged
with a weather curve, marked days and a full right column. Everything is invented and deterministic; the caller gives
the date.
"""

from __future__ import annotations

import datetime
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.admin.tiles import OutlookWaitingMail, outlook_groups  # noqa: E402
from build.calendar.models import (  # noqa: E402
    StripDayWeather,
    StripTodayWeather,
    TodayFigure,
    WeatherDay,
    WeatherHour,
    WeatherSummary,
    WeekMarker,
    WeekOverview,
    WeekStripDay,
)
from core.models import AnalysisBlock, AnalysisPoint, Theme  # noqa: E402

WEEKDAYS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
SHORT_NAME_CHARS = 3
WARMEST_HOUR = 15
MEAN_TEMPERATURE = 8.5
TEMPERATURE_SWING = 4.5
HOURS_PER_DAY = 24
RAINY_HOURS = range(17, 22)
RAIN_CODE = 61  # WMO code of a light rain, as Open-Meteo gives it
CLOUD_CODE = 2


@dataclass(slots=True, frozen=True)
class _DemoReminder:
    """One invented line of the « Rappels » card."""

    title: str
    section: str
    reason: str
    theme: str
    icon: str
    priority: str
    sheet: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form of a `tuiles` entry."""
        out: dict[str, Any] = {
            "titre": self.title,
            "rubrique": self.section,
            "motif": self.reason,
            "theme": self.theme,
            "ico": self.icon,
            "priorite": self.priority,
        }
        if self.sheet:
            out["fiche"] = self.sheet
        return out


def _demo_mail(key: str, verdict: str, subject: str, sender: str, since: str) -> dict[str, Any]:
    """One invented mail to check, in the shape of the Outlook pass."""
    return OutlookWaitingMail(
        key=key,
        folder="inbox" if key.startswith("INBOX") else "junk",
        verdict=verdict,
        subject=subject,
        sender=sender,
        since=since,
        order="",
        confidence=None,
        reason=None,
    ).to_dict()


MAILS_SHEET: dict[str, Any] = {
    "kind": "outlook",
    "groups": outlook_groups(
        [
            _demo_mail("Junk:1", "legitime", "Votre facture de décembre", "facture@exemple.fr", "mer. 23 déc."),
            _demo_mail("Junk:2", "douteux", "Votre nouveau projet vous attend", "contact@exemple.net", "jeu. 24 déc."),
            _demo_mail("INBOX:3", "spam", "Dernière chance : -40 % sur le site", "promo@exemple.com", "mar. 22 déc."),
        ]
    ),
}
FILES_SHEET: dict[str, Any] = {
    "kind": "files",
    "groups": [
        {
            "title": "En vrac, à côté de sous-dossiers",
            "count": 6,
            "action": "Range chaque fichier dans un sous-dossier, ou crée-en un pour eux.",
            "folders": [
                {
                    "label": "iCloud › Papiers",
                    "count": 6,
                    "files": [{"name": f"Document {n}.pdf", "meta": "0,4 Mo"} for n in range(1, 7)],
                }
            ],
        },
        {
            "title": "Mal nommés",
            "count": 2,
            "action": "Renomme-les.",
            "files": [
                {"name": "scan0001.pdf", "folder": "iCloud › Papiers", "why": "nom donné par le scanner"},
                {"name": "IMG_2231.jpg", "folder": "Drive › Maison", "why": "nom donné par l’appareil photo"},
            ],
        },
    ],
}

FORECASTS = (
    StripDayWeather(tmax=11, tmin=4, label="nuageux", rain_percent=20),
    StripDayWeather(tmax=9, tmin=3, label="pluie", rain_percent=80),
    StripDayWeather(tmax=7, tmin=1, label="ensoleillé", rain_percent=0),
    StripDayWeather(tmax=8, tmin=0, label="ensoleillé", rain_percent=5),
    StripDayWeather(tmax=10, tmin=4, label="couvert", rain_percent=25),
    StripDayWeather(tmax=12, tmin=7, label="averses", rain_percent=65),
    StripDayWeather(tmax=11, tmin=6, label="nuageux", rain_percent=30),
)

# by day from today
MARKERS: dict[int, tuple[WeekMarker, ...]] = {
    0: (
        WeekMarker("agenda", "10:30", "Point projet", "Visio, 45 min", "a-traiter", end="11:15"),
        WeekMarker("cardio", "17:30", "Marche facile", "30 min, à plat", "forme"),
        WeekMarker("sport", "21:00", "Rennes - Lyon", "Ligue 1 · beIN Sports 1", "foot"),
    ),
    1: (WeekMarker("courses", "18:00", "Drive à retirer", "Carrefour, 24 articles", "courses"),),
    2: (WeekMarker("agenda", "12:30", "Repas de famille", "Chez Camille", "a-traiter"),),
    3: (
        WeekMarker("muscu", "", "Haut du corps", "Séance légère, 25 min", "forme"),
        WeekMarker("budget", "", "Assurance habitation", "18,90 €", "budget"),
    ),
    5: (WeekMarker("agenda", "09:15", "Rendez-vous dentiste", "12 rue de l’Exemple", "a-traiter"),),
}

REMINDERS = (
    _DemoReminder("Prendre le traitement du soir", "Santé", "21 h", "pacing", "sante", "haute"),
    _DemoReminder(
        "8 fichiers à ranger", "Fichiers", "iCloud, « À trier »", "a-traiter", "dossier", "moyenne", FILES_SHEET
    ),
    _DemoReminder(
        "3 mails à vérifier", "Outlook", "Classés en indésirables", "a-traiter", "mail", "basse", MAILS_SHEET
    ),
)

PICTURE_PATH = re.compile(r"/demo-photo/([0-9a-f]{6})-([0-9a-f]{6})\.svg")


@dataclass(slots=True, frozen=True)
class _DemoReading:
    """The invented reading of one section: its headline, then the (label, value) of its points."""

    theme: str
    name: str
    headline: str
    points: tuple[tuple[str, str], ...]
    eyebrow: str = "Lecture"
    # the sentence of each point, as the real readings write one beside the figure
    sentences: tuple[str, ...] = ()

    def to_block(self) -> dict[str, Any]:
        """The wire form of its `analyse` block."""
        sentences = self.sentences or ("",) * len(self.points)
        points = [
            AnalysisPoint(tone="info", title=f"{label}.", text=sentence, value=value)
            for (label, value), sentence in zip(self.points, sentences, strict=True)
        ]
        return AnalysisBlock(eyebrow=self.eyebrow, title=self.headline, points=points).to_dict()


# one headline of each kind: a figure, a percentage, a status, a sentence
READINGS = (
    _DemoReading(
        "budget",
        "Budget",
        "142 € de marge cette semaine, encore 4 jours",
        (("Semaine", "94 €"), ("Alimentation", "61 €"), ("Ce mois", "550 €")),
        sentences=(
            "Dépensés depuis lundi, sur les 236 € prévus. Il reste quatre jours, dont le week-end.",
            "Deux passages au supermarché et une boulangerie, un peu moins que la semaine dernière.",
            "Il reste 250 € d’ici la fin du mois, l’assurance de vendredi déjà comptée.",
        ),
    ),
    _DemoReading(
        "finances",
        "Investissement",
        "+4,4 % sur le panier en 3 mois",
        (("ETF", "+3,9 %"), ("Cryptos", "+5,4 %"), ("Portefeuille", "2 480 €")),
    ),
    _DemoReading(
        "patrimoine",
        "Patrimoine",
        "42 k€ de patrimoine net",
        (("Trésorerie", "18 000 €"), ("Placements", "24 500 €")),
    ),
    _DemoReading(
        "freelance",
        "Freelance",
        "68 % du chiffre annuel facturé",
        (("Facturé", "34 000 €"), ("À sortir", "820 €")),
    ),
    _DemoReading(
        "sante", "Santé", "7 400 pas par jour cette semaine", (("Sommeil", "7 h 40"), ("Calories", "2 100 kcal"))
    ),
    _DemoReading(
        "pacing",
        "Pacing",
        "Feu vert : pas d’effort chargé hier ni avant-hier",
        (("Ce matin", "7 h 40"), ("Réserve", "12 jours")),
    ),
    _DemoReading(
        "forme",
        "Forme",
        "18,4 km courus en 4 semaines, repos demain",
        (("Aujourd’hui", "Marche"), ("Course", "5,0 km")),
    ),
    _DemoReading(
        "courses", "Courses", "Drive commandé, retrait demain à 18 h", (("Articles", "24"), ("Repas à prévoir", "3"))
    ),
)

# a section can have two readings: both are in the « Lecture » view
SECOND_READINGS = (
    _DemoReading(
        "freelance",
        "Freelance",
        "Trois missions à regarder",
        (("Développeur web", "450 €"), ("Refonte d’un site", "420 €")),
        eyebrow="Lecture des missions",
    ),
)

# the four cells of the home banner, in the order of build/calendar/today.py (`HOME_FIGURES`)
FIGURES = (
    TodayFigure("pacing", "Récupération", "72 / 100", "nuit de 7 h 40", icon="rk-lever", tint="d-energie"),
    TodayFigure("sante", "FC au repos", "54 bpm", "habituelle", icon="sante", tint="d-coeur"),
    TodayFigure("budget", "Épargne du mois", "300 €", "sur 400 € visés", icon="rk-tirelire", tint="rk-vert"),
    TodayFigure("patrimoine", "Patrimoine net", "42 500 €", "+350 € ce mois", icon="patrimoine", tint="rk-c-violet"),
)


def demo_home_week(today: datetime.date) -> dict[str, Any]:
    """The wire form of `semaine`: today's hourly weather and the seven days with their markers."""
    temperatures = {
        hour: MEAN_TEMPERATURE + TEMPERATURE_SWING * math.cos((hour - WARMEST_HOUR) * math.tau / HOURS_PER_DAY)
        for hour in range(7, HOURS_PER_DAY)
    }
    hours = [
        WeatherHour(
            hour=f"{hour:02d}",
            temperature=round(temperature),
            rain=70 if hour in RAINY_HOURS else 10,
            code=RAIN_CODE if hour in RAINY_HOURS else CLOUD_CODE,
            exact_temperature=round(temperature, 1),
        )
        for hour, temperature in temperatures.items()
    ]
    weather = StripTodayWeather(
        city="Rennes",
        tmin=4,
        tmax=13,
        label="nuageux",
        rain_percent=70,
        rain_mm=2.4,
        sunrise="08:52",
        sunset="17:14",
        hours=hours,
    )
    days = []
    for offset, forecast in enumerate(FORECASTS):
        date = today + datetime.timedelta(days=offset)
        name = WEEKDAYS[date.weekday()]
        day = WeekStripDay(
            date=date.isoformat(),
            short_name=name[:SHORT_NAME_CHARS],
            name=name,
            number=date.day,
            is_today=offset == 0,
        ).to_dict()
        day["marques"] = [marker.to_dict() for marker in MARKERS.get(offset, ())]
        day["meteo"] = forecast.to_dict()
        days.append(day)
    return WeekOverview(weather=weather.to_dict(), days=days).to_dict()


def demo_weather(now: datetime.datetime) -> dict[str, Any]:
    """The wire form of `meteo_du_lieu`. The sun is up at the hour of the capture: `--dark` shows the night."""
    first, last = now.replace(hour=0, minute=1), now.replace(hour=23, minute=59)
    half_day = datetime.timedelta(hours=4)
    today = WeatherDay(
        tmin=5,
        tmax=13,
        label="Partiellement nuageux",
        rain_percent=10,
        moment="",
        sunrise=max(first, now - half_day).strftime("%H:%M"),
        sunset=min(last, now + half_day).strftime("%H:%M"),
        hours=[WeatherHour(f"{hour:02d}", 5 + min(hour, HOURS_PER_DAY - hour) // 2, 10) for hour in range(0, 24, 2)],
    )
    return WeatherSummary("Rennes", today, WeatherDay(6, 12, "Averses", 60), now.isoformat()).to_dict()


def demo_reminders() -> list[dict[str, Any]]:
    """The wire form of `tuiles`, one line per priority."""
    return [reminder.to_dict() for reminder in REMINDERS]


def demo_figures() -> list[dict[str, Any]]:
    """The wire form of `chiffres`, the banner of daily figures."""
    return [figure.to_dict() for figure in FIGURES]


def demo_picture(path: str) -> bytes | None:
    """The invented photo served at `path` (two hills under a sky, in the colours of its name), or None.

    Served by the capture itself: the page only accepts an address as a picture, and a capture reads no network.
    """
    match = PICTURE_PATH.fullmatch(path)
    if match is None:
        return None
    dark, light = match.groups()
    return (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 800 450'>"
        f"<rect width='800' height='450' fill='#{light}'/><circle cx='590' cy='130' r='58' fill='#fff' opacity='.7'/>"
        f"<path d='M0 320 240 170 460 330 620 230 800 340V450H0z' fill='#{dark}'/></svg>"
    ).encode()


def add_home_readings(themes: list[dict[str, Any]]) -> None:
    """Give a reading to each section Home sums up: added first in a theme that has none, else as a new theme.

    The new themes go before the admin screens; those the demo already draws keep all their blocks.
    """
    by_id = {theme["id"]: theme for theme in themes}
    first_admin = next((index for index, theme in enumerate(themes) if theme.get("admin")), len(themes))
    added = []
    for section in READINGS:
        reading = section.to_block()
        if section.theme in by_id:
            by_id[section.theme]["blocs"].insert(0, reading)
        else:
            added.append(Theme(id=section.theme, title=section.name, blocks=[reading]).to_dict())
    themes[first_admin:first_admin] = added
    for section in SECOND_READINGS:
        theme = next(theme for theme in themes if theme["id"] == section.theme)
        theme["blocs"].append(section.to_block())
