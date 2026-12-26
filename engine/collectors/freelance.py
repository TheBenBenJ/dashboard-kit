#!/usr/bin/env python3
"""Freelance theme without AI: read the Google Sheet "Comptabilité Freelance" and turn it into the `freelance` block of
jour.json -> freelance.json.

The sheet is private; three ways in, tried in this order:
  1. a read-only Google service account (key in the secrets store: `python3 core/keychain_secrets.py set google`, then
     share the Sheet read-only with the service account's address);
  2. a CSV publication of the tab (routine-config.json -> freelance.csv_url);
  3. freelance-sheet.json: the raw cells copied by the Claude routine with its Google Sheets connector (no
     interpretation).
Reading the cells is done here: month, billed days, excl. VAT, net, savings, charges, taxes, CFE, quarters, next debits.
If the sheet's structure changed, nothing is written and the output says what is missing: the page build keeps the last
reading.

  python3 collectors/freelance.py   # rereads the Sheet if an access exists, else freelance-sheet.json if < 26 h old

The JSON keys (`mois`, `ht`, `epargne`, `echeances`...) and the printed lines (shown by the refresh journal) are a
French contract and are not renamed.
"""

from __future__ import annotations

import base64
import csv
import datetime
import io
import json
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.keychain_secrets import read_json_secret  # noqa: E402
from core.paths import config_path, store_path  # noqa: E402

CONFIG = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
CFG = CONFIG["freelance"]
RAW_CELLS_PATH, OUTPUT_PATH = store_path("freelance-sheet.json", ensure=True), store_path("freelance.json", ensure=True)
MONTH_NAMES = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]
REQUEST_TIMEOUT_SECONDS = 20
SERVICE_ACCOUNT_TOKEN_LIFETIME_SECONDS = 3600
COPIED_CELLS_MAX_AGE_SECONDS = 26 * 3600
ISO_MINUTE_CHARS = 16  # YYYY-MM-DDTHH:MM
SHORT_DATE_GRACE_DAYS = 31  # a date passed by more than this is the same day next year
MONTHS_IN_YEAR = 12
SHEETS_SCOPE = "https://www.googleapis.com/auth/spreadsheets.readonly"
TOKEN_URL = "https://oauth2.googleapis.com/token"
YEAR_ROW = re.compile(r"\d{4}")  # a row holding only a year ends a table
# Columns of a quarter row of _declarations: quarter, turnover, URSSAF, VAT, then the two debit dates.
URSSAF_DEBIT_COLUMN = 4
TAX_DEBIT_COLUMN = 5
# What reading the Sheet can raise: the network or openssl (OSError, SubprocessError), a bad answer (ValueError,
# KeyError, TypeError).
READ_ERRORS = (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError)


def say(text: str) -> None:
    """Print one line of the collector's summary (the refresh journal shows it)."""
    sys.stdout.write(text + "\n")


def strip_accents(text: Any) -> str:
    """Lower-case, accent-free, trimmed text, to compare the Sheet's labels."""
    return (
        "".join(c for c in unicodedata.normalize("NFD", str(text)) if unicodedata.category(c) != "Mn").lower().strip()
    )


def parse_amount(text: Any) -> int | float:
    """ "6 960 €", "14,5", "-150 €", "   -    € " -> 6960, 14.5, -150, 0; ValueError when it is not a number.

    The Sheets API sends formatted values, and the Sheet's French locale groups thousands with a narrow no-break space
    (U+202F), sometimes a no-break space (U+00A0). `str.split()` drops every Unicode space, so this code holds no
    invisible character that an editor can silently turn into an ASCII space (that breaks every reading).
    A Unicode minus sign (U+2212) counts as "-".
    """
    cleaned = "".join(str(text).split()).replace("€", "").replace("\u2212", "-").replace(",", ".")
    if cleaned in ("", "-"):
        return 0
    value = float(cleaned)
    return int(value) if value == int(value) else value


def _amount_in(text: str, column: str, row: str = "") -> int | float:
    """`parse_amount` of one Sheet cell, whose refusal names the cell (column title, row label) instead of its content.

    The message is printed into the refresh journal, which GET /refresh-runs serves: an amount read from the Sheet is
    personal, and the column and the row are enough to find the bad cell.
    """
    try:
        return parse_amount(text)
    except ValueError:
        where = f"« {column} » ({row})" if row else f"« {column} »"
        raise ValueError(f"montant illisible dans {where}") from None  # the chained error would echo the amount


def format_euros(value: float) -> str:
    """Format an amount as whole euros with a space thousands separator (`1 234 €`)."""
    return f"{value:,.0f} €".replace(",", " ")


def service_account_token(account: dict[str, str]) -> str:
    """OAuth token of a service account (RS256 JWT signed by openssl, no Google library), read-only Sheets scope."""

    def b64(data: bytes) -> bytes:
        """Base64url without padding, as JWTs require."""
        return base64.urlsafe_b64encode(data).rstrip(b"=")

    now = int(time.time())
    to_sign = (
        b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
        + b"."
        + b64(
            json.dumps(
                {
                    "iss": account["client_email"],
                    "scope": SHEETS_SCOPE,
                    "aud": TOKEN_URL,
                    "iat": now,
                    "exp": now + SERVICE_ACCOUNT_TOKEN_LIFETIME_SECONDS,
                }
            ).encode()
        )
    )
    with tempfile.NamedTemporaryFile("w", suffix=".pem") as key:  # created 0600, deleted when the block ends
        key.write(account["private_key"])
        key.flush()
        signature = subprocess.run(
            ["openssl", "dgst", "-sha256", "-sign", key.name], input=to_sign, capture_output=True, check=True
        ).stdout
    body = urllib.parse.urlencode(
        {
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": (to_sign + b"." + b64(signature)).decode(),
        }
    ).encode()
    with urllib.request.urlopen(
        urllib.request.Request(TOKEN_URL, data=body), timeout=REQUEST_TIMEOUT_SECONDS
    ) as response:
        return json.loads(response.read())["access_token"]


def read_sheet() -> tuple[list[list[str]] | None, str, datetime.datetime | None, bool]:
    """(the tab's cells, origin, read time, copied by the routine?) or (None, reason, None, False)."""
    account = read_json_secret("google")
    if account:
        cell_range = urllib.parse.quote(f"'{CFG['onglet']}'!{CFG['plage']}")
        url = f"https://sheets.googleapis.com/v4/spreadsheets/{CFG['spreadsheet_id']}/values/{cell_range}"
        request = urllib.request.Request(url, headers={"Authorization": "Bearer " + service_account_token(account)})
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return (
                json.loads(response.read()).get("values", []),
                "Google Sheets (compte de service)",
                datetime.datetime.now(),
                False,
            )
    if CFG.get("csv_url"):
        with urllib.request.urlopen(CFG["csv_url"], timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return (
                list(csv.reader(io.StringIO(response.read().decode("utf-8")))),
                "Google Sheets (CSV publié)",
                datetime.datetime.now(),
                False,
            )
    if RAW_CELLS_PATH.exists():
        raw = json.loads(RAW_CELLS_PATH.read_text(encoding="utf-8"))
        read_at = datetime.datetime.fromisoformat(raw["lu_le"])
        if (datetime.datetime.now() - read_at).total_seconds() < COPIED_CELLS_MAX_AGE_SECONDS:
            return raw["values"], raw.get("source", "Google Sheets (connecteur de la routine Claude)"), read_at, True
        return (
            None,
            f"cellules recopiées par la routine le {raw['lu_le'][:ISO_MINUTE_CHARS]}, trop anciennes",
            None,
            False,
        )
    return None, "aucun accès au Sheet (ni compte de service, ni CSV publié, ni relevé de la routine)", None, False


def find_row(values: list[list[str]], start: str) -> int | None:
    """Index of the first row whose first non-empty cell starts with `start` (accents ignored), else None."""
    for i, row in enumerate(values):
        cells = [c for c in row if str(c).strip()]
        if cells and strip_accents(cells[0]).startswith(strip_accents(start)):
            return i
    return None


def next_short_date(text: str, reference: datetime.date) -> datetime.date:
    """ "03/11" -> the next date with that day and month (this year, or next year if it passed over a month ago)."""
    day, month = (int(x) for x in text.split("/")[:2])
    date = datetime.date(reference.year, month, day)
    return (
        date
        if date >= reference - datetime.timedelta(days=SHORT_DATE_GRACE_DAYS)
        else date.replace(year=reference.year + 1)
    )


def _month_index(name: str) -> int | None:
    names = [strip_accents(m) for m in MONTH_NAMES]
    return names.index(name) if name in names else None


def _markers(values: list[list[str]]) -> tuple[int, ...]:
    """Rows of the four landmarks (billing month, monthly header, declarations, top), ValueError if one is missing."""
    found = {
        "« Mois de facturation »": find_row(values, "Mois de facturation"),
        "tableau mensuel (ligne « Mois »)": next(
            (
                i
                for i, row in enumerate(values)
                if row and strip_accents(row[0]) == "mois" and any("jours factures" in strip_accents(c) for c in row)
            ),
            None,
        ),
        "tableau des déclarations": find_row(values, "Déclaration"),
        "repères du haut": next(
            (i for i, row in enumerate(values) if any("prochain urssaf" in strip_accents(c) for c in row)), None
        ),
    }
    missing = [name for name, index in found.items() if index is None]
    if missing:
        raise ValueError("structure du Sheet changée, introuvable : " + ", ".join(missing))
    return tuple(index for index in found.values() if index is not None)


def _forecast_rank(values: list[list[str]], billing_row: int) -> int:
    """Rank of the first forecast month: the months up to the billing month are billed, the next ones are forecasts."""
    after = values[billing_row + 1] if billing_row + 1 < len(values) else []
    month = next((strip_accents(c) for c in after if c), "")
    index = _month_index(month)
    if index is None:
        raise ValueError(f"« Mois de facturation » illisible : {month!r}")
    return index + 1


def _monthly_table(values: list[list[str]], header_row: int) -> list[dict[str, Any]]:
    """The twelve months of the monthly table, columns found by their titles."""
    headers = [strip_accents(c) for c in values[header_row]]

    def column(*starts: str) -> int | None:
        """Index of the first column whose title starts with one of `starts`."""
        return next((k for k, h in enumerate(headers) if any(h.startswith(s) for s in starts)), None)

    found_columns = {
        "jours": column("jours factures"),
        "ht": column("montant ht"),
        "net": column("revenu net"),
        "epargne": column("epargne (fin"),
        "charges": column("charges sociales"),
        "impots": column("impots"),
        "cfe": column("cfe"),
    }
    if any(v is None for v in found_columns.values()):
        raise ValueError(
            "colonnes du tableau mensuel introuvables : " + ", ".join(k for k, v in found_columns.items() if v is None)
        )
    columns = {k: v for k, v in found_columns.items() if v is not None}
    months = []
    for row in values[header_row + 1 :]:
        if not row or not row[0] or YEAR_ROW.fullmatch(row[0]):
            break
        index = _month_index(strip_accents(row[0]))
        if index is None:
            raise ValueError(f"ligne inattendue dans le tableau mensuel : {row[0]!r}")
        month = MONTH_NAMES[index]
        amounts = {
            k: _amount_in(row[c], values[header_row][c], month) if c < len(row) else 0 for k, c in columns.items()
        }
        months.append(
            MonthRow(
                month=month,
                days=amounts["jours"],
                revenue_ht=amounts["ht"],
                net=amounts["net"],
                savings=amounts["epargne"],
                social_charges=amounts["charges"],
                taxes=amounts["impots"],
                cfe=amounts["cfe"],
            ).to_dict()
        )
    if len(months) != MONTHS_IN_YEAR:
        raise ValueError(f"{len(months)} mois lus au lieu de 12")
    return months


@dataclass(slots=True)
class MonthRow:
    """One month of the Sheet's monthly table, in euros (`days` is a number of days billed)."""

    month: str
    days: float
    revenue_ht: float
    net: float
    savings: float
    social_charges: float
    taxes: float
    cfe: float

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the `freelance` block."""
        return {
            "mois": self.month,
            "jours": self.days,
            "ht": self.revenue_ht,
            "net": self.net,
            "epargne": self.savings,
            "charges": self.social_charges,
            "impots": self.taxes,
            "cfe": self.cfe,
        }


@dataclass(slots=True)
class FreelanceKpi:
    """A figure at the top of the Freelance tab: label, displayed value, the line under it."""

    label: str
    value: str
    note: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the `freelance` block."""
        return {"libelle": self.label, "valeur": self.value, "note": self.note}


@dataclass(slots=True)
class FreelanceDeadline:
    """A coming debit (URSSAF or tax) in euros, on an ISO date."""

    label: str
    amount: float
    date: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the `freelance` block."""
        return {"libelle": self.label, "montant": self.amount, "date": self.date}


@dataclass(slots=True)
class FreelanceBlock:
    """The `freelance` block of jour.json (instructions §4.3 and §4.8)."""

    summary: str
    kpis: list[dict[str, Any]]
    months: list[dict[str, Any]]
    forecast_from: int
    deadlines: list[dict[str, Any]]
    quarters: list[list[str]]
    note: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the `freelance` block."""
        return {
            "resume": self.summary,
            "kpis": self.kpis,
            "mois": self.months,
            "previsionnel_depuis": self.forecast_from,
            "echeances": self.deadlines,
            "trimestres": self.quarters,
            "note": self.note,
        }


def _declarations(values: list[list[str]], header_row: int) -> list[list[str]]:
    """Quarterly declarations: quarter, declared turnover, URSSAF, VAT, URSSAF debit date, tax debit date."""
    headers = [strip_accents(c) for c in values[header_row]]

    def column(test: Callable[[str], bool]) -> int | None:
        """Index of the first column whose title passes `test`."""
        return next((k for k, h in enumerate(headers) if test(h)), None)

    found_columns = {
        "ca": column(lambda h: h.startswith("ca declare")),
        "urssaf": column(lambda h: h == "urssaf"),
        "tva": column(lambda h: h == "tva"),
        "prv_u": column(lambda h: h.startswith("urssaf : prv")),
        "prv_i": column(lambda h: h.startswith("impot : prv")),
    }
    if any(v is None for v in found_columns.values()):
        raise ValueError(
            "colonnes des déclarations introuvables : " + ", ".join(k for k, v in found_columns.items() if v is None)
        )
    columns = {k: v for k, v in found_columns.items() if v is not None}
    quarters = []
    for row in values[header_row + 1 :]:
        if not row or not row[0] or YEAR_ROW.fullmatch(row[0]):
            break

        def cell(key: str, row: list[str] = row) -> str:
            """Cell of the current row in the named column, empty when the row is short."""
            return row[columns[key]] if columns[key] < len(row) else ""

        def euros(key: str, row: list[str] = row) -> str:
            """Amount of the current row in the named column, as whole euros."""
            return format_euros(_amount_in(cell(key, row), values[header_row][columns[key]], row[0]))

        quarters.append(
            [
                row[0],
                euros("ca"),
                euros("urssaf"),
                euros("tva"),
                cell("prv_u"),
                cell("prv_i"),
            ]
        )
    return quarters


def _highlights(
    values: list[list[str]], landmarks_row: int, quarters: list[list[str]], today: datetime.date
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The top landmarks: next URSSAF, next tax, end-of-month savings -> (kpis, deadlines)."""
    top = values[landmarks_row]
    below = values[landmarks_row + 1] if landmarks_row + 1 < len(values) else []

    def landmark(word: str) -> str:
        """Text under the top cell that contains `word`."""
        return next((below[k] if k < len(below) else "" for k, c in enumerate(top) if word in strip_accents(c)), "")

    kpis, deadlines = [], []
    for word, label, deadline_name, debit_column in (
        ("prochain urssaf", "Prochain URSSAF", "URSSAF", URSSAF_DEBIT_COLUMN),
        ("prochain impot", "Prochain impôt", "Impôt", TAX_DEBIT_COLUMN),
    ):
        text = landmark(word)
        match = re.match(r"\s*(\d{1,2}/\d{1,2})\s*:\s*(.+)$", text)
        if not match:
            nothing = strip_accents(text) in ("", "aucun")
            kpis.append(
                FreelanceKpi(
                    label=label,
                    value=text or "Aucun",
                    note="rien d'affiché dans le Sheet" if nothing else "d'après le Sheet",
                ).to_dict()
            )
            continue
        date, amount = next_short_date(match.group(1), today), _amount_in(match.group(2), label)
        day_and_month = f"{date.day} {MONTH_NAMES[date.month - 1]}"
        quarter = next((q[0] for q in quarters if strip_accents(q[debit_column]) == strip_accents(day_and_month)), None)
        rank = re.match(r"(\d+)", quarter or "")
        deadlines.append(
            FreelanceDeadline(
                label=f"{deadline_name} ({rank.group(1)}e trimestre)" if rank else deadline_name,
                amount=amount,
                date=date.isoformat(),
            ).to_dict()
        )
        kpis.append(FreelanceKpi(label=label, value=format_euros(amount), note=f"le {day_and_month}").to_dict())
    savings_label = next((c for c in top if "epargne fin" in strip_accents(c)), "")
    if savings_label:
        kpis.append(
            FreelanceKpi(
                label=savings_label.capitalize(),
                value=format_euros(_amount_in(landmark("epargne fin"), savings_label)),
                note="d'après le Sheet",
            ).to_dict()
        )
    return kpis, deadlines


def parse_sheet(values: list[list[Any]], read_at: datetime.datetime) -> dict[str, Any]:
    """Cells -> `freelance` block in jour.json's format (§4.3 and §4.8 of the instructions).

    ValueError when a landmark is missing.
    """
    values = [[str(c).strip() for c in row] for row in values]
    today = read_at.date()
    billing_row, month_row, declarations_row, landmarks_row = _markers(values)
    forecast_from = _forecast_rank(values, billing_row)
    months = _monthly_table(values, month_row)
    quarters = _declarations(values, declarations_row)
    kpis, deadlines = _highlights(values, landmarks_row, quarters, today)
    current = months[today.month - 1]
    state = "facturé" if today.month <= forecast_from else "prévu"
    summary = (
        f"{current['mois'].capitalize()} {state} à {format_euros(current['ht'])} HT ; "
        f"épargne de fin {current['mois']} à {format_euros(current['epargne'])}, d'après le Sheet."
    )
    return FreelanceBlock(
        summary=summary,
        kpis=kpis,
        months=months,
        forecast_from=forecast_from,
        deadlines=deadlines,
        quarters=quarters,
        note=(
            f"Lu dans le Google Sheet le {today.day} {MONTH_NAMES[today.month - 1]} "
            f"à {read_at.hour} h {read_at.minute:02d}."
        ),
    ).to_dict()


def _write_json(path: Path, data: dict[str, Any], indent: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf-8")


def main() -> int:
    """Read the Sheet, keep the cells read, write freelance.json; 0 when done or when there is no access."""
    try:
        values, source, read_at, copied = read_sheet()
    except READ_ERRORS as error:
        say(f"freelance : échec de lecture {type(error).__name__} {error}")
        return 1
    if values is None or read_at is None:
        say(f"freelance : {source} ; construire.py garde le dernier relevé")
        return 0
    if not copied:  # keep the cells read, as the routine would: a try of the reader needs no network
        _write_json(
            RAW_CELLS_PATH, {"lu_le": read_at.isoformat(timespec="minutes"), "source": source, "values": values}
        )
    try:
        block = parse_sheet(values, read_at)
    except ValueError as error:
        say(f"freelance : {error} ; rien d'écrit, construire.py garde le dernier relevé")
        return 1
    _write_json(
        OUTPUT_PATH, {"lu_le": read_at.isoformat(timespec="minutes"), "source": source, "freelance": block}, indent=1
    )
    say(
        f"freelance : {source}, {len(block['mois'])} mois, {len(block['trimestres'])} trimestres, "
        f"{len(block['echeances'])} échéance(s), prévisionnel dès le rang {block['previsionnel_depuis']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
