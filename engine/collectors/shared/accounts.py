"""The mails and the bank operations as their stores keep them, whoever reads them (Gmail, or `collectors/given`)."""

from __future__ import annotations

import datetime
import json
from dataclasses import dataclass
from typing import Any

from core.given import GIVEN_SOURCE
from core.paths import store_path

ISO_DATE_CHARS = 10  # YYYY-MM-DD


@dataclass(slots=True)
class AccountBalance:
    """One account of a daily balance statement in banque-soldes.json; `kind` is courant, epargne or dette."""

    bank: str
    account: str
    balance: float
    kind: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of banque-soldes.json."""
        return {"banque": self.bank, "compte": self.account, "solde": self.balance, "genre": self.kind}


@dataclass(slots=True)
class BankTransaction:
    """One operation of a Bankin' transactions alert, in banque-mouvements.json and banque-historique.json."""

    movement_id: str
    received: str
    date: str
    label: str
    amount: float
    account: str
    bank: str | None
    category: str
    link: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the movement stores."""
        return {
            "id": self.movement_id,
            "recu": self.received,
            "date": self.date,
            "libelle": self.label,
            "montant": self.amount,
            "compte": self.account,
            "banque": self.bank,
            "categorie": self.category,
            "lien": self.link,
        }


@dataclass(slots=True)
class BankAlert:
    """A balance line or an overdraft warning of a Bankin' mail; `kind` is solde or decouvert."""

    received: str
    kind: str
    account: str
    bank: str | None
    balance: float
    link: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of banque-mouvements.json (`alertes`)."""
        return {
            "recu": self.received,
            "type": self.kind,
            "compte": self.account,
            "banque": self.bank,
            "solde": self.balance,
            "lien": self.link,
        }


@dataclass(slots=True)
class DirectMail:
    """One mail of mails-direct.json: sender, subject, local time, the rule's category and action, extract, link."""

    sender: str
    address: str
    subject: str
    when: str
    category: Any
    action: Any
    extract: str
    link: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of mails-direct.json."""
        return {
            "de": self.sender,
            "adresse": self.address,
            "objet": self.subject,
            "quand": self.when,
            "categorie": self.category,
            "action": self.action,
            "extrait": self.extract,
            "lien": self.link,
        }


def known_balances() -> dict[str, list[dict[str, Any]]]:
    """The balances of banque-soldes.json by day, empty before the first reading."""
    path = store_path("banque-soldes.json")
    base = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    days: dict[str, list[dict[str, Any]]] = base.get("jours", {})
    return days


def keep_balances(balances: dict[str, list[dict[str, Any]]], now: datetime.datetime) -> tuple[int, int]:
    """Add the balances of some days to banque-soldes.json; returns (days new or changed, days known)."""
    known = known_balances()
    changed = {day: accounts for day, accounts in balances.items() if accounts and known.get(day) != accounts}
    known.update(changed)
    base = {"jours": known, "maj": now.isoformat(timespec="minutes")}
    path = store_path("banque-soldes.json", ensure=True)
    path.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    return len(changed), len(known)


def known_movements() -> dict[str, Any]:
    """banque-historique.json, empty when it is missing or damaged."""
    try:
        history: dict[str, Any] = json.loads(store_path("banque-historique.json").read_text(encoding="utf-8"))
        return history
    except (OSError, ValueError):
        return {"mouvements": {}}


@dataclass(frozen=True, slots=True)
class MovementWindow:
    """What is kept of the operations read: for good since `tracked_since`, and over `days` for the day's alerts."""

    days: int
    tracked_since: str | None
    now: datetime.datetime


def keep_movements(
    movements: list[dict[str, Any]], alerts: list[dict[str, Any]], history: dict[str, Any], window: MovementWindow
) -> tuple[int, int]:
    """Write banque-mouvements.json (sliding window) and add to banque-historique.json, which never loses anything."""
    movements.sort(key=lambda x: (x["recu"], x["id"]))
    alerts.sort(key=lambda x: x["recu"])
    if window.tracked_since is not None:
        history["mouvements"].update({x["id"]: x for x in movements if x["date"] >= window.tracked_since})
        history["maj"] = window.now.isoformat(timespec="minutes")
        store_path("banque-historique.json", ensure=True).write_text(
            json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    limit = (window.now.date() - datetime.timedelta(days=window.days)).isoformat()
    movements = [x for x in movements if x["recu"][:ISO_DATE_CHARS] >= limit]
    alerts = [x for x in alerts if x["recu"][:ISO_DATE_CHARS] >= limit]
    output = {
        "maj": window.now.isoformat(timespec="minutes"),
        "jours": window.days,
        "mouvements": movements,
        "alertes": alerts,
    }
    store_path("banque-mouvements.json", ensure=True).write_text(
        json.dumps(output, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return len(movements), len(alerts)


def keep_mails(mails: list[dict[str, Any]], days: int, now: datetime.datetime, *, is_given: bool = False) -> None:
    """Write mails-direct.json, the latest first; `is_given` says they are the unread ones another program read."""
    mails.sort(key=lambda x: x["quand"], reverse=True)
    output: dict[str, Any] = {"releve_a": now.isoformat(timespec="minutes"), "jours": days, "mails": mails}
    if is_given:
        output["source"] = GIVEN_SOURCE
    store_path("mails-direct.json", ensure=True).write_text(
        json.dumps(output, ensure_ascii=False, indent=1), encoding="utf-8"
    )
