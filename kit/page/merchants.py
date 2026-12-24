"""Readable names for the labels of a bank statement."""

from __future__ import annotations

import re

VOWELS = re.compile(r"[aeiouyàâäéèêëîïôöùûü]", re.IGNORECASE)
CARD_DAY = re.compile(r"\b(?:du\s+)?\d{2}[/.]\d{2}(?:[/.]\d{2,4})?\b")
PAYMENT = re.compile(
    r"^(?:cb|carte|prlv|prelevement|prélèvement|paiement|achat)\b\s*(?:cb\b|sepa\b|par carte\b)?\s*", re.I
)
TRANSFER = re.compile(r"^vir(?:ement)?\b\s*(?:inst(?:antane|antané)?\b\s*|sepa\b\s*)?(vers\s+)?", re.I)
READER = re.compile(r"^(?:klarna|hpy|sumup|zettle|paypal|sq)\s*\*\s*", re.I)  # the terminal, not the shop
SITE = re.compile(r"([a-z0-9][\w-]*)\.(?:com|fr|eu|net|org|io|co|de|es|it|uk)\b", re.I)
SHORT_WORD = 2
LINKS = frozenset("à au aux d de des du en et l la le les sur".split())


def merchant_key(label: str) -> str:
    """What two operations of the same shop have in common."""
    return " ".join(PAYMENT.sub("", CARD_DAY.sub("", label).replace("…", "").strip()).lower().split())


def _word(word: str) -> str:
    """Capitals only for initials: a name without a vowel. The small words between two others have none."""
    if word.lower() in LINKS:
        return word.lower()
    if not word.isalpha() or len(word) <= SHORT_WORD:
        return word
    return word.upper() if not VOWELS.search(word) else word.capitalize() if word.isupper() else word


def merchant_name(label: str) -> str:
    """« CB CARREFOUR CITY 23/12 » reads « Carrefour City »."""
    text = PAYMENT.sub("", CARD_DAY.sub("", label).replace("…", "").strip(" ,.-"))
    text = TRANSFER.sub(lambda match: f"Virement {'vers ' if match[1] else ''}", text).strip()
    text = READER.sub("", text)
    site = SITE.match(text)
    words: list[str] = []
    for word in (site[1] if site else text.replace("*", " ")).split():
        if not words or word.lower() != words[-1].lower():
            words.append(_word(word))
    name = " ".join(words)
    return name[:1].upper() + name[1:] or label
