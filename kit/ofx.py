"""Reads OFX, the file many banks and accounting programs export: its operations and the balance of each account.

Old files are SGML, where a value has no closing tag; new ones are XML. The same reading suits both.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import date

from kit.shapes import Transaction

STATEMENT = re.compile(r"<(?:CC)?STMTRS>(.*?)(?=<(?:CC)?STMTRS>|\Z)", re.S | re.I)
OPERATION = re.compile(r"<STMTTRN>(.*?)(?=<STMTTRN>|</STMTTRN>|</BANKTRANLIST>|\Z)", re.S | re.I)
BALANCE = re.compile(r"<LEDGERBAL>(.*?)(?=</LEDGERBAL>|<AVAILBAL>|\Z)", re.S | re.I)
SHOWN_DIGITS = 4  # the end of an account number is enough to tell it from the others


@dataclass(frozen=True, slots=True)
class Statement:
    """One account of the file; `balance` is None when the bank does not write it."""

    number: str
    balance: float | None = None
    balance_day: str = ""
    operations: list[Transaction] = field(default_factory=list)


def is_ofx(text: str) -> bool:
    """Whether a file is an OFX one, whatever its name."""
    return "<OFX>" in text.upper()


def _value(block: str, tag: str) -> str:
    found = re.search(rf"<{tag}>([^<\r\n]*)", block, re.I)
    return html.unescape(found[1]).strip() if found else ""


def _day(text: str) -> str:
    """« 20261224120000[+1:CET] » is the 24th."""
    try:
        return date(int(text[:4]), int(text[4:6]), int(text[6:8])).isoformat()
    except ValueError:
        return ""


def _amount(text: str) -> float | None:
    try:
        return float(text.replace(",", ".").replace(" ", ""))
    except ValueError:
        return None


def _operation(block: str, account: str) -> Transaction | None:
    day, amount = _day(_value(block, "DTPOSTED")), _amount(_value(block, "TRNAMT"))
    if not day or amount is None:
        return None
    name, memo = _value(block, "NAME"), _value(block, "MEMO")
    label = memo if memo.startswith(name) else " ".join(filter(None, (name, memo)))
    ident = _value(block, "FITID") or f"{day}-{amount}-{label}"
    return Transaction(f"{account}-{ident}", day, re.sub(r"\s+", " ", label), amount, account)


def read_statements(text: str) -> list[Statement]:
    """The accounts of the file, each with its operations, the newest first."""
    statements = []
    for block in STATEMENT.findall(text):
        number = _value(block, "ACCTID")[-SHOWN_DIGITS:]
        balance = (BALANCE.findall(block) or [""])[0]
        operations = [item for part in OPERATION.findall(block) if (item := _operation(part, number))]
        operations.sort(key=lambda item: item.day, reverse=True)
        day = _day(_value(balance, "DTASOF"))
        statements.append(Statement(number, _amount(_value(balance, "BALAMT")), day, operations))
    return statements
