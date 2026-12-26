"""Bankin' transaction classification, merchant normalization, and 24-hour movement enrichment."""

from __future__ import annotations

import datetime
import json
import re
from typing import Any

from build.assemble import assemble_template
from build.budget.models import MonthlyRecurrence, ParsedBankMovement
from build.budget.refunds import is_health_refund
from build.context import CONFIG, DAY_DATA, INCIDENTS, ROOT
from build.formatters import short_date
from build.store_incidents import report_store_failure
from core import budget_categories
from core.budget_models import BankEnvelopeTag, BankMovementItem
from core.models import serialize
from core.owner import owner
from core.paths import store_path

QUARTERLY_MONTHS = 3
MONTHLY_MONTHS = 1
FIXED_AMOUNT_MAX_MULTIPLIER = 3
MONTHLY_GAP_MIN_DAYS = 25
MONTHLY_GAP_MAX_DAYS = 35
MONTHLY_AMOUNT_TOLERANCE = 0.02
VOWELS = re.compile(r"[aeiouyàâäéèêëîïôöùûü]", re.I)
LINKING_WORDS = frozenset({"de", "du", "des", "la", "le", "les", "et", "au", "aux", "en", "sur", "chez"})

SAVINGS_ENVELOPE = f"Épargne{owner().banks.held_at}"  # the fixed plans of the owner's investments

# Consistent color per budget category across every chart in Budget.
BUDGET_COLORS = {
    "Charges fixes": "cat-2",
    SAVINGS_ENVELOPE: "serie-3",
    "Reste": "serie-1",
    "Alimentation": "cat-4",
    "Logement": "serie-3",
    "Banque": "serie-1",
    "Voiture": "cat-2",
    "Transports et voyages": "cat-2",
    "Abonnements": "cat-1",
    "Abonnements et services": "cat-1",
    "Santé et bien-être": "marche",
    "Équipement": "serie-1",
    "Pro": "texte-3",
    "Sorties et loisirs": "sommeil",
    "Shopping": "rk-rose",
    "Hors budget": "rk-hors-budget",
}

# Shared data-type color tokens (--d-<type>) across Health, Pacing, and Fitness.
DATA_COLORS = {
    token: "d-" + token
    for token in (
        "coeur",
        "vfc",
        "allure",
        "distance",
        "duree",
        "calories",
        "cadence",
        "pas",
        "sommeil",
        "energie",
        "stress",
        "vo2max",
        "charge",
        "symptomes",
        "malaise",
        "oxygene",
        "respiration",
        "palier",
        "sommeil-fonce",
        "sommeil-clair",
        "calories-doux",
    )
}

_CATEGORY_OVERRIDES: list[dict[str, dict[str, str]]] = []


def months_per_invoice(item: dict[str, Any]) -> int:
    """Return number of months covered by an invoice (3 for quarterly items, else 1)."""
    return QUARTERLY_MONTHS if item.get("rythme") == "par trimestre" else MONTHLY_MONTHS


def category_overrides() -> dict[str, dict[Any, str]]:
    """Load manual category overrides (`depenses-categories.json`), cached once per build."""
    if not _CATEGORY_OVERRIDES:
        try:
            raw = json.loads(store_path("depenses-categories.json", root=ROOT).read_text(encoding="utf-8"))
        except FileNotFoundError:
            raw = {}
        except (OSError, ValueError) as error:
            report_store_failure(INCIDENTS, "budget", "depenses-categories.json", "Catégories des dépenses", error)
            raw = {}

        def remap(mapping: dict[str, str] | None) -> dict[str, str]:
            """Rename legacy health category names so old override files keep matching."""
            return {key: budget_categories.OLD_HEALTH_NAMES.get(val, val) for key, val in (mapping or {}).items()}

        _CATEGORY_OVERRIDES.append({"ops": remap(raw.get("ops")), "marchands": remap(raw.get("marchands"))})
    return _CATEGORY_OVERRIDES[0]


def _matches_label(label: str, words: list[str] | None) -> bool:
    return any(word.lower() in label for word in words or [] if "@" not in word)


def _matches_category(category: str, categories: list[str] | None) -> bool:
    return any(entry.lstrip("@").lower() in category for entry in categories or [])


def _matches_label_and_category(label: str, category: str, rules: list[str] | None) -> bool:
    return any(
        word.lower() in label and cat.lower() in category
        for word, cat in (rule.split("@", 1) for rule in rules or [] if "@" in rule[1:])
    )


def _manual_override(
    tx: dict[str, Any], tracking: dict[str, Any], fixed_items: list[dict[str, Any]]
) -> tuple[str, Any] | None:
    """Return a classification from manual overrides (`depenses-categories.json`) when present."""
    fixed_only = budget_categories.fixed_only_groups(
        fixed_items, [env["nom"] for env in tracking.get("enveloppes", [])]
    )
    overrides = category_overrides()
    allowed = {env["nom"] for env in tracking.get("enveloppes", [])} | {"Hors budget"} | set(fixed_only)
    chosen = overrides["ops"].get(tx.get("id")) or (
        overrides["marchands"].get(merchant_key(tx["libelle"])) if tx["montant"] < 0 else None
    )
    if chosen in fixed_only:
        return "poste", {"groupe": chosen, "libelle": chosen, "montant": 0}
    if chosen in allowed:
        return ("hors", None) if chosen == "Hors budget" else ("enveloppe", chosen)
    return None


def _match_fixed_item(
    tx: dict[str, Any], label: str, category: str, fixed_items: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Match a debit against configured recurring fixed items within 3x the expected invoice amount."""
    if tx["montant"] >= 0:
        return None
    candidates = [
        item
        for item in fixed_items
        if item.get("bankin")
        and (
            _matches_label(label, item["bankin"])
            or _matches_category(category, [rule for rule in item["bankin"] if rule.startswith("@")])
            or _matches_label_and_category(label, category, item["bankin"])
        )
        and -tx["montant"] <= FIXED_AMOUNT_MAX_MULTIPLIER * item["montant"] * months_per_invoice(item)
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda item: abs(item["montant"] * months_per_invoice(item) + tx["montant"]))


def assign_budget_category(
    tx: dict[str, Any], tracking: dict[str, Any], fixed_items: list[dict[str, Any]]
) -> tuple[str, Any]:
    """Classify a Bankin' transaction into `('exclu'|'poste'|'enveloppe'|'hors'|'remboursement', target)`.

    A refund of care (`remboursement`) belongs to the shared health envelope, where it counts as negative spending.
    """
    label = tx["libelle"].lower()
    category = (tx.get("categorie") or "").lower()

    for excl in tracking.get("exclure", []):
        if _matches_label(label, excl.get("libelles")) and not excl.get("credits_seulement"):
            return "exclu", excl["motif"]

    override = _manual_override(tx, tracking, fixed_items)
    if override is not None:
        return override

    fixed_match = _match_fixed_item(tx, label, category, fixed_items)
    if fixed_match is not None:
        return "poste", fixed_match
    if is_health_refund(tx):
        return "remboursement", budget_categories.SHARED_HEALTH_CATEGORY

    for excl in tracking.get("exclure", []):
        if _matches_category(category, excl.get("categories")) and (
            tx["montant"] > 0 or not excl.get("credits_seulement")
        ):
            return "exclu", excl["motif"]
    for env in tracking.get("enveloppes", []):
        if _matches_label(label, env.get("libelles")):
            return "enveloppe", env["nom"]
    for env in tracking.get("enveloppes", []):
        if _matches_category(category, env.get("categories")) and tx["montant"] < 0:
            return "enveloppe", env["nom"]
    return ("hors", None) if tx["montant"] < 0 else ("exclu", "rentrée d'argent")


def merchant_key(label: str) -> str:
    """Normalize a Bankin' merchant label by stripping payment prefixes and ellipses."""
    return re.sub(r"^(cb|prlv|paiement)\s+", "", label.lower().replace("…", "")).strip()


def merchant_registry_entry(logos: dict[str, Any], label: str) -> tuple[str | None, str | None]:
    """Look up `(domain, display_name)` for a merchant label in `enseignes-logos.json`."""
    entry = logos.get(merchant_key(label))
    return (entry.get("domaine"), entry.get("nom")) if isinstance(entry, dict) else (entry, None)


def recognized_merchants() -> list[re.Pattern[str]]:
    """Return compiled regexes from `RK_MARQUES` and `RK_ENSEIGNES` in the assembled template."""
    template = assemble_template(ROOT)
    rules: list[re.Pattern[str]] = []
    for name in ("RK_MARQUES", "RK_ENSEIGNES"):
        match = re.search(rf"(?:var|const|let)\s+{name}\s*=\s*\[", template)
        if not match:
            continue
        start = match.start()
        end = template.index("];", start) + 2
        close_match = re.search(r"\]\s*\];", template[start:])
        end = start + close_match.end() if close_match else end
        for pattern, _ in re.findall(r"\[/((?:[^/\\\n]|\\.)+)/,\s*'([^']+)'\]", template[start:end]):
            rules.append(re.compile(pattern))
    return rules


def _in_lower_case(text: str) -> str:
    """« SUPERMARCHE DU PORT », as many banks write it, becomes « Supermarche du Port »; an acronym stays."""
    if not text.isupper() or " " not in text:
        return text
    return " ".join(
        word.lower() if index and word.lower() in LINKING_WORDS else word.capitalize() if VOWELS.search(word) else word
        for index, word in enumerate(text.split())
    )


def merchant_name(label: str, category: str = "", name: str | None = None, logo: bool = True) -> str:
    """Format a clean human-readable merchant name from a raw Bankin' transaction label."""
    if name:
        return name
    text = re.sub(r"\s+pending$", "", label.replace("…", "").strip(" ,.-"), flags=re.I)
    text = re.sub(r"^(?:cb|prlv|paiement)\s+(?:sepa\s+)?", "", text, flags=re.I)
    text = re.sub(
        r"^vir(?:ement)?\s+(?:inst\b\s*|sepa\s+)?(vers\s+)?",
        lambda match: "Virement " + ("vers " if match.group(1) else ""),
        text,
        flags=re.I,
    ).strip()
    text = re.sub(r"^(?:klarna|hpy|sumup|zettle|paypal|sq)\s*\*\s*", "", text, flags=re.I)
    site = re.match(r"([a-z0-9][\w-]*)\.(?:com|fr|eu|net|org|io|co|de|es|it|uk)\b", text, flags=re.I)
    if site:
        text = site.group(1)
    text = " ".join(part.strip()[:1].upper() + part.strip()[1:] for part in text.split("*") if part.strip())
    words: list[str] = []
    for word in text.split():
        if len(word) > 2 and word.isalpha() and not VOWELS.search(word):
            word = word.upper()
        if not words or word.lower() != words[-1].lower():
            words.append(word)
    text = _in_lower_case(re.sub(r"(\w) S$", r"\1's", " ".join(words)) or label)
    cat = re.sub(r"\s+-\s+autres$", "", category or "", flags=re.I)
    if (
        not logo
        and re.fullmatch(r"[A-Z]{2,6}", text)
        and cat
        and not re.match(r"(?:[àa] cat[ée]goriser|autres)$", cat, flags=re.I)
    ):
        return f"{cat} ({text})"
    return text


def display_name_of(label: str, entry: dict[str, Any] | str | None = None) -> tuple[str, str | None]:
    """Return `(display_name, domain)` for a transaction using the brand registry or label cleanup."""
    domain, name = (entry.get("domaine"), entry.get("nom")) if isinstance(entry, dict) else (entry, None)
    clean = name or merchant_name(label).rstrip("…").rstrip(" ,")
    return re.sub(r"^([\w-]+\.(?:com|fr|net|eu|io|co))/.*$", r"\1", clean, flags=re.I), domain


def monthly_recurrence_since(
    tx: dict[str, Any], past_txs: list[dict[str, Any]], history_start: datetime.date
) -> dict[str, Any] | None:
    """Detect a monthly recurring debit (~25-35 days apart, same merchant and amount within 2%)."""
    if not tx.get("date") or (tx.get("montant") or 0) >= 0:
        return None
    key = merchant_key(tx["libelle"])
    dates = sorted(
        {
            datetime.date.fromisoformat(past["date"])
            for past in past_txs
            if past.get("date")
            and past["date"] < tx["date"]
            and (past.get("montant") or 0) < 0
            and merchant_key(past.get("libelle") or "") == key
            and abs(past["montant"] - tx["montant"]) <= MONTHLY_AMOUNT_TOLERANCE * abs(tx["montant"])
        },
        reverse=True,
    )
    chain = [datetime.date.fromisoformat(tx["date"])]
    for day in dates:
        gap = (chain[-1] - day).days
        if gap > MONTHLY_GAP_MAX_DAYS:
            break
        if gap >= MONTHLY_GAP_MIN_DAYS:
            chain.append(day)
    if len(chain) < 2:
        return None
    since_iso = chain[-1].isoformat() if (chain[-1] - history_start).days > MONTHLY_GAP_MAX_DAYS else None
    return MonthlyRecurrence(times=len(chain), since=since_iso).to_dict()


def _resolve_raw_movement(
    item: dict[str, Any], raw_mvts: list[dict[str, Any]], used: set[int], reference: datetime.date
) -> dict[str, Any]:
    """Match a brief movement against `banque-mouvements.json`, or parse its formatted fields."""
    idx = next(
        (
            i
            for i, raw in enumerate(raw_mvts)
            if i not in used
            and raw.get("montant") == item.get("montant")
            and raw.get("lien") == item.get("lien")
            and raw["libelle"] + (f" · {raw['categorie']}" if raw.get("categorie") else "") == item.get("libelle")
        ),
        None,
    )
    if idx is not None:
        used.add(idx)
        return raw_mvts[idx]
    movement_label, _, cat = (
        (item.get("libelle") or "").rpartition(" · ")
        if " · " in (item.get("libelle") or "")
        else (item.get("libelle") or "", "", "")
    )
    acc = re.match(r"^(.*?)(?: \((.+)\))?$", item.get("compte") or "")
    parsed = short_date((item.get("quand") or "").split(" ", 1)[-1], reference)
    return ParsedBankMovement(
        label=movement_label,
        category=cat,
        account=acc.group(1) if acc else "",
        bank=(acc.group(2) or "") if acc else "",
        amount=item.get("montant"),
        date=parsed.isoformat() if parsed else None,
    ).to_dict()


def _load_bank_json(filename: str, default: Any) -> Any:
    try:
        return json.loads(store_path(filename, root=ROOT).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "budget", filename, "Banque", error)
        return default


def _tag_budget_envelope(
    entry: BankMovementItem,
    raw: dict[str, Any],
    category: str,
    tracking: dict[str, Any],
    fixed_items: list[dict[str, Any]],
    free_envs: set[str],
) -> str:
    """Tag a movement with its envelope, fixed item or exclusion reason; return the budget kind it falls under."""
    kind, target = assign_budget_category(raw, tracking, fixed_items)
    if kind in ("enveloppe", "remboursement"):
        entry.envelope = BankEnvelopeTag(target, BUDGET_COLORS.get(target, "serie-1"), unlimited=target in free_envs)
    elif kind == "hors":
        entry.envelope = BankEnvelopeTag("Hors budget", BUDGET_COLORS["Hors budget"])
        entry.needs_sorting = (
            "categorie" if not category or re.match(r"[àa] cat[ée]goriser", category, flags=re.I) else "enveloppe"
        )
    elif kind == "poste":
        entry.envelope = BankEnvelopeTag(
            target["groupe"], BUDGET_COLORS.get(target["groupe"], "serie-1"), fixed_item=target["libelle"]
        )
    else:
        entry.excluded_reason = target
    return kind


def bankin_movements(
    movements: list[dict[str, Any]], history: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """Enrich recent Bankin' movements as typed `BankMovementItem` objects serialized to dicts."""
    raw_mvts: list[dict[str, Any]] = _load_bank_json("banque-mouvements.json", {}).get("mouvements", [])
    logos: dict[str, Any] = _load_bank_json("enseignes-logos.json", {})
    if history is None:
        raw_hist = _load_bank_json("banque-historique.json", {})
        history = list(raw_hist.get("mouvements", {}).values()) if isinstance(raw_hist, dict) else []

    seen_ids = {entry.get("id") for entry in history}
    all_past = history + [entry for entry in raw_mvts if entry.get("id") not in seen_ids]
    start_date = min(
        (datetime.date.fromisoformat(entry["date"]) for entry in all_past if entry.get("date")),
        default=datetime.date.fromisoformat(DAY_DATA["date"]),
    )
    rules = recognized_merchants()
    budget = CONFIG["finances"].get("budget", {})
    tracking, fixed_items = budget.get("suivi") or {}, budget.get("postes", [])
    free_envs = {env["nom"] for env in tracking.get("enveloppes", []) if env.get("sans_limite")}
    named_words = [
        word.lower() for env in tracking.get("enveloppes", []) for word in env.get("libelles") or [] if "@" not in word
    ]

    reference = datetime.date.fromisoformat(DAY_DATA["date"])
    used: set[int] = set()
    output: list[BankMovementItem] = []
    for item in movements:
        raw = _resolve_raw_movement(item, raw_mvts, used, reference)
        domain, name = merchant_registry_entry(logos, raw["libelle"])
        cat = re.sub(r"\s+-\s+autres$", "", raw.get("categorie") or "", flags=re.I)
        has_logo = bool(domain) or any(rule.search(raw["libelle"].lower()) for rule in rules)

        entry = BankMovementItem(
            date_iso=raw.get("date"),
            display_name=merchant_name(raw["libelle"], cat, name, has_logo),
            raw_label=raw["libelle"],
            category=cat,
            amount=raw.get("montant"),
            account=raw.get("compte") or "",
            bank=owner().banks.short_name(raw.get("banque")),
            domain=domain,
            url=raw.get("lien") or item.get("lien"),
            pending=bool(re.search(r"\spending$", raw["libelle"].strip(), flags=re.I)),
            movement_id=raw.get("id") if raw.get("id") in seen_ids else None,
        )
        if tracking and raw.get("montant") is not None:
            kind = _tag_budget_envelope(entry, raw, cat, tracking, fixed_items, free_envs)
            if kind in ("enveloppe", "hors") and not any(word in raw["libelle"].lower() for word in named_words):
                entry.monthly_recurrence = monthly_recurrence_since(raw, all_past, start_date)
        output.append(entry)
    return serialize(output)
