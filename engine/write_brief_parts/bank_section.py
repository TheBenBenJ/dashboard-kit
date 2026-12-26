"""Bankin' section of `jour.json`: movement rows, latest alert per account, and the section title."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.dates_fr import date_fr
from core.owner import owner

from .shapes import JsonDict
from .text import format_euros

MAX_ALERTS = 3
OVERDRAFT_TITLE = "Découvert proche."


@dataclass(slots=True)
class BankAlertRow:
    """One balance alert of the `banque` section; `short` is the short form used by the home tile."""

    tone: str
    title: str
    text: str
    short: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of an alert row of jour.json."""
        return {"ton": self.tone, "titre": self.title, "texte": self.text, "court": self.short}


@dataclass(slots=True)
class BankSection:
    """The `banque` section of jour.json: its title, the last-24h movement rows and the latest alert rows."""

    title: str
    movements: list[JsonDict] = field(default_factory=list)
    alerts: list[JsonDict] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of jour.json (the source is always the Bankin' mails read through Gmail)."""
        return {"titre": self.title, "source": "Gmail", "mouvements": self.movements, "alertes": self.alerts}


def account_label(row: JsonDict) -> str:
    """Account name followed by its bank (without the regional suffix) in parentheses."""
    bank = f" ({owner().banks.short_name(row['banque'])})" if row.get("banque") else ""
    return row["compte"] + bank


def movement_rows(movements: list[JsonDict]) -> list[JsonDict]:
    """Movements as displayed rows (French date, account, label with category)."""
    return [
        {
            "quand": date_fr(x["date"]),
            "compte": account_label(x),
            "libelle": x["libelle"] + (f" · {x['categorie']}" if x.get("categorie") else ""),
            "montant": x["montant"],
            "lien": x.get("lien"),
        }
        for x in movements
    ]


def _alert_row(alert: JsonDict) -> JsonDict:
    """One alert as a reading point; `court` is the short form used by the home tile."""
    short = f"{owner().banks.short_name(alert.get('banque') or alert['compte'])} à {format_euros(alert['solde'], 2)}"
    if alert["type"] == "decouvert":
        return BankAlertRow(
            tone="mauvais",
            title=OVERDRAFT_TITLE,
            text=(
                f"{owner().banks.reporter_first} voit {account_label(alert)} à {format_euros(alert['solde'], 2)}, "
                "limite de découvert presque atteinte."
            ),
            short=short,
        ).to_dict()
    return BankAlertRow(
        tone="alerte",
        title="Solde négatif.",
        text=f"{owner().banks.reporter_first} voit {account_label(alert)} à {format_euros(alert['solde'], 2)}.",
        short=short,
    ).to_dict()


def latest_alert_rows(alerts: list[JsonDict]) -> list[JsonDict]:
    """One alert per account, the most recent first."""
    rows: list[JsonDict] = []
    seen: set[str] = set()
    for alert in reversed(alerts):
        if alert["compte"] in seen:
            continue
        seen.add(alert["compte"])
        rows.append(_alert_row(alert))
    return rows


def section_title(movements: list[JsonDict], alert_rows: list[JsonDict]) -> str:
    """Sentence summarizing debits, credits and overdraft alerts, first letter capitalized."""
    debits = [x for x in movements if x["montant"] < 0]
    credits = [x for x in movements if x["montant"] > 0]
    parts: list[str] = []
    if debits:
        parts.append(
            f"un débit de {format_euros(-debits[0]['montant'])}"
            if len(debits) == 1
            else f"{len(debits)} débits ({format_euros(-sum(x['montant'] for x in debits))})"
        )
    if credits:
        parts.append(
            f"une entrée de {format_euros(credits[0]['montant'])}" if len(credits) == 1 else f"{len(credits)} entrées"
        )
    overdrafts = sum(1 for a in alert_rows if a["titre"].startswith("Découvert"))
    if overdrafts:
        parts.append("une alerte découvert" if overdrafts == 1 else f"{overdrafts} alertes découvert")
    title = (
        (", ".join(parts[:-1]) + " et " + parts[-1] if len(parts) > 1 else parts[0]) if parts else "Une alerte de solde"
    )
    return title[0].upper() + title[1:]


def build_bank_section(movements: list[JsonDict], alerts: list[JsonDict]) -> dict[str, Any]:
    """The `banque` section of `jour.json` for the given last-24h movements and alerts."""
    alert_rows = latest_alert_rows(alerts)
    return BankSection(
        title=section_title(movements, alert_rows),
        movements=movement_rows(movements),
        alerts=alert_rows[:MAX_ALERTS],
    ).to_dict()
