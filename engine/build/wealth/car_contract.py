"""What the car's papers say: the texts of `config/car-contract.json`, typed.

A contract is one person's: its clauses, phone numbers and documents are settings, never code. The amounts and the
schedule stay in the store `emprunt-voiture.json`. Whatever the file leaves out is simply not shown.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

from core.paths import config_path

Line = TypeVar("Line")

CONTRACT_FILENAME = "car-contract.json"

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ContractNotice:
    """A reading point the contract calls for, whatever the date."""

    title: str
    text: str
    tone: str = "info"
    subtitle: str | None = None


@dataclass(frozen=True, slots=True)
class ContractLine:
    """A named line of a sheet: a cover, a case, a contact. Its cost is a text, or an amount charged each month."""

    name: str
    detail: str = ""
    cost: str = ""
    monthly: str | None = None  # key of the store's contract that holds the monthly amount


@dataclass(frozen=True, slots=True)
class ContractOption:
    """An option charged with the loan: insurance, warranty extension."""

    monthly: str  # key of the store's contract that holds the monthly amount
    label: str
    in_a_sentence: str
    color: str = "serie-3"


@dataclass(frozen=True, slots=True)
class ContractFile:
    """A document of the contract, in the folder of papers."""

    name: str
    file: str


@dataclass(frozen=True, slots=True)
class CarContract:
    """The texts of the car's contract."""

    lender: str | None = None
    notices: list[ContractNotice] = field(default_factory=list)
    inspection_detail: str = ""
    last_payment_detail: str = ""
    kind_detail: str = ""
    capital_detail: str = ""
    security_detail: str = ""
    debit: str = ""
    options: list[ContractOption] = field(default_factory=list)
    covers: list[ContractLine] = field(default_factory=list)
    settling: str = ""
    changes: list[ContractLine] = field(default_factory=list)
    contacts: list[ContractLine] = field(default_factory=list)
    folder: str = ""
    place: str = ""
    files: list[ContractFile] = field(default_factory=list)
    schedule_note: str = ""


def _listed(raw: dict[str, Any], key: str, shape: Callable[..., Line]) -> list[Line]:
    return [shape(**entry) for entry in raw.get(key) or []]


def contract_from(raw: dict[str, Any]) -> CarContract:
    """The contract described by the content of `config/car-contract.json`."""
    documents = raw.get("documents") or {}
    texts = ("inspection_detail", "last_payment_detail", "kind_detail", "capital_detail", "security_detail", "debit")
    return CarContract(
        lender=raw.get("lender"),
        notices=_listed(raw, "notices", ContractNotice),
        options=_listed(raw, "options", ContractOption),
        covers=_listed(raw, "covers", ContractLine),
        changes=_listed(raw, "changes", ContractLine),
        contacts=_listed(raw, "contacts", ContractLine),
        files=_listed(documents, "files", ContractFile),
        folder=documents.get("folder", ""),
        place=documents.get("place", ""),
        **{key: raw.get(key, "") for key in (*texts, "settling", "schedule_note")},
    )


def read_car_contract() -> CarContract:
    """The contract's texts; an empty one, with a word in the log, when the file is unreadable."""
    path = config_path(CONTRACT_FILENAME)
    try:
        return contract_from(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return CarContract()
    except (OSError, ValueError, TypeError) as error:
        logger.warning("car contract unread (%s): %s", path, error)
        return CarContract()
