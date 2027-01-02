#!/usr/bin/env python3
"""Characterization test of the direct Gmail merge and the Bankin' movements block.

The golden file `tests/golden/build_site_mail_bank.json` freezes the output of
`DashboardBuilder._merge_direct_gmail` and `DashboardBuilder.attach_bank_movements` before they were
split into named steps; it must stay identical. State is injected through the shared `DAY_DATA`
dict and the isolated data directory, so the test survives moving the code between modules.
Regenerate deliberately with `python3 -I tests/test_build_site_mail_bank_characterization.py --update`.
"""

from __future__ import annotations

import copy
import datetime
import json
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
for _path in (str(TESTS_DIR), str(TESTS_DIR.parent)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_brief_data_baseline  # noqa: E402, F401  (isolates DASHBOARD_DATA before build_site is imported)

import build_site  # noqa: E402
from build.calendar import DAY_DATA  # noqa: E402
from core import dates_fr  # noqa: E402
from core.paths import store_path  # noqa: E402

GOLDEN = TESTS_DIR / "golden" / "build_site_mail_bank.json"

MAILS = [
    {
        "categorie": "relance",
        "quand": "2026-11-24T07:10:00",
        "de": "Notifications HelloFresh",
        "adresse": "no-reply@hellofresh.fr",
        "objet": "Paiement refusé pour votre box " + "x" * 100,
        "lien": "https://mail.example/1",
    },
    {
        "categorie": "colis",
        "quand": "2026-11-23T18:00:00",
        "de": "Chronopost",
        "adresse": "avisage@chronopost.fr",
        "objet": "Votre colis est disponible",
    },
    {
        "categorie": "colis",
        "quand": "2026-11-24T09:00:00",
        "de": "Chronopost bis",
        "adresse": "avisage@chronopost.fr",
        "objet": "Doublon expéditeur",
    },
    {
        "categorie": "relance",
        "quand": "2026-11-20T09:00:00",
        "de": "Vieux",
        "adresse": "x@vieux.fr",
        "objet": "Trop ancien",
    },
    {
        "categorie": "pub",
        "quand": "2026-11-24T09:00:00",
        "de": "Pub",
        "adresse": "x@pub.fr",
        "objet": "Ignoré",
    },
    {"categorie": "relance", "quand": "", "de": "Sans date", "adresse": "x@sd.fr", "objet": "Sans date"},
    {
        "categorie": "relance",
        "quand": "2026-11-24T06:00:00",
        "de": "Orange",
        "adresse": "factures@orange.fr",
        "objet": "Facture impayée",
    },
]
PRESENT_ITEM = {"id": "ml-01", "titre": "Facture orange à régler", "expediteur": "orange"}


def _inbox(with_items: bool) -> dict[str, Any]:
    """The "À traiter" theme, with or without the mails block."""
    blocks: list[dict[str, Any]] = [{"type": "analyse", "points": []}]
    if with_items:
        blocks.append({"type": "items", "titre": "Mails", "items": [dict(PRESENT_ITEM)]})
    return {"id": "a-traiter", "blocs": blocks}


def run_gmail(gmail_ko: bool, with_items: bool, note_time: str | None) -> dict[str, Any]:
    """Merge the fixture mails into a fresh inbox and return inbox and builder note."""
    raw: dict[str, Any] = {"jours": 3, "mails": MAILS}
    if note_time:
        raw["releve_a"] = note_time
    path = store_path("mails-direct.json")
    path.write_text(json.dumps(raw), encoding="utf-8")
    inbox = _inbox(with_items)
    builder = types.SimpleNamespace(direct_mail_note=None)
    with mock.patch.dict(DAY_DATA, {"date": "2026-11-24"}):
        build_site.DashboardBuilder._merge_direct_gmail(builder, inbox, gmail_ko)
    return {"inbox": inbox, "note": builder.direct_mail_note}


def _budget_theme(with_month: bool) -> dict[str, Any]:
    """The Budget theme, with or without its month block."""
    blocks = [{"type": "kpis"}, {"type": "budget_mois"}, {"type": "autre"}] if with_month else [{"type": "kpis"}]
    return {"id": "budget", "blocs": blocks}


BANK_BASE: dict[str, Any] = {
    "titre": None,
    "source": "Gmail",
    "mouvements": [
        {
            "quand": "hier",
            "compte": "Compte A",
            "libelle": "Courses · Alimentation",
            "montant": -42.5,
            "lien": None,
        },
        {"quand": "hier", "compte": "Compte B", "libelle": "Salaire", "montant": 2000, "lien": None},
    ],
    "alertes": [{"ton": "mauvais", "titre": "Découvert proche.", "texte": "Compte A à -10 €"}],
}


def run_bank(bank: dict[str, Any] | None, loaded: bool, with_month: bool, no_budget: bool) -> dict[str, Any]:
    """Run `attach_bank_movements` and return the Budget blocks."""
    theme = _budget_theme(with_month)
    themes = [] if no_budget else [theme]
    builder = types.SimpleNamespace(themes=themes, balances_loaded=loaded)
    data: dict[str, Any] = {"date": "2026-11-24"}
    if bank is not None:
        data["banque"] = copy.deepcopy(bank)
    with mock.patch.dict(DAY_DATA, data, clear=True):
        build_site.DashboardBuilder.attach_bank_movements(builder)
    return {"blocs": theme["blocs"]}


def scenarios() -> dict[str, Any]:
    """Run every scenario and return JSON-serializable results."""
    out: dict[str, Any] = {}
    for ko in (False, True):
        for items in (False, True):
            for stamp in (None, "2026-11-24T07:55"):
                out[f"gmail ko={ko} items={items} stamp={stamp}"] = run_gmail(ko, items, stamp)
    no_alerts = {**BANK_BASE, "alertes": []}
    only_text = {"titre": None, "mouvements": [], "alertes": [], "texte": "Rien de spécial."}
    only_title = {"titre": "Une alerte de solde", "mouvements": [], "alertes": []}
    single = {**BANK_BASE, "mouvements": BANK_BASE["mouvements"][:1], "titre": "Un débit", "note": "Note perso"}
    cases = {"base": BANK_BASE, "no_alerts": no_alerts, "only_text": only_text, "only_title": only_title}
    cases["single"] = single
    cases["empty"] = {"titre": None, "mouvements": [], "alertes": []}
    for name, bank in cases.items():
        for loaded in (False, True):
            for month in (False, True):
                out[f"bank {name} loaded={loaded} month={month}"] = run_bank(bank, loaded, month, False)
    out["bank missing"] = run_bank(None, False, True, False)
    out["bank no budget theme"] = run_bank(BANK_BASE, False, True, True)
    return json.loads(json.dumps(out, ensure_ascii=False))


class MailBankCharacterizationTests(unittest.TestCase):
    """The direct Gmail merge and the Bankin' movements block compared with their golden JSON."""

    def test_output_matches_golden(self) -> None:
        with mock.patch.object(dates_fr, "paris_today", return_value=datetime.date(2026, 11, 24)):
            self.assertEqual(scenarios(), json.loads(GOLDEN.read_text(encoding="utf-8")))


if __name__ == "__main__":
    if "--update" in sys.argv:
        GOLDEN.write_text(json.dumps(scenarios(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        sys.stdout.write(f"wrote {GOLDEN}\n")
    else:
        unittest.main()
