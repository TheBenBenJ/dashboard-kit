"""The mails and the bank operations given, in the shapes of `collectors/shared/accounts.py`."""

from __future__ import annotations

import datetime
from collections.abc import Callable
from typing import Any

from collectors.shared.accounts import AccountBalance, BankTransaction, DirectMail

KINDS = {"current": "courant", "savings": "epargne", "debt": "dette"}


def _minute(text: str) -> str:
    """A moment to the minute, in local time; empty when the service does not say it."""
    return datetime.datetime.fromisoformat(text).astimezone().isoformat(timespec="minutes") if text else ""


def given_mails(data: dict[str, Any], classify: Callable[[str, str], dict[str, Any] | None]) -> list[dict[str, Any]]:
    """The mails of `mail.json`; `classify` gives the rule of the settings each one falls under."""
    mails = []
    for mail in data.get("mails", []):
        rule = classify(f"{mail['sender']} {mail.get('address', '')}", mail["subject"]) or {}
        mails.append(
            DirectMail(
                sender=mail["sender"],
                address=mail.get("address") or "",
                subject=mail["subject"],
                when=_minute(mail["received"]),
                category=rule.get("categorie"),
                action=rule.get("action"),
                extract="",
                link=mail.get("link") or None,
            ).to_dict()
        )
    return mails


def given_balances(data: dict[str, Any], today: datetime.date) -> dict[str, list[dict[str, Any]]]:
    """The balances of `bank.json`, under the day they were read."""
    accounts = [
        AccountBalance(
            bank=account["bank"],
            account=account["name"],
            balance=account["balance"],
            kind=KINDS.get(account.get("kind", ""), KINDS["current"]),
        ).to_dict()
        for account in data.get("accounts", [])
    ]
    return {data.get("balances_day") or today.isoformat(): accounts} if accounts else {}


def given_movements(data: dict[str, Any]) -> list[dict[str, Any]]:
    """The operations of `bank.json`. A bank tells their day, not when it told it: the day stands for both."""
    banks = {account["name"]: account["bank"] for account in data.get("accounts", [])}
    return [
        BankTransaction(
            movement_id=operation["id"],
            received=f"{operation['day']}T00:00",
            date=operation["day"],
            label=operation["label"],
            amount=operation["amount"],
            account=operation.get("account") or "",
            bank=banks.get(operation.get("account") or ""),
            category=operation.get("category") or "",
            link=None,
        ).to_dict()
        for operation in data.get("transactions", [])
    ]
