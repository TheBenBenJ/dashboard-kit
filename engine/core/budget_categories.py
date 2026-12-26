

from __future__ import annotations

from typing import Any

from core.owner import owner

SHARED_HEALTH_CATEGORY = "Santé et bien-être"
OLD_HEALTH_NAMES = {
    "Santé": SHARED_HEALTH_CATEGORY,
    "Esthétique": SHARED_HEALTH_CATEGORY,
    "Soins": SHARED_HEALTH_CATEGORY,
}
RENAMED_GROUPS = {
    "Voiture": "Transports et voyages",
    "Abonnements": "Abonnements et services",
    "Équipement": "Shopping",
    "Pro": "Abonnements et services",
    "Santé": SHARED_HEALTH_CATEGORY,
}
GROUP_BY_LABEL = {"Carte bancaire": "Banque"}
CO_OWNERSHIP_LABEL = "Copropriété"
REMOVED_ENVELOPES = frozenset({"Paris sportifs", "Divers"})
SHARED_HEALTH_WORDS = [
    "Santé",
    "Pharmacie",
    "Médecin",
    "Dentiste",
    "Opticien",
    "Esthétique",
    "Beauté",
    "Coiffeur",
    "Coiffure",
    "Barbier",
    "Parfumerie",
    "Cosmétique",
    "Onglerie",
    "Institut",
    "Soins",
    "Bien-être",
    "Massage",
    "Kiné",
    "Kinésithérapeute",
    "Ostéopathe",
    "Psychologue",
    "Spa",
]


def normalize_fixed_charges(charges: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """Rename the old groups of the fixed charges in place."""
    for charge in charges or []:
        group = charge.get("groupe")
        label = charge.get("libelle")
        if group == "Voiture":
            charge["voiture"] = True
        renamed = RENAMED_GROUPS.get(group, group) if isinstance(group, str) else group
        charge["groupe"] = GROUP_BY_LABEL.get(label, renamed) if isinstance(label, str) else renamed
        if label == CO_OWNERSHIP_LABEL:
            for word in owner().banks.co_ownership:
                if word not in charge.setdefault("bankin", []):
                    charge["bankin"].append(word)
    return charges


def fixed_only_groups(charges: list[dict[str, Any]] | None, envelope_names: Any) -> list[str | None]:
    """Fixed charge groups that are not an envelope (« Logement », « Banque »), in order of appearance."""
    names = set(envelope_names)
    return [group for group in dict.fromkeys(charge["groupe"] for charge in charges or []) if group not in names]


def drop_removed_envelopes(tracking: dict[str, Any] | None) -> dict[str, Any] | None:
    """Drop the removed envelopes from a `suivi` in place (their expenses fall under « Hors budget »)."""
    if tracking and tracking.get("enveloppes"):
        tracking["enveloppes"] = [e for e in tracking["enveloppes"] if e.get("nom") not in REMOVED_ENVELOPES]
    return tracking


def add_shared_health_envelope(tracking: dict[str, Any] | None) -> dict[str, Any] | None:
    """Make the health envelope the shared category (no limit: listed, never an overrun), in place."""
    if tracking and tracking.get("enveloppes") is not None:
        kept = [e for e in tracking["enveloppes"] if e.get("nom") not in OLD_HEALTH_NAMES]
        former: dict[str, Any] = next((e for e in tracking["enveloppes"] if e.get("nom") == "Santé"), {})
        words = list(dict.fromkeys(list(former.get("categories", [])) + SHARED_HEALTH_WORDS))
        kept.append({**former, "nom": SHARED_HEALTH_CATEGORY, "sans_limite": True, "categories": words})
        tracking["enveloppes"] = kept
    return tracking
