#!/usr/bin/env python3
"""Offline unit tests for dashboard builders (`build.budget.finances`, `build.groceries`, `collectors.tv_schedule`)."""

from __future__ import annotations

import datetime
import json
import os
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Inject a synthetic `build.context` module so tests run offline in CI without untracked `jour.json` / `web-data.json`.
from core.dates_fr import date_fr as _date_fr  # noqa: E402
from core.paths import config_path  # noqa: E402

_cfg = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
_ctx = types.ModuleType("build.context")
_ctx.ROOT = ROOT
_ctx.CONFIG = _cfg
_ctx.DAY_DATA = {"date": "2026-11-23", "themes": [], "tuiles": []}
_ctx.WEB_DATA = {"cours": [], "flux": {}, "erreurs": [], "genere_a": "2026-11-23T08:00"}
_ctx.TITLES = _cfg["themes"]["titres"]
_ctx.INCIDENTS = []
_ctx.date_fr = _date_fr
sys.modules["build.context"] = _ctx

from build.budget.finances import (  # noqa: E402
    display_name_of,
    is_debited_in,
    merchant_key,
    merchant_name,
    months_per_invoice,
    quote_unit,
)
from build.files import parse_file_stem, scan_files_theme  # noqa: E402
from build.groceries import aisle_of, drive_amount, drive_euros, format_pickup_slot  # noqa: E402
from build.wealth import build_amortization_schedule, build_loan_theme, build_wealth_theme  # noqa: E402
from collectors.tv_schedule import (  # noqa: E402
    DiscardedProgram,
    _extract_event_dates,
    _fixture_key,
    _parse_matchday,
    _parse_xmltv_instant,
    _teams_match,
)


class TestFinancesHelpers(unittest.TestCase):
    """Merchant keys, display names and recurring payments of the finances builder."""

    def test_merchant_key_and_display_name(self) -> None:
        self.assertEqual(merchant_key("CB Hellofresh Franc …"), "hellofresh franc")
        self.assertEqual(merchant_name("Google *google*one"), "Google One")
        self.assertEqual(merchant_name("Klarna*zalando Fr"), "Zalando Fr")
        self.assertEqual(merchant_name("Uber Eats Pending"), "Uber Eats")
        self.assertEqual(merchant_name("Ebay.fr/u Paris…"), "Ebay")
        self.assertEqual(merchant_name("CB SUPERMARCHE DU PORT"), "Supermarche du Port")
        self.assertEqual(merchant_name("PRLV SEPA SNCF CONNECT"), "SNCF Connect")
        self.assertEqual(merchant_name("EDF"), "EDF")
        self.assertEqual(merchant_name("CB Lpcm", category="Coiffeur - Autres", logo=False), "Coiffeur (LPCM)")
        self.assertEqual(
            display_name_of("CB Myiq.com/u New Yo…", {"domaine": "myiq.com", "nom": "MyIQ"}), ("MyIQ", "myiq.com")
        )

    def test_recurring_and_quote_unit(self) -> None:
        """Which month a fixed debit falls in, months per invoice and the unit shown for a quote."""
        self.assertTrue(is_debited_in({"libelle": "EDF"}, 11))
        self.assertTrue(is_debited_in({"libelle": "Impôt", "mois": [1, 2, 10]}, 10))
        self.assertFalse(is_debited_in({"libelle": "Impôt", "mois": [1, 2, 10]}, 11))
        self.assertEqual(months_per_invoice({"rythme": "par trimestre"}), 3)
        self.assertEqual(months_per_invoice({}), 1)
        self.assertEqual(quote_unit({"classe": "Indice", "devise": "EUR"}), "pts")
        self.assertEqual(quote_unit({"classe": "Devise", "symbole": "EURUSD=X", "devise": "USD"}), "EUR/USD")
        self.assertEqual(quote_unit({"classe": "ETF", "symbole": "CW8.PA", "devise": "EUR"}), "EUR")


class TestGroceriesHelpers(unittest.TestCase):
    """Drive amounts and aisle classification of the groceries builder."""

    def test_drive_amount_and_formatting(self) -> None:
        """The Drive amount, exact or estimated from the products, its euro text and the pickup slot."""
        self.assertEqual(drive_amount({"total": 89.84}), (89.84, False))
        self.assertEqual(
            drive_amount({"total": None, "produits": [{"qte": 2, "pu": 3.5}, {"qte": 1, "pu": 10.0}]}),
            (17.0, True),
        )
        self.assertEqual(drive_amount({"total": None, "produits": []}), (None, False))
        self.assertEqual(drive_euros(89.84, False), "89,84 €")
        self.assertEqual(drive_euros(65.2, True), "65 €")
        self.assertEqual(format_pickup_slot("14h00-14h30"), "14\xa0h – 14\xa0h\xa030")

    def test_aisle_classification(self) -> None:
        """Products are classified into their aisle, unknown ones into "Divers"."""
        self.assertEqual(aisle_of("Lessive liquide écologique"), "Maison")
        self.assertEqual(aisle_of("Bananes bio"), "Fruits et légumes")
        self.assertEqual(aisle_of("Skyr nature 0%"), "Frais")
        self.assertEqual(aisle_of("Objet inconnu XYZ"), "Divers")


class TestTvScheduleHelpers(unittest.TestCase):
    """XMLTV parsing and match events of the TV schedule collector."""

    def test_xmltv_parsing_and_matchday(self) -> None:
        """XMLTV instants, fixture keys and match days are parsed; invalid ones give None."""
        dt = _parse_xmltv_instant("20261123210000 +0100")
        self.assertEqual(dt, datetime.datetime(2026, 11, 23, 20, 0, tzinfo=datetime.UTC))
        self.assertIsNone(_parse_xmltv_instant("invalid"))
        self.assertEqual(_fixture_key("Rennes - Lyon"), "rennes / lyon")
        self.assertIsNone(_fixture_key("ATP Finals"))
        self.assertEqual(_parse_matchday("Ligue 1 - 12e journée"), ("ligue 1", 12))
        self.assertEqual(_parse_matchday("Top 14", "Match de la journée 9 en direct"), ("top 14", 9))

    def test_event_dates_teams_and_discarded_model(self) -> None:
        """Event dates found in a text, team matching across languages and a discarded programme's wire keys."""
        ref = datetime.date(2026, 11, 23)
        dates = _extract_event_dates("Le tournoi se déroule du 8 au 15 novembre.", ref)
        self.assertEqual(dates, [(datetime.date(2026, 11, 15), "periode")])
        self.assertTrue(_teams_match({"barcelone"}, {"barcelona"}))
        self.assertFalse(_teams_match({"rennes"}, {"lyon"}))
        discarded = DiscardedProgram("2026-11-23", "14:00", "Canal+", "Football", "A / B", "rediff")
        self.assertEqual(
            discarded.to_dict(),
            {
                "jour": "2026-11-23",
                "heure": "14:00",
                "chaine": "Canal+",
                "sport": "Football",
                "titre": "A / B",
                "raison": "rediff",
            },
        )


class TestWealthAndFilesBuilders(unittest.TestCase):
    """Loan, wealth and file builders."""

    def test_loan_amortization_and_wealth_themes(self) -> None:
        """A loan schedule repays the capital evenly, and the loan and wealth themes hold their main blocks."""
        sched = build_amortization_schedule({"capital": 12000, "taux": 0.0, "duree": 12})
        self.assertEqual(len(sched["echeances"]), 12)
        self.assertEqual(sched["mensualite"], 1000.0)
        self.assertEqual(sched["echeances"][-1]["fin"], 0.0)

        loan_theme = build_loan_theme()
        if loan_theme is not None:
            self.assertEqual(loan_theme["id"], "emprunt")
            self.assertTrue(any(b["type"] == "aires" for b in loan_theme["blocs"]))

        wealth_theme = build_wealth_theme()
        if wealth_theme is not None:
            self.assertEqual(wealth_theme["id"], "patrimoine")
            self.assertTrue(any(b["type"] == "analyse" for b in wealth_theme["blocs"]))

    def test_file_name_parsing_and_icloud_scan(self) -> None:
        self.assertEqual(parse_file_stem("2026-10-05 URSSAF - Attestation"), ("2026-10-05", "URSSAF", "Attestation"))
        self.assertEqual(parse_file_stem("Notice simple"), (None, "", "Notice simple"))

        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "10 Impôts"
            folder.mkdir()
            (folder / "2026-05-01 DGFiP - Avis.pdf").write_bytes(b"%PDF-1.4 sample")
            orig = _ctx.CONFIG.get("papiers")
            try:
                _ctx.CONFIG["papiers"] = {
                    "racine": str(root),
                    "extensions": ["pdf"],
                    "epingles": [{"libelle": "Dernier avis", "motif": "Avis"}],
                }
                theme = scan_files_theme()
                self.assertIsNotNone(theme)
                assert theme is not None
                self.assertEqual(theme["id"], "papiers")
                self.assertEqual(theme["blocs"][0]["dossiers"][0]["nom"], "Impôts")
                self.assertEqual(theme["blocs"][0]["epingles"][0]["libelle"], "Dernier avis")
            finally:
                _ctx.CONFIG["papiers"] = orig


if __name__ == "__main__":
    unittest.main()
