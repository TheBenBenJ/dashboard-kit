"""Demo « Apprendre » page of the captures: one invented day of cards, of every domain the collector writes.

Why a module of its own: the page is only judged with all its kinds of cards (picture, word, text without a picture,
long article) and as many of them as in production. Every text is invented.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build_pipeline.shapes import DailyKnowledge  # noqa: E402
from collectors.knowledge import KnowledgeCard  # noqa: E402

SOURCES = "Wikipédia, Wiktionnaire, CNRS Le Journal, NASA"
FILLER = (
    "Les premiers relevés datent du siècle dernier. Ils ont été repris plusieurs fois, avec des instruments de plus "
    "en plus précis, et confirment ce que les habitants racontaient depuis longtemps.",
    "Une équipe y retourne chaque été. Elle mesure, dessine, compare, puis publie ses carnets, que tout le monde peut "
    "consulter librement.",
    "Le lieu reste fragile : le nombre de visiteurs est limité, et un sentier balisé évite de marcher sur les zones "
    "les plus sensibles.",
)
# (domain, title, teaser, colours of the photo or "", source, reading time, extra keys)
CARDS: tuple[tuple[str, str, str, str, str, str, dict[str, Any]], ...] = (
    (
        "Image du jour",
        "Un phare sous la neige, au bout de sa jetée",
        "La lanterne guide les bateaux depuis plus d’un siècle, par tous les temps.",
        "24406b-b9d3ee",
        "Wikimedia Commons",
        "1 min",
        {"credit": "Camille Exemple"},
    ),
    (
        "Ce jour-là",
        "1888 · Premier tramway électrique de la ville",
        "La ligne relie la gare au port en douze minutes, contre quarante à pied.",
        "5b3a1f-e6bf8c",
        "Wikipédia",
        "4 min",
        {"annee": 1888, "suite": True},
    ),
    (
        "Mot du jour",
        "apricité",
        "nom commun · /a.pʁi.si.te/ — Chaleur du soleil en hiver.",
        "",
        "Wiktionnaire",
        "1 min",
        {"mot": "apricité", "nature": "Nom commun", "prononciation": "a.pʁi.si.te"},
    ),
    (
        "Le saviez-vous ?",
        "Pieuvre",
        "Une pieuvre a trois cœurs, et deux d’entre eux s’arrêtent quand elle nage.",
        "5a1f3c-f2a6b4",
        "Wikipédia",
        "3 min",
        {"suite": True},
    ),
    (
        "Science",
        "Comment les arbres se préviennent d’une sécheresse",
        "Sous la forêt, un réseau de champignons relie les racines et transporte des signaux. Une équipe a suivi "
        "pendant quatre étés des hêtres et des chênes voisins : ceux qui manquent d’eau préviennent les autres "
        "en quelques heures, et leurs voisins ferment alors leurs feuilles avant même d’avoir soif.",
        "1c4a2e-a8d8a0",
        "CNRS Le Journal",
        "6 min",
        {"suite": True},
    ),
    (
        "Espace",
        "A Quiet Spiral",
        "This galaxy lies thirty million light-years away and still forms new stars.",
        "141735-8a6be0",
        "NASA · APOD",
        "2 min",
        {"langue": "en"},
    ),
    (
        "Ce jour-là",
        "1951 · Ouverture du premier refuge du massif",
        "Vingt couchettes, un poêle, et la vue sur trois vallées.",
        "2d4a66-cfe0ea",
        "Wikipédia",
        "3 min",
        {"annee": 1951},
    ),
    (
        "Le saviez-vous ?",
        "Fromage de garde",
        "Certaines meules sont retournées à la main chaque semaine pendant deux ans.",
        "",
        "Wikipédia",
        "2 min",
        {},
    ),
    (
        "Article du jour",
        "Le canal des onze écluses",
        "Creusé en trente ans, il franchit la colline par un escalier d’eau encore en service.",
        "1f5560-9fd6cf",
        "Wikipédia",
        "7 min",
        {"suite": True},
    ),
    (
        "Science",
        "Ce que raconte la poussière des glaciers",
        "Chaque couche garde la trace d’un été, d’une éruption ou d’un vent du désert.",
        "3a5a7a-dceaf5",
        "CNRS Le Journal",
        "5 min",
        {},
    ),
    (
        "Le saviez-vous ?",
        "Horloge à eau",
        "La plus ancienne connue mesurait la durée des plaidoiries.",
        "6a4a16-efcf83",
        "Wikipédia",
        "2 min",
        {},
    ),
    (
        "Ce jour-là",
        "1972 · La sonde quitte l’orbite",
        "Elle emporte un disque gravé et trois instruments, tous encore à bord.",
        "2a1f4a-b39be6",
        "Wikipédia",
        "3 min",
        {"annee": 1972},
    ),
    (
        "Science",
        "Des abeilles qui comptent jusqu’à quatre",
        "Une expérience toute simple, avec des formes et du sirop, le montre.",
        "7a5200-ffd566",
        "CNRS Le Journal",
        "4 min",
        {},
    ),
    (
        "Le saviez-vous ?",
        "Escalier à double révolution",
        "Deux personnes peuvent s’y suivre sans jamais se croiser.",
        "4a4038-d9cbb8",
        "Wikipédia",
        "2 min",
        {},
    ),
)


def _content(teaser: str, source: str, extra: dict[str, Any]) -> list[str]:
    """The paragraphs of the reader: a definition for a word, a long text for the articles of CNRS."""
    if "mot" in extra:
        return [teaser.split(" — ")[-1], "Exemple : Ils cherchaient l’apricité sur le banc du port."]
    return [teaser, *FILLER * (3 if source == "CNRS Le Journal" else 1)]


def demo_knowledge() -> dict[str, Any]:
    """The wire form of `savoir`: fourteen cards, as many as a full day of the collector."""
    items = [
        KnowledgeCard(
            domain=domain,
            title=title,
            teaser=teaser,
            image=f"/demo-photo/{colours}.svg" if colours else None,
            link="https://example.org/",
            source=source,
            content=_content(teaser, source, extra),
            reading_time=duration,
            extra=extra,
        ).to_dict()
        for domain, title, teaser, colours, source, duration, extra in CARDS
    ]
    return DailyKnowledge(items=items, source=SOURCES).to_dict()
