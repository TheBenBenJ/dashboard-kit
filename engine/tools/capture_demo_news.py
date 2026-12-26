"""Demo « Actu » theme of the captures: the reading of the day, six stories of France and six of the world.

Why a module of its own: the page is only judged as full as in production, where each list holds five or six
illustrated stories of varied sections. Every story is invented. The section is read from the first segment of the
address, as in the addresses of Le Monde. The caller gives the date.
"""

from __future__ import annotations

import datetime
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.formatters import MONTH_ABBREVIATIONS  # noqa: E402
from build.health.readings import reading_subjects  # noqa: E402
from core.models import AnalysisBlock, AnalysisPoint, LinkItem, LinksBlock, Theme  # noqa: E402

SOURCE = "Le Monde"


@dataclass(slots=True, frozen=True)
class _DemoStory:
    """One invented story: its section, its time of the day and the two colours of its photo."""

    title: str
    summary: str
    section: str
    time: str
    colours: str

    def to_item(self, today: datetime.date) -> LinkItem:
        """The link of the list, dated as the page dates the articles of a feed."""
        return LinkItem(
            title=self.title,
            summary=self.summary,
            url=f"https://example.org/{self.section}/article/{self.colours}.html",
            source=SOURCE,
            date=f"{today.day} {MONTH_ABBREVIATIONS[today.month - 1]} {self.time}",
            image=f"/demo-photo/{self.colours}.svg",
        )


FRANCE = (
    _DemoStory(
        "Le nouveau tramway ouvre ses portes au printemps, après cinq ans de travaux",
        "La ligne desservira douze communes et doit transporter 80 000 voyageurs par jour.",
        "transports",
        "7 h 40",
        "3b5b92-c98f6b",
    ),
    _DemoStory(
        "Les députés adoptent la réforme des bibliothèques",
        "Le texte prévoit une ouverture le dimanche dans les grandes villes.",
        "politique",
        "7 h 12",
        "6b4a7d-d8a7a0",
    ),
    _DemoStory(
        "Les prix de l’électricité baisseront en février",
        "La baisse atteindrait 4 % pour un foyer au tarif réglementé.",
        "economie",
        "6 h 55",
        "7a5a1c-ecc873",
    ),
    _DemoStory(
        "Les haies reviennent dans les campagnes",
        "Plus de mille kilomètres ont été replantés en un an.",
        "planete",
        "6 h 30",
        "1f5a3a-9fd3a0",
    ),
    _DemoStory(
        "Au lycée, une heure de lecture par jour",
        "Une centaine d’établissements ont essayé la mesure cet automne.",
        "education",
        "6 h 02",
        "8a3b4a-f0b6a8",
    ),
    _DemoStory(
        "Un vaccin contre la bronchiolite proposé à tous les nourrissons",
        "La campagne commence dans les maternités dès janvier.",
        "sante",
        "5 h 48",
        "2a5d7a-a9d6ea",
    ),
)
WORLD = (
    _DemoStory(
        "Un accord trouvé pour protéger la haute mer",
        "Soixante pays s’engagent à créer des réserves marines d’ici à 2030.",
        "international",
        "7 h 25",
        "0f5c6e-7fc4b8",
    ),
    _DemoStory(
        "L’Union européenne s’accorde sur son budget",
        "Les Vingt-Sept ont négocié toute la nuit à Bruxelles.",
        "europe",
        "7 h 05",
        "26356e-9fb2ee",
    ),
    _DemoStory(
        "Au Kenya, le plus grand parc solaire de la région",
        "Il alimentera près de deux millions de foyers.",
        "afrique",
        "6 h 41",
        "8a4a1c-f4b56a",
    ),
    _DemoStory(
        "Au Japon, un train sans conducteur entre en service",
        "La ligne relie deux villes en quarante minutes.",
        "asie-pacifique",
        "6 h 10",
        "5a2a5e-dba6e2",
    ),
    _DemoStory(
        "Au Chili, un télescope géant voit sa première lumière",
        "Ses images seront dix fois plus nettes que celles de ses aînés.",
        "ameriques",
        "5 h 52",
        "1b2140-7a5cc0",
    ),
    _DemoStory(
        "Un cessez-le-feu prolongé d’un mois",
        "Les deux parties reprendront les discussions en janvier.",
        "proche-orient",
        "5 h 30",
        "6e3a26-e0a184",
    ),
)
# (subject, what the headlines say)
READING_POINTS = (
    ("Politique.", "Les députés adoptent la réforme des bibliothèques."),
    ("Économie.", "Les prix de l’électricité baisseront en février."),
    ("International.", "Un cessez-le-feu est prolongé d’un mois."),
    ("Climat.", "Soixante pays veulent protéger la haute mer."),
)


def demo_news_theme(today: datetime.date) -> dict[str, Any]:
    """The « Actu » theme: the reading of the day, then France and Monde."""
    points = [AnalysisPoint(tone="info", title=subject, text=text) for subject, text in READING_POINTS]
    lists = [
        LinksBlock(title=title, items=[story.to_item(today) for story in stories])
        for title, stories in (("France", FRANCE), ("Monde", WORLD))
    ]
    reading = AnalysisBlock(eyebrow="Lecture du jour", title="Réforme votée, trêve prolongée", points=points)
    theme = Theme(id="actu", title="Actu", blocks=[reading, *lists]).to_dict()
    reading_subjects([theme])
    return theme
