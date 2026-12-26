"""What the « Discuter » panel sends to the model: the section's figures, Pacing, the memory card and the exchange.

Pure functions: the caller reads the files. The blocks of the page are cut down to what a reader needs: drawing keys and
anything that places the owner on a map (GPS track, place, links) are left out, and the whole is bounded because it is
sent again with every message, on the same Claude subscription as the coding agents.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from core.owner import owner
from core.section_chat_store import MODEL, ChatMessage, MemoryCard

# Every section outside administration that has figures of its own to talk about.
SECTIONS = {
    "a-traiter": "À traiter",
    "foot": "Sport",
    "actu": "Actu",
    "budget": "Budget",
    "finances": "Investissement",
    "patrimoine": "Patrimoine",
    "freelance": "Freelance",
    "sante": "Santé",
    "pacing": "Traitement",
    "forme": "Forme",
    "courses": "Courses",
    "voiture": "Voiture",
}
# Sections that overlap read each other's memory card; the figures stay those of the section on screen.
CARD_GROUPS = (("sante", "pacing", "forme"), ("budget", "finances", "patrimoine", "freelance"))
HEALTH_SECTIONS = CARD_GROUPS[0]
PACING_SECTIONS = (*HEALTH_SECTIONS, "a-traiter")  # planning a day also depends on the energy of the day
PACING_BLOCKS = ("pacing_jour", "analyse", "pacing_palier")
SKIPPED_BLOCKS = ("note",)
# Drawing, links and places: useless or too private for the conversation.
SKIPPED_KEYS = frozenset(
    {
        "ico",
        "icone",
        "teinte",
        "couleur",
        "ton",
        "tons",
        "viz",
        "visuel",
        "marque",
        "photo",
        "photos",
        "image",
        "images",
        "logo",
        "trace",
        "lieu",
        "lien",
        "liens",
        "url",
        "carte",
        "position",
        "lat",
        "lon",
        "note_indice",
        "vin",
        "immatriculation",
    }
)
# An IBAN, or a long run of digits (contract, account, customer): of no use to an answer.
_REFERENCE_RE = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b|\d{8,}")
TEXT_MAX_CHARS = 600
LIST_MAX_ITEMS = 60  # the last ones: the recent days
BLOCK_MAX_CHARS = 20_000  # the agenda and the month of the budget are the largest
SECTION_MAX_CHARS = 40_000
PACING_MAX_CHARS = 12_000
FILE_MAX_CHARS = 8_000
HISTORY_MAX_MESSAGES = 24
HISTORY_MAX_CHARS = 16_000


@dataclass(slots=True)
class ChatContext:
    """Everything one message is sent with."""

    section: str
    today: str
    brief: dict[str, Any]
    health_file: str
    cards: dict[str, MemoryCard]  # by section, those of `card_sections`
    history: list[ChatMessage]
    message: str
    extra: list[dict[str, Any]] = field(default_factory=list)  # figures the page loads outside the day's data


def card_sections(section: str) -> tuple[str, ...]:
    """The sections whose memory card is read in `section`, itself included."""
    return next((group for group in CARD_GROUPS if section in group), (section,))


def mask_references(text: str) -> str:
    """`text` without its IBANs and long account, contract or customer numbers."""
    return _REFERENCE_RE.sub("…", text)


def _shorten(values: list[Any]) -> list[Any]:
    """At most `LIST_MAX_ITEMS`: a series evenly thinned out, its last value kept; the last ones of anything else.

    The labels and the values of a chart have the same length, so they stay aligned.
    """
    excess = len(values) - LIST_MAX_ITEMS
    if excess <= 0:
        return values
    if any(isinstance(item, dict | list) for item in values):
        return values[excess:]
    last = len(values) - 1
    return [values[round(rank * last / (LIST_MAX_ITEMS - 1))] for rank in range(LIST_MAX_ITEMS)]


def prune(value: Any) -> Any:
    """`value` without its drawing, link and place keys, nor its empty ones; references masked, long parts cut."""
    if isinstance(value, dict):
        kept = {key: prune(item) for key, item in value.items() if key not in SKIPPED_KEYS}
        return {key: item for key, item in kept.items() if item not in (None, "", [], {})}
    if isinstance(value, list):
        return [prune(item) for item in _shorten(value)]
    if isinstance(value, str):
        return mask_references(value[:TEXT_MAX_CHARS])
    return value


def _size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False))


def theme_blocks(
    brief: dict[str, Any], theme_id: str, limit: int, only: tuple[str, ...] | None = None
) -> list[dict[str, Any]]:
    """The pruned blocks of a theme within `limit` characters; a block that does not fit leaves its title only."""
    themes: list[dict[str, Any]] = brief.get("themes", [])
    theme = next((theme for theme in themes if theme.get("id") == theme_id), {})
    blocks: list[dict[str, Any]] = []
    used = 0
    for block in theme.get("blocs", []):
        kind = block.get("type")
        if kind in SKIPPED_BLOCKS or (only is not None and kind not in only):
            continue
        slim = prune(block)
        size = _size(slim)
        if size > BLOCK_MAX_CHARS or used + size > limit:
            slim = {"type": kind, "titre": str(block.get("titre") or "")[:TEXT_MAX_CHARS], "non_transmis": True}
            size = _size(slim)
        blocks.append(slim)
        used += size
    return blocks


def history_lines(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    """The latest exchanges, oldest first, within the size limit; answers that never came are left out."""
    lines: list[dict[str, Any]] = []
    used = 0
    for message in reversed(messages[-HISTORY_MAX_MESSAGES:]):
        if not message.text:
            continue
        used += len(message.text)
        if used > HISTORY_MAX_CHARS:
            break
        line: dict[str, Any] = {
            "de": "toi, le modèle" if message.role == MODEL else owner().first_name,
            "texte": message.text,
        }
        if message.validated:
            line["valide"] = list(message.validated.values())
        lines.append(line)
    return lines[::-1]


def build_prompt(context: ChatContext) -> str:
    """The JSON text given to the model on its standard input (prompts/section-chat.md says how to read it)."""
    figures = theme_blocks(context.brief, context.section, SECTION_MAX_CHARS) + prune(context.extra)
    if context.section == "pacing":  # these blocks are already in the `pacing` part
        figures = [block for block in figures if block.get("type") not in PACING_BLOCKS]
    payload: dict[str, Any] = {
        "rubrique": SECTIONS[context.section],
        "aujourdhui": context.today,
        "donnees": figures or "indisponibles pour l'instant",
    }
    if context.section in PACING_SECTIONS:
        pacing = theme_blocks(context.brief, "pacing", PACING_MAX_CHARS, PACING_BLOCKS)
        payload["pacing"] = pacing or "indisponible pour l'instant"
    if context.section in HEALTH_SECTIONS:
        payload["dossier_sante"] = context.health_file[:FILE_MAX_CHARS]
    payload |= {
        "fiches_memoire": {SECTIONS[name]: card.text for name, card in context.cards.items() if card.text},
        "discussion": history_lines(context.history),
        "message": context.message,
    }
    return json.dumps(payload, ensure_ascii=False)
