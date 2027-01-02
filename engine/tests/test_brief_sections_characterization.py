#!/usr/bin/env python3
"""Characterization test of the `write_brief` sections split into named steps.

Golden file: `tests/golden/brief_sections.json` (generated before the long functions were split).
It freezes the Bankin' section, the mail series grouping and the football theme on synthetic data.
Regenerate deliberately with `python3 -I tests/test_brief_sections_characterization.py --update`.
"""

from __future__ import annotations

import copy
import datetime
import json
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
for _path in (str(TESTS_DIR), str(TESTS_DIR.parent)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_write_brief  # noqa: E402

from core import dates_fr  # noqa: E402
from write_brief_parts import day_data, mail_pipeline, sports_pipeline  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402

GOLDEN = TESTS_DIR / "golden" / "brief_sections.json"
NOW = datetime.datetime(2026, 11, 24, 9, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))


def _movement(received: str, label: str, amount: float, **extra: Any) -> dict[str, Any]:
    """One bank movement as the bank store keeps it."""
    return {
        "recu": received,
        "date": received[:10],
        "compte": "Courant",
        "banque": "Crédit Agricole de Normandie",
        "libelle": label,
        "montant": amount,
        **extra,
    }


def _alert(received: str, account: str, kind: str, balance: float) -> dict[str, Any]:
    """One balance alert as the bank store keeps it."""
    return {"recu": received, "compte": account, "banque": "Revolut", "type": kind, "solde": balance}


BANK_FILES: dict[str, dict[str, Any]] = {
    "debits_and_credit": {
        "mouvements": [
            _movement("2026-11-24T08:00", "Carrefour", -42.5, categorie="Courses"),
            _movement("2026-11-24T08:10", "Boulangerie", -3.2),
            _movement("2026-11-24T08:20", "Salaire", 2100),
            _movement("2026-11-22T08:20", "Trop ancien", -9),
        ],
        "alertes": [],
    },
    "single_debit": {"mouvements": [_movement("2026-11-24T08:00", "Loyer", -700)], "alertes": []},
    "alerts_only": {
        "mouvements": [],
        "alertes": [
            _alert("2026-11-24T07:00", "Livret", "decouvert", -12.5),
            _alert("2026-11-24T08:00", "Livret", "decouvert", -15.5),
            _alert("2026-11-24T08:30", "Courant", "negatif", -3),
            _alert("2026-11-24T08:40", "Pro", "decouvert", -1),
            _alert("2026-11-24T08:50", "Joint", "negatif", -2),
        ],
    },
    "mixed": {
        "mouvements": [_movement("2026-11-24T08:00", "Netflix", -13.99), _movement("2026-11-24T08:30", "Don", 20)],
        "alertes": [_alert("2026-11-24T08:45", "Courant", "negatif", -3)],
    },
    "nothing_recent": {"mouvements": [_movement("2026-11-20T08:00", "Vieux", -1)], "alertes": []},
}


def run_bank(module: Any, files: dict[str, Any]) -> Any:
    """Run `banque()` on a fixture and return its result with the sources it declared."""
    ctx = test_write_brief.main_pass_context(NOW)
    with mock.patch.object(RunContext, "read_json", side_effect=lambda name, default=None: copy.deepcopy(files)):
        result = day_data.bank_activity(ctx)
    return {"result": result, "sources": list(ctx.sources)}


def _mail(address: str, sender: str, subject: str, when: str, **extra: Any) -> dict[str, Any]:
    """One direct mail as the mail store keeps it."""
    return {
        "adresse": address,
        "de": sender,
        "objet": subject,
        "quand": when,
        "lien": "https://m.test/" + subject,
        **extra,
    }


def _tag(family: str, priority: str, title: str, **extra: Any) -> dict[str, Any]:
    """One triage tag of a mail as the local model returns it."""
    return {
        "geste": True,
        "famille": family,
        "priorite": priority,
        "expediteur": "",
        "titre": title,
        "action": "Faire quelque chose.",
        "detail": "Détail du mail",
        **extra,
    }


def run_series(module: Any, kept: list[tuple[dict, dict]], start: str, series: dict[str, Any]) -> Any:
    """Run `_group_mail_series` with a given series cache and return items plus the updated cache."""
    ctx = test_write_brief.main_pass_context(NOW)
    ctx.cache = {"series": copy.deepcopy(series)}
    items = mail_pipeline._group_mail_series(ctx, copy.deepcopy(kept), start)
    return {"items": items, "series": ctx.cache["series"]}


def _reminder_mails() -> list[tuple[dict, dict]]:
    """Build three HelloFresh payment reminders, newest first."""
    reminders = [
        (
            _mail("billing@hellofresh.fr", "HelloFresh", "Paiement refusé", "2026-11-24T08:00:00"),
            _tag("paiement", "haute", "Paiement refusé", expediteur="HelloFresh", detail="Carte à changer"),
        ),
        (
            _mail("billing@hellofresh.fr", "HelloFresh", "Dernier rappel", "2026-11-22T08:00:00"),
            _tag("paiement", "moyenne", "Dernier rappel"),
        ),
        (
            _mail("billing@hellofresh.fr", "HelloFresh", "Premier rappel", "2026-11-21T09:00:00"),
            _tag("paiement", "basse", "Premier rappel"),
        ),
    ]
    return reminders


def _mixed_sender_mails() -> list[tuple[dict, dict]]:
    """Build mails from four senders, one of them already provisional."""
    mixed = [
        (
            _mail("prenom.exemple@gmail.com", "Alix Dupont", "Réponse attendue", "2026-11-24T07:00:00"),
            _tag("personne", "moyenne", "Répondre à Alix", expediteur="Alix Dupont"),
        ),
        (
            _mail("suivi@chronopost.fr", "Chronopost", "Colis disponible", "2026-11-23T10:00:00"),
            _tag("colis", "moyenne", "Retirer le colis", expediteur="Chronopost"),
        ),
        (
            _mail("shop@boutique.fr", "Boutique", "Commande expédiée", "2026-11-23T18:00:00"),
            _tag("achat", "basse", "Commande", expediteur="Boutique", geste=False, action="", provisoire=True),
        ),
        (
            _mail("shop@boutique.fr", "Boutique", "Facture", "2026-11-23T19:00:00"),
            _tag("achat", "basse", "Facture", expediteur="Boutique", geste=False, action="Rien à faire."),
        ),
    ]
    return mixed


def series_scenarios(module: Any) -> dict[str, Any]:
    """Run the mail-series grouping on five scenarios and return the JSON-safe results."""
    reminders = _reminder_mails()
    mixed = _mixed_sender_mails()
    old_series = {
        "hellofresh.fr|paiement": {
            "cle": "mail:hellofresh-paiement-2026-11-20",
            "expediteur": "HelloFresh",
            "premier": "2026-11-20",
            "dernier": "2026-11-21",
        },
        "vieux.fr|colis": {
            "cle": "mail:vieux-colis-2026-09-01",
            "expediteur": "Vieux",
            "premier": "",
            "dernier": "2026-09-01",
        },
    }
    gap_series = {
        "hellofresh.fr|paiement": {
            "cle": "mail:hellofresh-paiement-2026-11-01",
            "expediteur": "HelloFresh",
            "premier": "2026-11-01",
            "dernier": "2026-11-05",
        }
    }
    out = {
        "reminders_fresh": run_series(module, reminders, "2026-11-21", {}),
        "reminders_continuing": run_series(module, reminders, "2026-11-21", old_series),
        "reminders_gap": run_series(module, reminders, "2026-11-01", gap_series),
        "mixed_senders": run_series(module, mixed, "2026-11-20", {}),
        "empty": run_series(module, [], "2026-11-20", old_series),
    }
    return json.loads(json.dumps(out, ensure_ascii=False))


def _evening(key: str, title: str, hour: str, competition: str | None) -> dict[str, Any]:
    """One evening match of the sports reading."""
    return {
        "cle": key,
        "affiche": title,
        "competition": competition,
        "heure": hour,
        "classement": None,
        "forme_5_derniers": None,
    }


def _next_match(kind: str, date: str, home: bool) -> dict[str, Any]:
    """The next Rennes - Lyon match in competition `kind`, Rennes at home or away."""
    return {
        "affiche": "Rennes - Lyon",
        "date": date,
        "heure": "21:00",
        "quand": "mer. 25 nov., 21 h",
        "c_est": "demain",
        "competition": kind,
        "chaine": "Ligue 1+",
        "lieu": "à domicile, au Roazhon Park",
        "domicile": "Rennes" if home else "Lyon",
        "exterieur": "Lyon" if home else "Rennes",
        "suivie_domicile": home,
    }


def sports_scenarios(module: Any) -> dict[str, Any]:
    """Run the sports reading builders on canned matches and return their JSON-safe results."""
    articles = [{"titre": "Rennes prépare Lyon", "lien": "https://x.test/1"}]
    lineups = {"fiabilite": "probable", "source": "L'Équipe", "analyse": "Texte", "cles": ["a"], "note": "n"}
    match_info = {
        "date": "2026-11-25",
        "heure": "21:00",
        "quand": "mer. 25 nov., 21 h",
        "domicile": "Rennes",
        "exterieur": "Lyon",
        "suivie": "domicile",
        "competition": "Ligue 1",
    }
    other_info = {**match_info, "date": "2026-11-30"}
    evening = [_evening("a", "Nantes - Lille", "19:00", "Ligue 1"), _evening("b", "Rennes - Lyon", "21:00", None)]
    rennes_full = {
        "prochain": _next_match("Ligue 1", "2026-11-25", True),
        "coupe": _next_match("Ligue Europa", "2026-11-26", False),
    }
    cases = {
        "empty": ({}, [], None, []),
        "next_only_no_compos": ({"prochain": _next_match("Ligue 1", "2026-11-25", True)}, [], None, articles),
        "next_far_away": ({"prochain": _next_match("Ligue 1", "2026-12-25", True)}, evening, None, []),
        "full_with_compos_same_day": (rennes_full, evening, {**lineups, "_match": match_info}, articles),
        "compos_other_day": (rennes_full, evening, {**lineups, "_match": other_info}, articles),
        "compos_without_match_block": ({}, [], {**lineups, "_match": other_info}, []),
        "away_next": ({"prochain": _next_match("Ligue 1", "2026-11-25", False)}, evening[:1], None, articles),
    }
    out: dict[str, Any] = {}
    for name, (rennes, tonight, lineup, to_read) in cases.items():
        for answered in (False, True):
            ctx = test_write_brief.main_pass_context(NOW)
            answer = (
                {
                    "titre": "Le sport du jour en bref",
                    "points": [{"ton": "info", "titre": "Calme.", "texte": "Rien de neuf."}] * 3,
                }
                if answered
                else None
            )
            with mock.patch.object(module.local_ai, "answer", return_value=copy.deepcopy(answer)):
                theme = sports_pipeline.build_sports_theme(
                    ctx,
                    copy.deepcopy(rennes),
                    copy.deepcopy(tonight),
                    analysis=copy.deepcopy(lineup),
                    articles=copy.deepcopy(to_read),
                )
            out[f"{name} answered={answered}"] = {
                "theme": theme,
                "origins": dict(ctx.text_origins),
                "cache": {name: {**v, "t": 0} for name, v in ctx.cache.get("textes", {}).items()},
            }
    return json.loads(json.dumps(out, ensure_ascii=False, default=str))


def scenarios(module: Any) -> dict[str, Any]:
    """Run every scenario under a frozen clock and return a JSON-able dict."""
    with mock.patch.object(dates_fr, "paris_today", return_value=NOW.date()):
        bank = {name: run_bank(module, files) for name, files in BANK_FILES.items()}
        series = series_scenarios(module)
        sports = sports_scenarios(module)
    return json.loads(json.dumps({"bank": bank, "series": series, "sports": sports}, ensure_ascii=False))


class TestBriefSections(unittest.TestCase):
    """The `write_brief` sections compared with their golden JSON."""

    @classmethod
    def setUpClass(cls) -> None:
        test_write_brief.WriteBriefHelpersTests.setUpClass.__func__(cls)  # type: ignore[attr-defined]

    @classmethod
    def tearDownClass(cls) -> None:
        test_write_brief.WriteBriefHelpersTests.tearDownClass.__func__(cls)  # type: ignore[attr-defined]

    def test_matches_golden(self) -> None:
        self.assertEqual(scenarios(self.module), json.loads(GOLDEN.read_text(encoding="utf-8")))

    def test_matches_golden_key_order_included(self) -> None:
        written = json.dumps(scenarios(self.module), ensure_ascii=False, indent=1) + "\n"
        self.assertEqual(written, GOLDEN.read_text(encoding="utf-8"))


if __name__ == "__main__":
    if "--update" in sys.argv:
        test_write_brief.WriteBriefHelpersTests.setUpClass.__func__(TestBriefSections)  # type: ignore[attr-defined]
        GOLDEN.write_text(
            json.dumps(scenarios(TestBriefSections.module), ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
    else:
        unittest.main()
