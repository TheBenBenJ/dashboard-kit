"""Bank stage: insert Bankin' balances and last-24h movements into the Budget tab."""

from __future__ import annotations

import datetime
import json
from typing import Any

from build.budget.balances import build_balance_blocks, insertion_index
from build.budget.finances import bankin_movements
from build.budget.suggestions import has_suggestions, suggest
from build.context import CONFIG, DAY_DATA
from build.formatters import plural
from core.budget_models import BankMovementsBlock
from core.json_store import write_text_atomic
from core.models import AnalysisBlock, AnalysisPoint
from core.owner import owner
from core.paths import config_path, store_path

from .shapes import BankSection, Block, ThemeDict

MAX_BANK_POINTS = 4
MOVEMENTS_NOTE_SOURCE_DEFAULT = "Gmail"
MOVEMENTS_NOTE = (
    "{origin} : les mouvements des dernières 24 heures, le dernier jour en haut. En tête, ce qui est sorti et de "
    "quels comptes. À droite de chaque ligne, l'enveloppe du Budget où la dépense compte, rangée comme "
    "dans le suivi des dépenses. « Hors budget » : rangée dans aucune enveloppe, elle compte en "
    "dépassement de la semaine ; la ligne dit pourquoi (pas de catégorie{in_service}, ou une catégorie "
    "qu'aucune enveloppe ne suit) et quoi faire. « En attente » : le paiement n'est pas encore passé, "
    "son montant peut changer. « Chaque mois » : le même montant chez la même enseigne, mois après mois, "
    "alors que le Budget ne la nomme pas (un abonnement, sans doute). Un remboursement de la CPAM ou de la "
    "mutuelle compte en moins dans Santé et bien-être. Les virements entre tes comptes, les autres revenus, "
    "l'épargne et les impôts ne comptent pas dans le Budget. Une ligne s'ouvre en fiche : "
    "le libellé exact de la banque, le compte{and_category}."
)


def _movements_note(source: str) -> str:
    """The note of the movements, which names the service that mails them when there is one."""
    service = owner().banks.service
    if not service:
        return MOVEMENTS_NOTE.format(origin="Donnés par ta banque", in_service="", and_category=" et la catégorie")
    return MOVEMENTS_NOTE.format(
        origin=f"Lu dans les mails de {service} ({source}), sans connexion aux comptes",
        in_service=f" dans {service}",
        and_category=f", la catégorie et le mail de {service}",
    )


def find_budget_theme(themes: list[ThemeDict]) -> ThemeDict | None:
    """Return the Budget tab, if it is part of the build."""
    return next((t for t in themes if t["id"] == "budget"), None)


def settle_new_budget() -> None:
    """Work out the budget nobody chose yet, in the settings file and for this build; nothing without the mark."""
    budget = CONFIG["finances"].get("budget") or {}
    if not has_suggestions(budget):
        return
    history = store_path("banque-historique.json")
    movements = json.loads(history.read_text(encoding="utf-8"))["mouvements"].values() if history.exists() else ()
    suggestion = suggest(list(movements), budget, datetime.date.fromisoformat(DAY_DATA["date"]))
    if suggestion is None:
        return
    suggestion.apply(budget)
    path = config_path("routine-config.json")
    settings = json.loads(path.read_text(encoding="utf-8"))
    if suggestion.apply(settings["finances"]["budget"]):
        write_text_atomic(path, json.dumps(settings, ensure_ascii=False, indent=2) + "\n")


def attach_bank_balances(themes: list[ThemeDict]) -> bool:
    """Insert daily Bankin' account balances and the 60-day liquidity trend into the Budget tab.

    Returns whether balances were inserted.
    """
    balances_path = store_path("banque-soldes.json")
    if not balances_path.exists():
        return False
    days_map = json.loads(balances_path.read_text(encoding="utf-8")).get("jours", {})
    target = find_budget_theme(themes)
    if not days_map or target is None:
        return False
    blocks = build_balance_blocks(days_map)
    if target.get("parties"):
        for block in blocks:
            block["partie"] = "comptes"
    pos = insertion_index(target["blocs"])
    target["blocs"][pos:pos] = blocks
    return True


def _movements_block(bank_section: BankSection, balances_loaded: bool) -> Block:
    """The movements table block with its total and explanatory note."""
    movements: list[dict[str, Any]] = bank_section.get("mouvements", [])
    total = sum(float(x.get("montant") or 0) for x in movements)
    return BankMovementsBlock(
        title=f"Mouvements signalés par {owner().banks.reporter}" if balances_loaded else "Tes comptes aujourd'hui",
        total=round(total, 2),
        movements=bankin_movements(movements),
        note=bank_section.get("note") or _movements_note(bank_section.get("source", MOVEMENTS_NOTE_SOURCE_DEFAULT)),
    ).to_dict()


def _alert_points(bank_section: BankSection) -> list[AnalysisPoint]:
    """Analysis points of the balance alerts, or a 'nothing to report' point when the mail has no content."""
    points = [
        AnalysisPoint(tone=a.get("ton", "info"), title=a.get("titre", "Banque."), text=a.get("texte", ""))
        for a in bank_section.get("alertes", [])
    ]
    if not points and not bank_section.get("mouvements", []):
        points = [
            AnalysisPoint(
                tone="info",
                title="Rien à signaler.",
                text=bank_section.get("texte") or "Le récapitulatif reçu ne signale ni mouvement ni alerte.",
            )
        ]
    return points


def _analysis_block(bank_section: BankSection, points: list[AnalysisPoint]) -> Block:
    """The 'Comptes bancaires' reading block summarizing the alerts."""
    count = len(bank_section.get("mouvements", []))
    return AnalysisBlock(
        eyebrow="Comptes bancaires",
        title=bank_section.get("titre")
        or f"{plural(count, 'mouvement')} {'vus' if count > 1 else 'vu'} dans tes mails",
        points=points[:MAX_BANK_POINTS],
    ).to_dict()


def _insertion_position(blocks: list[Block]) -> int:
    """Position right after the monthly budget block (after the first block when there is none)."""
    if not blocks:
        return 0
    return 1 + next((i + 1 for i, b in enumerate(blocks) if b["type"] == "budget_mois"), 0)


def attach_bank_movements(themes: list[ThemeDict], balances_loaded: bool) -> None:
    """Insert last-24h Bankin' movements and alerts into the Budget tab."""
    bank_section: BankSection | None = DAY_DATA.get("banque")
    if balances_loaded and bank_section and not bank_section.get("alertes"):
        bank_section = {**bank_section, "titre": None}
    if not bank_section or not (
        bank_section.get("mouvements") or bank_section.get("alertes") or bank_section.get("titre")
    ):
        return
    target = find_budget_theme(themes)
    if target is None:
        return

    points = _alert_points(bank_section)
    pos = _insertion_position(target["blocs"])
    has_parts = bool(target.get("parties"))
    if points:
        analysis = _analysis_block(bank_section, points)
        if has_parts:
            analysis["partie"] = "suivi"
        target["blocs"].insert(pos, analysis)
        pos += 1
    if bank_section.get("mouvements", []):
        movements = _movements_block(bank_section, balances_loaded)
        if has_parts:
            movements["partie"] = "suivi"
        target["blocs"].insert(pos, movements)
