#!/usr/bin/env python3
"""Freeze the home action tiles and the upcoming payments of write_brief.py.

python3 -I tests/test_dto_home_tiles.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from write_brief_parts import day_data  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402

NOW = datetime.datetime(2026, 11, 24, 9, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


def _context(files: dict[str, Any]) -> RunContext:
    """A context frozen on one day whose data files are these dicts."""
    ctx = RunContext(now=NOW, config={}, cache={}, previous_day={})
    ctx.read_json = lambda name, default=None: files.get(name, default)  # type: ignore[method-assign]
    return ctx


class HomeTilesTest(unittest.TestCase):
    """Tiles and payments stay plain dicts with the same keys, in the same order."""

    def test_one_tile_of_each_kind(self) -> None:
        """An overdraft, a payment, an event and a market move, sorted by priority."""
        quote = {"symbole": "ABC", "var_jour_pct": -30.0, "horodatage": "2026-11-24T10:00"}
        ctx = _context({"web-data.json": {"cours": [quote]}})
        bank = {"alertes": [{"titre": "Découvert proche", "court": "Compte A à 12 €"}]}
        payments = [{"libelle": "URSSAF (T3)", "montant": "900 €", "date": "10 décembre", "dans_jours": 15}]
        events = [{"titre": "Dentiste", "quand": "demain à 9 h", "lieu": "Rennes"}]
        tiles = {tile["theme"] + tile["priorite"]: tile for tile in day_data.build_tiles(ctx, bank, payments, events)}
        self.assertEqual(
            _wire(tiles["financeshaute"]),
            _wire(
                {
                    "theme": "finances",
                    "rubrique": "Banque",
                    "titre": "Découvert proche",
                    "motif": "Bankin' : Compte A à 12 €.",
                    "priorite": "haute",
                }
            ),
        )
        self.assertEqual(
            _wire(tiles["freelancemoyenne"]),
            _wire(
                {
                    "theme": "freelance",
                    "rubrique": "Freelance",
                    "titre": "URSSAF de 900 € le 10 décembre",
                    "motif": "Prélèvement dans 15 jours, d'après le Sheet.",
                    "priorite": "moyenne",
                }
            ),
        )
        self.assertEqual(
            _wire(tiles["a-traitermoyenne"]),
            _wire(
                {
                    "theme": "a-traiter",
                    "rubrique": "Agenda",
                    "titre": "Dentiste",
                    "motif": "Demain à 9 h, Rennes.",
                    "priorite": "moyenne",
                }
            ),
        )
        self.assertEqual(list(tiles)[0], "financeshaute")
        self.assertEqual(
            list(tiles["financesbasse"]), ["theme", "rubrique", "titre", "motif", "priorite", "cle"], "market tile"
        )

    def test_several_overdrafts_and_a_close_payment(self) -> None:
        """The title counts the accounts; a payment due tomorrow is urgent and singular."""
        bank = {"alertes": [{"titre": "Découvert A", "court": "A"}, {"titre": "Découvert B", "court": "B"}]}
        payments = [{"libelle": "TVA", "montant": "10 €", "date": "25 novembre", "dans_jours": 1}]
        events = [{"titre": "Appel", "quand": "aujourd'hui", "lieu": ""}]
        tiles = day_data.build_tiles(_context({}), bank, payments, events)
        self.assertEqual(
            [(tile["titre"], tile["motif"], tile["priorite"]) for tile in tiles],
            [
                ("Découvert proche sur 2 comptes", "Bankin' : A, B.", "haute"),
                ("TVA de 10 € le 25 novembre", "Prélèvement dans 1 jour, d'après le Sheet.", "haute"),
                ("Appel", "Aujourd'hui.", "moyenne"),
            ],
        )

    def test_upcoming_payment(self) -> None:
        """Only the payments of the next two weeks, the amount and the date already worded."""
        entries = [
            {"date": "2026-11-23", "libelle": "Passé", "montant": 1},
            {"date": "2026-11-30", "libelle": "URSSAF", "montant": 900},
            {"date": "2027-03-01", "libelle": "Loin", "montant": 1},
        ]
        payments = day_data.upcoming_payments(_context({}), {"echeances": entries})
        self.assertEqual(
            _wire(payments),
            _wire(
                [
                    {
                        "libelle": "URSSAF",
                        "montant": day_data.format_euros(900),
                        "date": day_data.date_fr(datetime.date(2026, 11, 30)),
                        "dans_jours": 6,
                    }
                ]
            ),
        )


if __name__ == "__main__":
    unittest.main()
