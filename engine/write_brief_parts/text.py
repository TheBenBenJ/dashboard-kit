"""Pure text helpers and the patterns used to validate model-generated French text."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Any

FINGERPRINT_CHARS = 16
SLUG_DEFAULT_WORDS = 6

_SOURCE_WORDS = r"(?:source|connecteur|gmail|serveur|site|api|service|flux|agenda|calendrier|sheet|relevé|données)"
# A player "indisponible" is allowed: only data sources must not be reported as unavailable.
FAILURE_PATTERN = re.compile(
    r"injoignable|faute de lecture|délai dépassé|n'a pas répondu|pas encore publié|aucun onze|"
    + _SOURCE_WORDS
    + r"\w*[^.]{0,30}?(?:indisponible|non (?:re)?lue?s?|muet)|"
    r"pas pu (?:être )?(?:lu|relu|joindre)",
    re.I,
)
ADVICE_PATTERN = re.compile(
    r"\b(?:achète|achetez|vends|vendez)\b|"
    r"\brenforce[rz]? (?:ta|tes|ton) (?:position|ligne|épargne)|"
    r"\binvesti[rs] (?:dans|sur|en)\b|placement conseill|mise conseill",
    re.I,
)
SECOND_PERSON_PATTERN = re.compile(r"\b(?:vous|votre|vos)\b", re.I)
COINCIDENCE_PATTERN = re.compile(r"coïncid|même jour|même heure|en même temps|au même moment", re.I)
RELATIVE_TIME_PATTERN = re.compile(
    r"\b(avant-hier|après-demain|hier|demain|aujourd'hui|ce soir|ce matin|cette nuit|ce week-end|cette semaine)\b", re.I
)
PRESSURE_PATTERN = re.compile(r"rattrap|forcer|pousse[rz]? |objectif de pas|feu vert|marge pour une séance", re.I)


def remove_accents(text: str) -> str:
    """Lowercase `text` and strip its diacritics."""
    return "".join(
        char for char in unicodedata.normalize("NFD", str(text).lower()) if unicodedata.category(char) != "Mn"
    )


def slugify(text: str, limit: int = SLUG_DEFAULT_WORDS) -> str:
    """Lowercase ASCII slug of the first `limit` words of `text` (`x` when nothing remains)."""
    return "-".join(re.findall(r"[a-z0-9]+", remove_accents(text))[:limit]) or "x"


def split_words(text: str) -> list[str]:
    """Whitespace-separated words that contain at least one word character."""
    return [word for word in str(text).split() if re.search(r"\w", word)]


def format_euros(amount: float, decimals: int = 0) -> str:
    """French euro amount: space as thousands separator, comma as decimal mark."""
    formatted = f"{abs(amount):,.{decimals}f}".replace(",", " ").replace(".", ",")
    return ("-" if amount < 0 else "") + formatted + " €"


def data_fingerprint(data: Any) -> str:
    """Short stable hash of JSON-serializable data, used to detect changed model input."""
    return hashlib.sha1(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:FINGERPRINT_CHARS]


def numbers_in_text(text: str) -> set[str]:
    """Extract numbers while removing French thousands separators."""
    text = re.sub(r"(?<=\d)[  \xa0](?=\d{3}\b)", "", str(text))
    return set(re.findall(r"\d+(?:,\d+)?", text))


def missing_proper_names(text: str, data: Any) -> list[str]:
    """Find capitalized names in the text that do not appear in the supplied data."""
    normalized_data = remove_accents(json.dumps(data, ensure_ascii=False))
    missing_names: list[str] = []
    for sentence in re.split(r"(?<=[.!?:;])\s+|\n+", str(text)):
        for index, word in enumerate(re.findall(r"[A-Za-zÀ-ÿ’'-]+", sentence)):
            name = re.split(r"[’']", word)[-1]
            if (
                index
                and len(name) > 2
                and name[0].isupper()
                and not name.isupper()
                and remove_accents(name) not in normalized_data
            ):
                missing_names.append(name)
    return list(dict.fromkeys(missing_names))


def normalize_generated_text(text: str) -> str:
    """Replace dashes by commas and collapse whitespace in generated text."""
    text = re.sub(r"\s*[—–]\s*", ", ", str(text)).strip()
    return re.sub(r"\s+", " ", text)
