"""Bank operations from a CSV export. Every bank has its own columns: they are recognised by their titles."""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from kit.contract import Context, Lead, ProviderError
from kit.shapes import Account, BankData, Transaction

DATE_FORMATS = ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y")
HEADER_ROWS_READ = 25  # some exports start with the account's details
DATE_TITLES = ("date operation", "date de l'operation", "date comptable", "date")
LABEL_TITLES = ("libelle", "description", "intitule", "operation", "details", "payee")
AMOUNT_TITLES = ("montant", "amount")
DEBIT_TITLES, CREDIT_TITLES = ("debit",), ("credit",)
CATEGORY_TITLES = ("categorie", "category")
EXPORT_FOLDERS = ("Downloads", "Téléchargements", "Documents")
FILES_READ, MAX_FILE_BYTES = 40, 2_000_000


@dataclass(frozen=True, slots=True)
class Columns:
    """Where each piece of an operation is; an amount is either one column, or a debit and a credit."""

    date: int
    label: int
    amount: int | None
    debit: int | None
    credit: int | None
    category: int | None


def _plain(text: str) -> str:
    letters = unicodedata.normalize("NFD", text.strip().lower())
    return "".join(letter for letter in letters if not unicodedata.combining(letter))


def _find(titles: list[str], wanted: tuple[str, ...]) -> int | None:
    """The first column whose title starts with one of the names, the most precise name first."""
    return next((titles.index(title) for name in wanted for title in titles if title.startswith(name)), None)


def _columns(row: list[str]) -> Columns | None:
    titles = [_plain(cell) for cell in row]
    date, label = _find(titles, DATE_TITLES), _find(titles, LABEL_TITLES)
    amount, debit, credit = (_find(titles, names) for names in (AMOUNT_TITLES, DEBIT_TITLES, CREDIT_TITLES))
    if date is None or label is None or (amount is None and debit is None and credit is None):
        return None
    return Columns(date, label, amount, debit, credit, _find(titles, CATEGORY_TITLES))


def read_number(text: str) -> float | None:
    """An amount written the French or the English way, None when there is none."""
    cleaned = re.sub(r"[^\d,.+-]", "", text.replace("\u2212", "-"))
    if not re.search(r"\d", cleaned):
        return None
    comma, point = cleaned.rfind(","), cleaned.rfind(".")
    decimal, thousands = (",", ".") if comma > point else (".", ",")
    try:
        return float(cleaned.replace(thousands, "").replace(decimal, "."))
    except ValueError:
        return None


def _day(text: str) -> str:
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text.strip()[:10], pattern).date().isoformat()
        except ValueError:
            continue
    return ""


def _amount(row: list[str], columns: Columns) -> float | None:
    if columns.amount is not None:
        return read_number(row[columns.amount])
    debit = read_number(row[columns.debit]) if columns.debit is not None else None
    if debit:
        return -abs(debit)
    return read_number(row[columns.credit]) if columns.credit is not None else None


def _rows(text: str) -> list[list[str]]:
    """The rows, with the separator that cuts the file in the most columns."""
    text = text.lstrip("\ufeff")
    lines = text.splitlines()[:HEADER_ROWS_READ]
    separator = max(";,\t|", key=lambda mark: sum(line.count(mark) for line in lines))
    return list(csv.reader(io.StringIO(text, newline=""), delimiter=separator))  # a quoted label may hold line breaks


def read_operations(text: str, account: str) -> list[Transaction]:
    """The operations of an export, newest first; the rows that are not operations are left out."""
    rows = _rows(text)
    start, columns = next(
        ((index, found) for index, row in enumerate(rows[:HEADER_ROWS_READ]) if (found := _columns(row))), (0, None)
    )
    if columns is None:
        raise ProviderError("ce fichier n'a pas de colonnes date, libellé et montant")
    operations = []
    for index, row in enumerate(rows[start + 1 :]):
        if len(row) < len(rows[start]):
            continue
        day, amount = _day(row[columns.date]), _amount(row, columns)
        if not day or amount is None:
            continue
        category = row[columns.category].strip() if columns.category is not None else ""
        label = re.sub(r"\s+", " ", row[columns.label]).strip()
        operations.append(Transaction(f"{day}-{index}", day, label, amount, account, category))
    return sorted(operations, key=lambda operation: operation.day, reverse=True)


def collect(context: Context) -> BankData:
    """The operations of the imported file, and the balance the person wrote."""
    account = context.text("account") or "Compte courant"
    operations = read_operations(str(context.settings.get("file") or ""), account)
    balance = read_number(context.text("balance"))
    accounts = [Account(context.text("bank"), account, balance)] if balance is not None else []
    return BankData(accounts, operations, operations[0].day if operations else "")


def _content(path: Path) -> str:
    """The text of an export: UTF-8, else the old Windows encoding many banks still use."""
    content = path.read_bytes()
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return content.decode("cp1252", "replace")


def search(home: Path) -> list[Lead]:
    """The files downloaded lately that read as an export."""
    found = []
    files = [path for folder in EXPORT_FOLDERS for path in (home / folder).glob("*.[cC][sS][vV]") if path.is_file()]
    sizes = {path: path.stat() for path in files}
    latest = sorted(sizes, key=lambda path: sizes[path].st_mtime, reverse=True)[:FILES_READ]
    for path in latest:
        if sizes[path].st_size > MAX_FILE_BYTES:
            continue
        text = _content(path)
        try:
            is_export = bool(read_operations(text, ""))
        except (ProviderError, csv.Error):
            continue
        if is_export:
            found.append(Lead({"file": text}, str(path.relative_to(home)), path.stem))
    return found


def test(context: Context) -> str:
    """Count the operations and give their period."""
    operations = collect(context).transactions
    if not operations:
        raise ProviderError("le fichier est lu, mais il ne contient aucune opération")
    first, last = operations[-1].day, operations[0].day
    return (
        f"{len(operations)} opérations, du {first[8:]}/{first[5:7]}/{first[:4]} au {last[8:]}/{last[5:7]}/{last[:4]}."
    )
