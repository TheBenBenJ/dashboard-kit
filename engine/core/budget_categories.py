"""Budget categories: one list for the whole page.

The envelopes of `finances.budget.suivi` are the categories. A fixed charge (`finances.budget.postes`) belongs to the
same category list: its group is an envelope's name (« Transports et voyages » for the car loan, « Abonnements et
services » for the phone) or one of the two fixed-only categories, « Logement » and « Banque ». The server's own
routine-config.json is never overwritten by a deployment, so old group names are normalised here, on read, by
`normalize_fixed_charges` (idempotent), both in build_site.py and in server.py.

The keys of the configuration (`groupe`, `libelle`, `voiture`, `bankin`, `enveloppes`, `nom`, `categories`,
`sans_limite`) are the format of that file: they keep their French names.
"""

from __future__ import annotations

from typing import Any

from core.owner import owner

# one shared category
SHARED_HEALTH_CATEGORY = "Santé et bien-être"
# old names, also in depenses-categories.json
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
    "Santé": SHARED_HEALTH_CATEGORY,  # the mutual insurance
}
# a fixed charge whose label says better than its old group
GROUP_BY_LABEL = {"Carte bancaire": "Banque"}
CO_OWNERSHIP_LABEL = "Copropriété"  # the bank writes the name of the building instead (`banks.co_ownership`)
# removed; a config file already in use may still list them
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
    """Rename the old groups of the fixed charges in place.

    The car's costs keep `voiture` (the Voiture page lists them).

    Returns the same list.
    """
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
    """Drop the removed envelopes from a `suivi` in place (their expenses fall under « Hors budget »).

    Returns the same `suivi`.
    """
    if tracking and tracking.get("enveloppes"):
        tracking["enveloppes"] = [e for e in tracking["enveloppes"] if e.get("nom") not in REMOVED_ENVELOPES]
    return tracking


def add_shared_health_envelope(tracking: dict[str, Any] | None) -> dict[str, Any] | None:
    """Make the health envelope the shared category (no limit: listed, never an overrun), in place.

    The server's config is never overwritten by a deployment, so this runs on read. Returns the same `suivi`.
    """
    if tracking and tracking.get("enveloppes") is not None:
        kept = [e for e in tracking["enveloppes"] if e.get("nom") not in OLD_HEALTH_NAMES]
        former: dict[str, Any] = next((e for e in tracking["enveloppes"] if e.get("nom") == "Santé"), {})
        words = list(dict.fromkeys(list(former.get("categories", [])) + SHARED_HEALTH_WORDS))
        kept.append({**former, "nom": SHARED_HEALTH_CATEGORY, "sans_limite": True, "categories": words})
        tracking["enveloppes"] = kept
    return tracking
