"""Demo answers of the sources behind the « En direct » views: invented dispatches and prices, in their real formats.

Why fake the sources and not the routes: the real parsing, merging and valuation then run in every capture. The sessions
start shortly after midnight, so that a capture taken at any hour shows a day under way.
"""

from __future__ import annotations

import datetime
import email.utils
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.paths import config_path  # noqa: E402

QUOTES_HOST = "query1.finance.yahoo.com"
STEP_SECONDS = 300
SESSION_SECONDS = 12 * 3600
WAVE_SECONDS = 7000


@dataclass(slots=True, frozen=True)
class _DemoDispatch:
    """One invented dispatch: which thread and newsroom it comes from, its age and the colours of its photo."""

    host: str
    minutes: int
    title: str
    colours: str
    business: bool = False

    def to_item(self, now: datetime.datetime) -> str:
        """The entry of the RSS feed."""
        date = email.utils.format_datetime(now - datetime.timedelta(minutes=self.minutes))
        return (
            f"<item><title>{self.title}</title><link>https://{self.host}/international/{self.colours}.html</link>"
            f"<description>Une dépêche inventée pour les captures.</description><pubDate>{date}</pubDate>"
            f'<enclosure type="image/svg+xml" url="/demo-photo/{self.colours}.svg"/></item>'
        )


DISPATCHES = (
    _DemoDispatch(
        "www.lefigaro.fr", 2, "Le pont suspendu rouvre à la circulation avec deux mois d’avance", "3b5b92-c98f6b"
    ),
    _DemoDispatch("www.francetvinfo.fr", 9, "Météo : le retour du soleil attendu sur la moitié ouest", "2f6f5e-d9c27a"),
    _DemoDispatch("www.lemonde.fr", 21, "Une équipe européenne cartographie le fond de l’Atlantique", "24476b-8fb8c9"),
    _DemoDispatch("www.bfmtv.com", 34, "Grève levée dans les ports, les ferries repartent ce soir", "5b3f6e-d79a8b"),
    _DemoDispatch("www.francetvinfo.fr", 48, "Les musées gratuits un dimanche de plus par mois", "7a4b3a-e0b98f"),
    _DemoDispatch("www.lefigaro.fr", 63, "Un village breton élu plus beau marché de France", "3f6b45-c9d6a0"),
    _DemoDispatch("www.lemonde.fr", 82, "Le télescope franco-chilien livre ses premières images", "1f2a52-9a86c4"),
    _DemoDispatch("www.bfmtv.com", 107, "Le train de nuit Paris–Milan annoncé pour l’automne", "4a4f66-cfa27e"),
    _DemoDispatch(
        "www.lefigaro.fr", 12, "Le Livret A gardera son taux au prochain trimestre", "34566b-c7b07a", business=True
    ),
    _DemoDispatch(
        "www.francetvinfo.fr", 38, "Les prix de l’électricité reculent sur le marché", "2d5f73-e3c56e", business=True
    ),
    _DemoDispatch(
        "www.bfmtv.com", 71, "Un fabricant de vélos ouvre deux usines dans l’Ain", "5d6b3a-d8b48c", business=True
    ),
    _DemoDispatch(
        "www.lemonde.fr",
        95,
        "La Banque centrale garde ses taux et surveille les salaires",
        "3a3f5c-b9a6c8",
        business=True,
    ),
)


def _feed(url: str, now: datetime.datetime) -> bytes:
    """The feed of a newsroom."""
    is_business = "eco" in url
    items = [entry.to_item(now) for entry in DISPATCHES if entry.host in url and entry.business == is_business]
    return f"<rss><channel>{''.join(items)}</channel></rss>".encode()


def _configured_lines() -> list[dict[str, Any]]:
    """Every line and landmark of the configuration."""
    finances = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))["finances"]
    return [*finances["lignes"], *finances["indices"]]


def _demo_price(rank: int) -> float:
    """An invented price: each line has its own size."""
    return 40.0 + 37.5 * rank


def _session(rank: int, now: datetime.datetime) -> dict[str, Any]:
    """The day of one line, a wave of its own over a slow climb or fall."""
    start = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    end = int(now.timestamp())
    moments = [*range(start, end, STEP_SECONDS), end]
    reference = _demo_price(rank)
    slope = (0.9, 0.5, -1.3, 2.2, -0.6)[rank % 5] / 100
    closes = [
        round(
            reference
            * (1 + slope * (t - start) / max(end - start, 1) + 0.003 * math.sin((t - start) / WAVE_SECONDS + rank)),
            4,
        )
        for t in moments
    ]
    return {
        "timestamp": moments,
        "close": closes,
        "previousClose": reference,
        "start": start,
        "end": max(start + SESSION_SECONDS, end + STEP_SECONDS),
    }


def demo_download(url: str, now: datetime.datetime) -> bytes:
    """What the source at `url` would answer."""
    if QUOTES_HOST not in url:
        return _feed(url, now)
    lines = _configured_lines()
    return json.dumps({line["symbole"]: _session(rank, now) for rank, line in enumerate(lines)}).encode()


def demo_saved_quotes(now: datetime.datetime) -> list[dict[str, Any]]:
    """The quotes of the ten-minute round, with the price of the statement day."""
    day = (now - datetime.timedelta(days=30)).date().isoformat()
    return [
        {**line, "devise": "EUR", "dernier": _demo_price(rank), "serie": [[day, _demo_price(rank)]]}
        for rank, line in enumerate(_configured_lines())
    ]


def demo_notifications_sent(now: datetime.datetime) -> list[dict[str, Any]]:
    """One notification that has just reached the phone."""
    moment = int((now - datetime.timedelta(seconds=20)).timestamp())
    return [{"time": moment, "title": "Colis arrivé", "message": "Au Relais Démo jusqu’à 19 h", "state": "sent"}]
