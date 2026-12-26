"""Le Monde sections used to pick France and world headlines for the Actu reading."""

from __future__ import annotations

import re

USUAL_NEWSPAPER = "Le Monde"
CHOSEN_FEED = "choisis"  # the feed of web-data.json with the newspapers the person chose (collectors/web.py)
# The sections a person can put a newspaper in, in this order; those they named come after, by name.
CHOSEN_SECTIONS = (
    "À la une",
    "Ta région",
    "Pays",
    "Monde",
    "Économie",
    "Sport",
    "Tech",
    "Sciences",
    "Santé",
    "Culture",
)
WORLD_SECTIONS = {
    "international",
    "afrique",
    "ameriques",
    "asie-pacifique",
    "europe",
    "proche-orient",
    "ukraine",
    "guerre-en-ukraine",
}

FRANCE_SECTIONS = {
    "politique",
    "societe",
    "economie",
    "planete",
    "police-justice",
    "education",
    "sante",
    "sciences",
    "campus",
    "emploi",
    "france",
    "logement",
    "les-decodeurs",
    "climat",
    "energie",
    "transports",
    "religions",
    "immigration",
}


def news_category_from_url(url: str | None) -> str:
    """First path segment of a Le Monde article URL (its section), empty when the URL has none."""
    match = re.match(r"https?://[^/]+/([^/]+)/", url or "")
    return match.group(1) if match else ""
