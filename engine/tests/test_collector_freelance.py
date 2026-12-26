#!/usr/bin/env python3
"""Characterization test of the Freelance collector (collectors/freelance.py): the reading of the accounting Sheet.

A made-up Sheet (billing month, monthly table of twelve months, quarterly declarations, the top landmarks with the
next URSSAF and tax payments) is parsed into the `freelance` block of jour.json; the refusals (a landmark missing, an
unreadable month, an unexpected row, missing columns) and the three ways to read the Sheet are checked, and `main` is
replayed on a fake reader. What is parsed and what is printed and written is frozen by hashes taken before the
collector's readability refactoring (the builders read freelance.json, the refresh journal shows the printed line).

python3 -I tests/test_collector_freelance.py
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import traceback
import unittest
from collections.abc import Callable
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, Never
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from collectors import freelance  # noqa: E402

READ_AT = datetime.datetime(2026, 11, 24, 9, 5)
MONTHS = [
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


def sheet(
    top_urssaf: str = "05/12 : 1 200 €",
    top_tax: str = "15/12 : 800 €",
    saving: str = "3 400 €",
    billing: str = "novembre",
    extra: Callable[[list[list[str]]], list[list[str]]] | None = None,
) -> list[list[str]]:
    """Rows of the freelance accounting sheet with the given headline cells."""
    rows = [
        ["Comptabilité Freelance"],
        ["Mois de facturation", ""],
        [billing],
        ["Prochain URSSAF", "Prochain impôt", "Épargne fin de mois"],
        [top_urssaf, top_tax, saving],
        [],
        [
            "Mois",
            "Jours facturés",
            "Montant HT",
            "Revenu net",
            "Épargne (fin de mois)",
            "Charges sociales",
            "Impôts",
            "CFE",
        ],
    ]
    for i, month in enumerate(MONTHS):
        rows.append(
            [
                month.capitalize(),
                str(10 + i),
                f"{6000 + 100 * i:,} €".replace(",", " "),
                f"{4000 + 50 * i} €",
                f"{1000 + i} €",
                f"{1200 + i} €",
                "-    €",
                "0 €",
            ]
        )
    rows += [
        [],
        ["Déclaration", "CA déclaré", "URSSAF", "TVA", "URSSAF : prv", "Impôt : prv"],
        ["1er trimestre 2026", "10 000 €", "2 200 €", "1 000 €", "5 mars", "15 mars"],
        ["2e trimestre 2026", "11 000 €", "2 300 €", "1 100 €", "5 juin", "15 juin"],
        ["4e trimestre 2026", "12 000 €", "2 400 €", "1 200 €", "5 décembre", "15 décembre"],
        ["2027"],
    ]
    return (extra or (lambda r: r))(rows)


UNREADABLE = "7\u202f777,77,7 €"  # two decimal commas: not a number


def with_cell(row_index, column, text):
    """A sheet change that puts `text` in one cell (row and column indexes of the rows `sheet` builds)."""

    def change(rows):
        rows = [list(row) for row in rows]
        rows[row_index][column] = text
        return rows

    return change


class ParsingTests(unittest.TestCase):
    """Parsing helpers of the accounting sheet: amounts, short dates, row finder."""

    def test_amounts_and_euros(self) -> None:
        """Amounts are parsed from French texts, euros formatted and accents stripped."""
        self.assertEqual(freelance.parse_amount("6 960 €"), 6960)
        self.assertEqual(freelance.parse_amount("14,5"), 14.5)
        self.assertEqual(freelance.parse_amount("-150 €"), -150)
        self.assertEqual(freelance.parse_amount("  -    € "), 0)
        self.assertEqual(freelance.parse_amount(""), 0)
        self.assertEqual(freelance.format_euros(12345), "12 345 €")
        self.assertEqual(freelance.strip_accents(" Épargne  Fin "), "epargne  fin")

    def test_french_amounts_as_google_sheets_formats_them(self) -> None:
        """The Sheets API groups thousands with U+202F (narrow no-break space) or U+00A0 (no-break space).

        Every input is written with escapes on purpose: a literal invisible space can be turned into an ASCII space by
        an editor without anyone seeing it, and the collector then fails on every reading (24/11, commit 43e0155).
        """
        cases = {
            "5\u202f800": 5800,
            "5 800": 5800,
            "5\u00a0800,50": 5800.5,
            "1\u202f234,5\u00a0€": 1234.5,
            "1\u202f234,56\u00a0€": 1234.56,
            "  6\u202f960,00  € ": 6960,
            "12\u202f345\u202f678 €": 12345678,
            "5\u2009800": 5800,
            "5\u2007800\t": 5800,
            "-150 €": -150,
            "-1\u202f234,50 €": -1234.5,
            "\u22121\u202f200 €": -1200,
            "": 0,
            "   ": 0,
            "-": 0,
            "  -    € ": 0,
            "\u00a0-\u00a0€\u00a0": 0,
            "\u202f-\u202f€": 0,
        }
        for text, expected in cases.items():
            with self.subTest(text=ascii(text)):
                value = freelance.parse_amount(text)
                self.assertEqual(value, expected)
                self.assertIs(type(value), type(expected))
        for value in (1200, 14.5, -150, 0):  # an already numeric cell (CSV or unformatted values) is kept as it is
            with self.subTest(value=value):
                self.assertEqual(freelance.parse_amount(value), value)

    def test_an_unreadable_amount_still_refuses_the_sheet(self) -> None:
        for text in ("5.800.00", "abc €", "12 %", "5\u200b800"):
            with self.subTest(text=ascii(text)), self.assertRaises(ValueError):
                freelance.parse_amount(text)

    def test_short_dates_roll_to_next_year_after_a_month(self) -> None:
        ref = datetime.date(2026, 11, 24)
        self.assertEqual(freelance.next_short_date("05/12", ref), datetime.date(2026, 12, 5))
        self.assertEqual(freelance.next_short_date("05/01", ref), datetime.date(2027, 1, 5))
        self.assertEqual(freelance.next_short_date("05/11", ref), datetime.date(2026, 11, 5))

    def test_the_row_finder(self) -> None:
        """The row finder matches a label without accents, or gives None."""
        rows = [["", " x "], ["", "Déclaration (2)", "y"]]
        self.assertEqual(freelance.find_row(rows, "declaration"), 1)
        self.assertIsNone(freelance.find_row(rows, "nothing"))


class AnalyseTests(unittest.TestCase):
    """Analysis of a whole sheet into the Freelance figures."""

    def analyse(self, **kwargs: Any) -> dict:
        """Parse a sheet built with these headline cells."""
        return freelance.parse_sheet(sheet(**kwargs), READ_AT)

    def test_a_full_sheet(self) -> None:
        """A full sheet gives every month, the forecast start, the KPIs and the next payments."""
        block = self.analyse()
        self.assertEqual([m["mois"] for m in block["mois"]], MONTHS)
        self.assertEqual(block["previsionnel_depuis"], 11)
        self.assertEqual(
            block["mois"][0],
            {
                "mois": "janvier",
                "jours": 10,
                "ht": 6000,
                "net": 4000,
                "epargne": 1000,
                "charges": 1200,
                "impots": 0,
                "cfe": 0,
            },
        )
        self.assertEqual(
            block["echeances"],
            [
                {"libelle": "URSSAF (4e trimestre)", "montant": 1200, "date": "2026-12-05"},
                {"libelle": "Impôt (4e trimestre)", "montant": 800, "date": "2026-12-15"},
            ],
        )
        self.assertEqual(
            [k["libelle"] for k in block["kpis"]], ["Prochain URSSAF", "Prochain impôt", "Épargne fin de mois"]
        )
        self.assertEqual(block["kpis"][0], {"libelle": "Prochain URSSAF", "valeur": "1 200 €", "note": "le 5 décembre"})
        self.assertEqual(
            block["trimestres"][2], ["4e trimestre 2026", "12 000 €", "2 400 €", "1 200 €", "5 décembre", "15 décembre"]
        )
        self.assertTrue(block["resume"].startswith("Novembre facturé à 7 000 € HT"))
        self.assertEqual(block["note"], "Lu dans le Google Sheet le 24 novembre à 9 h 05.")
        self.assertEqual(
            hashlib.sha256(json.dumps(block, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16],
            "a553f7c9c392cda0",
        )

    def test_narrow_no_break_spaces_parse_like_plain_spaces(self) -> None:
        """The whole sheet with every thousands separator as the Sheets API sends it (U+202F) gives the same block."""

        def narrow(rows: list[list[str]]) -> list[list[str]]:
            return [[re.sub(r"(?<=\d) (?=\d{3}\b)", "\u202f", cell) for cell in row] for row in rows]

        cells = sheet(extra=narrow)
        self.assertGreater(sum("\u202f" in cell for row in cells for cell in row), 12)
        self.assertEqual(freelance.parse_sheet(cells, READ_AT), self.analyse())

    def test_without_next_payments_the_kpis_say_so(self) -> None:
        block = self.analyse(top_urssaf="Aucun", top_tax="", saving="")
        self.assertEqual(block["echeances"], [])
        self.assertEqual(
            block["kpis"][0], {"libelle": "Prochain URSSAF", "valeur": "Aucun", "note": "rien d'affiché dans le Sheet"}
        )
        self.assertEqual(
            block["kpis"][1], {"libelle": "Prochain impôt", "valeur": "Aucun", "note": "rien d'affiché dans le Sheet"}
        )
        self.assertEqual(
            hashlib.sha256(json.dumps(block, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16],
            "78bf90df9f769056",
        )

    def test_the_block_keeps_its_key_order(self) -> None:
        blocks = [self.analyse(), self.analyse(top_urssaf="Aucun", top_tax="", saving="")]
        text = json.dumps(blocks, ensure_ascii=False)  # key order matters here: no sort_keys
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest()[:16], "8b3ca722064b68b2")

    def test_an_unmatched_payment_date_has_no_quarter_rank(self) -> None:
        block = self.analyse(top_urssaf="09/12 : 500 €")
        self.assertEqual(block["echeances"][0]["libelle"], "URSSAF")

    def test_a_month_after_the_billing_month_is_a_forecast(self) -> None:
        block = self.analyse(billing="mars")
        self.assertEqual(block["previsionnel_depuis"], 3)
        self.assertIn("prévu à", block["resume"])

    def test_refusals(self) -> None:
        """Each structural change of the sheet is refused with its reason."""
        cases = {
            "missing landmarks": (lambda rows: rows[:1], "introuvable"),
            "unreadable billing month": (lambda rows: [rows[0], rows[1], ["blorp"], *rows[3:]], "illisible"),
            "unexpected monthly row": (lambda rows: [*rows[:8], ["Surprise"], *rows[8:]], "ligne inattendue"),
            "eleven months": (lambda rows: rows[:18] + rows[19:], "mois lus au lieu de 12"),
            "missing monthly column": (
                lambda rows: [*rows[:6], [c for c in rows[6] if c != "CFE"], *rows[7:]],
                "colonnes du tableau mensuel introuvables",
            ),
            "missing declaration column": (
                lambda rows: [r if r[:1] != ["Déclaration"] else ["Déclaration", "CA déclaré"] for r in rows],
                "colonnes des déclarations introuvables",
            ),
        }
        for name, (change, expected) in cases.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, expected):
                freelance.parse_sheet(sheet(extra=change), READ_AT)

    def test_an_unreadable_amount_names_its_cell_never_its_content(self) -> None:
        """The refusal is printed into the refresh journal (GET /refresh-runs): column and row, not the amount."""
        cases = {
            "monthly table": (sheet(extra=with_cell(9, 2, UNREADABLE)), "« Montant HT » (mars)"),
            "declarations": (sheet(extra=with_cell(22, 2, UNREADABLE)), "« URSSAF » (2e trimestre 2026)"),
            "next payment": (sheet(top_urssaf="05/12 : " + UNREADABLE), "« Prochain URSSAF »"),
            "savings": (sheet(saving=UNREADABLE), "« Épargne fin de mois »"),
        }
        for name, (cells, where) in cases.items():
            with self.subTest(name):
                with self.assertRaises(ValueError) as caught:
                    freelance.parse_sheet(cells, READ_AT)
                self.assertEqual(str(caught.exception), "montant illisible dans " + where)
                self.assertNotIn("777", "".join(traceback.format_exception(caught.exception)))


class MainTests(unittest.TestCase):
    """The collector run: sheet kept, routine copy, no access, changed structure, read errors."""

    def run_main(
        self, reader: Callable[[], tuple[list[list[str]] | None, str, datetime.datetime | None, bool]]
    ) -> tuple[int, str, dict]:
        """Run the collector with this sheet reader; return the exit code, what it printed and the files written."""
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with (
                mock.patch.object(freelance, "read_sheet", reader),
                mock.patch.object(freelance, "RAW_CELLS_PATH", folder / "freelance-sheet.json"),
                mock.patch.object(freelance, "OUTPUT_PATH", folder / "freelance.json"),
                redirect_stdout(out),
            ):
                code = freelance.main()
            files = {p.name: p.read_text(encoding="utf-8") for p in sorted(folder.iterdir())}
        return code, out.getvalue(), files

    def test_a_read_sheet_is_kept_and_parsed(self) -> None:
        code, printed, files = self.run_main(lambda: (sheet(), "Google Sheets (CSV publié)", READ_AT, False))
        self.assertEqual((code, sorted(files)), (0, ["freelance-sheet.json", "freelance.json"]))
        self.assertEqual(
            printed,
            "freelance : Google Sheets (CSV publié), 12 mois, 3 trimestres, 2 échéance(s), "
            "prévisionnel dès le rang 11\n",
        )
        self.assertEqual(
            hashlib.sha256((printed + "".join(files[k] for k in sorted(files))).encode()).hexdigest()[:16],
            "3683e94b41572bf6",
        )

    def test_cells_copied_by_the_routine_are_not_written_back(self) -> None:
        code, _, files = self.run_main(lambda: (sheet(), "routine", READ_AT, True))
        self.assertEqual((code, sorted(files)), (0, ["freelance.json"]))

    def test_no_access_keeps_the_last_reading(self) -> None:
        code, printed, files = self.run_main(lambda: (None, "aucun accès", None, False))
        self.assertEqual((code, files), (0, {}))
        self.assertEqual(printed, "freelance : aucun accès ; construire.py garde le dernier relevé\n")

    def test_a_changed_structure_writes_nothing_and_fails(self) -> None:
        code, printed, files = self.run_main(lambda: ([["nothing"]], "src", READ_AT, True))
        self.assertEqual((code, files), (1, {}))
        self.assertIn("structure du Sheet changée", printed)

    def test_an_unreadable_amount_is_reported_without_its_value(self) -> None:
        cells = sheet(extra=with_cell(9, 2, UNREADABLE))
        code, printed, files = self.run_main(lambda: (cells, "src", READ_AT, True))
        self.assertEqual((code, files), (1, {}))
        self.assertEqual(
            printed,
            "freelance : montant illisible dans « Montant HT » (mars) ; rien d'écrit, construire.py garde le dernier "
            "relevé\n",
        )

    def test_a_read_error_is_reported(self) -> None:
        def broken() -> Never:
            raise OSError("down")

        code, printed, _ = self.run_main(broken)
        self.assertEqual((code, printed), (1, "freelance : échec de lecture OSError down\n"))


class ReadTests(unittest.TestCase):
    """Choice between the direct read and the routine copy of the sheet."""

    def test_the_routine_copy_is_used_while_recent_and_refused_when_old(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "freelance-sheet.json"
            with (
                mock.patch.object(freelance, "RAW_CELLS_PATH", raw),
                mock.patch.object(freelance, "read_json_secret", lambda name: None),
                mock.patch.dict(freelance.CFG, {"csv_url": ""}),
            ):
                self.assertEqual(freelance.read_sheet()[0], None)
                recent = datetime.datetime.now() - datetime.timedelta(hours=2)
                raw.write_text(json.dumps({"lu_le": recent.isoformat(), "values": [["a"]]}), encoding="utf-8")
                values, source, read_at, copied = freelance.read_sheet()
                self.assertEqual(
                    (values, copied, source), ([["a"]], True, "Google Sheets (connecteur de la routine Claude)")
                )
                old = datetime.datetime.now() - datetime.timedelta(hours=30)
                raw.write_text(json.dumps({"lu_le": old.isoformat(), "values": [["a"]]}), encoding="utf-8")
                self.assertIn("trop anciennes", freelance.read_sheet()[1])


if __name__ == "__main__":
    unittest.main()
