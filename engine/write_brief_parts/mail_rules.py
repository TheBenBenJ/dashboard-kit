"""Deterministic mail rules: sender domain and brand, mail identity, triage without the model."""

from __future__ import annotations

import hashlib

from .mail_constants import BRAND_LABELS, WEBMAIL_PATTERN
from .shapes import MailTriage, RawMail, RuleTriage
from .text import slugify

MAIL_KEY_CHARS = 16
EXCERPT_FALLBACK_CHARS = 200
FALLBACK_TITLE_CHARS = 60
BRAND_MATCH_CHARS = 5
BRAND_SLUG_WORDS = 3
SECOND_LEVEL_SUFFIXES = ("gouv.fr", "co.uk", "com.au")
DOMAIN_LABELS = 2  # example.com
SUFFIXED_DOMAIN_LABELS = 3  # example.co.uk, under one of SECOND_LEVEL_SUFFIXES


def email_domain(address: str) -> str:
    """Registrable domain of an address (three labels for known second-level suffixes)."""
    labels = address.split("@")[-1].lower().strip("> ").split(".")
    suffixed = ".".join(labels[-DOMAIN_LABELS:]) in SECOND_LEVEL_SUFFIXES
    return ".".join(labels[-SUFFIXED_DOMAIN_LABELS:] if suffixed else labels[-DOMAIN_LABELS:])


def sender_brand(message: RawMail, triage: MailTriage | dict[str, str]) -> str:
    """Choose a stable sender label, using the brand for service mail and the person for webmail."""
    domain = email_domain(message["adresse"])
    if not domain or WEBMAIL_PATTERN.match(domain):
        return triage.get("expediteur") or message["de"]
    label = domain.split(".")[0]
    if label in BRAND_LABELS:
        return BRAND_LABELS[label]
    sender = (triage.get("expediteur") or "").strip()
    same_brand = sender and (
        slugify(sender, BRAND_SLUG_WORDS).replace("-", "")[:BRAND_MATCH_CHARS]
        == label.replace("-", "")[:BRAND_MATCH_CHARS]
    )
    return sender if same_brand else label.replace("-", " ").title()


def email_key(message: RawMail | dict[str, str]) -> str:
    """Stable identity of a mail (address, time and subject) used as the triage cache key."""
    return hashlib.sha1(
        (message.get("adresse", "") + message.get("quand", "") + message.get("objet", "")).encode()
    ).hexdigest()[:MAIL_KEY_CHARS]


def unread_triage(message: RawMail) -> MailTriage:
    """An unread mail no rule knows, without a model to read it: a mail to read, with no gesture to name."""
    return RuleTriage(
        family="a-lire",
        priority="basse",
        sender=message["de"],
        title=message["objet"],
        action="",
        detail=(message.get("extrait") or "")[:EXCERPT_FALLBACK_CHARS],
    ).to_dict()


def classify_by_rules(message: RawMail) -> MailTriage | None:
    """Classify reminder and parcel messages when the local model is unavailable."""
    excerpt = (message.get("extrait") or "")[:EXCERPT_FALLBACK_CHARS]
    category = message.get("categorie")
    if category == "relance":
        return RuleTriage(
            family="paiement",
            priority="haute",
            sender=message["de"],
            title=message["objet"][:FALLBACK_TITLE_CHARS],
            action="Ouvrir la relance et régler le problème.",
            detail=excerpt,
        ).to_dict()
    if category == "colis":
        return RuleTriage(
            family="colis",
            priority="moyenne",
            sender=message["de"],
            title=message["objet"][:FALLBACK_TITLE_CHARS],
            action="Suivre la livraison ou retirer le colis.",
            detail=excerpt,
        ).to_dict()
    return None
