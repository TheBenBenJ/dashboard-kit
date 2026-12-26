#!/usr/bin/env python3
"""Offline tests of tools/dev_data.py and of the development fixtures it installs (fixtures/stores/).

A worktree without production data gets these fixtures: each production store must have one, valid, dated on the
anchor day, and installing them must date them today without overwriting data already there.
"""

from __future__ import annotations

import datetime
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT, ROOT / "tools"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import dev_data  # noqa: E402

from core.paths import LEGACY_STORE_FILES  # noqa: E402

TODAY = datetime.date(2026, 12, 18)
DAYS_FROM_ANCHOR = 24  # 2026-11-24 → 2026-12-18
ANCHOR_EPOCH = 1795505400  # 2026-11-24 08:30 Europe/Paris
STORE_LITERAL = re.compile(r'store_path\(\s*"([^"]+)"')
SKIPPED_FOLDERS = {"tests", "fixtures", "data", ".git", ".venv", "node_modules"}


def stores_named_in_code() -> set[str]:
    """Every store a module names as `store_path("…")`: a new store is often not in LEGACY_STORE_FILES."""
    names: set[str] = set()
    for path in ROOT.rglob("*.py"):
        if SKIPPED_FOLDERS.isdisjoint(path.relative_to(ROOT).parts):
            names.update(STORE_LITERAL.findall(path.read_text(encoding="utf-8")))
    return names


class ShiftTests(unittest.TestCase):
    """Moving dates and timestamps by a number of days."""

    def test_dates_and_date_times_move_and_keep_their_time_and_offset(self) -> None:
        self.assertEqual(dev_data.shift_text("2026-11-24", DAYS_FROM_ANCHOR), "2026-12-18")
        self.assertEqual(dev_data.shift_text("2026-11-24T07:45", 7), "2026-12-01T07:45")
        self.assertEqual(dev_data.shift_text("2026-11-30T21:05:00+01:00", 2), "2026-12-02T21:05:00+01:00")
        self.assertEqual(dev_data.shift_text("2026-11-24T08:30:00Z", -1), "2026-11-23T08:30:00Z")

    def test_other_texts_stay_as_they_are(self) -> None:
        for text in ("Rennes / Lyon", "2026-11", "2026-13-45", "le 2026-11-24", "2026-11-24 DGFiP", "21:00"):
            self.assertEqual(dev_data.shift_text(text, 3), text)

    def test_nested_values_keys_and_epochs_move_but_not_amounts(self) -> None:
        value = {
            "2026-11-24": [{"date": "2026-11-23", "montant": -64.5, "km": 48210, "ok": True}],
            "epoch": ANCHOR_EPOCH,
            "opened": float(ANCHOR_EPOCH),
        }
        self.assertEqual(
            dev_data.shift_value(value, 1),
            {
                "2026-11-25": [{"date": "2026-11-24", "montant": -64.5, "km": 48210, "ok": True}],
                "epoch": ANCHOR_EPOCH + 86400,
                "opened": float(ANCHOR_EPOCH + 86400),
            },
        )


class FixtureSetTests(unittest.TestCase):
    """The fixtures themselves: one per production store, valid, written on the anchor day."""

    def test_every_production_store_has_a_fixture_and_nothing_else(self) -> None:
        names = {path.name for path in dev_data.FIXTURES_DIR.iterdir()}
        stores = set(LEGACY_STORE_FILES) | stores_named_in_code()
        self.assertEqual(sorted(stores - names), [], "store without a fixture (add it to fixtures/stores/)")
        self.assertEqual(sorted(names - stores), [], "fixture of no known store")

    def test_the_code_scan_finds_stores_outside_the_legacy_list(self) -> None:
        self.assertIn("google-calendar-colors.json", stores_named_in_code())

    def test_every_json_fixture_parses(self) -> None:
        for path in sorted(dev_data.FIXTURES_DIR.glob("*.json")):
            with self.subTest(path.name):
                json.loads(path.read_text(encoding="utf-8"))

    def test_the_day_is_written_on_the_anchor_day(self) -> None:
        day = json.loads((dev_data.FIXTURES_DIR / "jour.json").read_text(encoding="utf-8"))
        self.assertEqual(day["date"], dev_data.ANCHOR_DATE.isoformat())


class InstallTests(unittest.TestCase):
    """Installing the fixtures into a data folder."""

    def test_install_dates_every_store_today_and_creates_the_data_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "data"
            written = dev_data.install(target, TODAY)
            self.assertEqual(len(written), len(list(dev_data.FIXTURES_DIR.iterdir())))
            self.assertTrue(all((target / name).is_dir() for name in dev_data.DATA_SUBDIRS))
            day = json.loads((target / "stores" / "jour.json").read_text(encoding="utf-8"))
            self.assertEqual(day["date"], TODAY.isoformat())
            problems = json.loads((target / "stores" / "problems.json").read_text(encoding="utf-8"))
            self.assertEqual(problems["epoch"], ANCHOR_EPOCH - 300 + DAYS_FROM_ANCHOR * 86400)
            dossier = (target / "stores" / "sante-dossier.md").read_text(encoding="utf-8")
            self.assertEqual(dossier, (dev_data.FIXTURES_DIR / "sante-dossier.md").read_text(encoding="utf-8"))

    def test_install_refuses_existing_stores_unless_forced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / "stores").mkdir()
            (target / "stores" / "jour.json").write_text('{"date": "real"}', encoding="utf-8")
            with self.assertRaises(dev_data.StoresPresentError):
                dev_data.install(target, TODAY)
            self.assertEqual((target / "stores" / "jour.json").read_text(encoding="utf-8"), '{"date": "real"}')
            dev_data.install(target, TODAY, force=True)
            day = json.loads((target / "stores" / "jour.json").read_text(encoding="utf-8"))
            self.assertEqual(day["date"], TODAY.isoformat())

    def test_main_returns_one_when_stores_are_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertLogs("dev_data", level="INFO"):
                self.assertEqual(dev_data.main(["--data", tmp, "--today", TODAY.isoformat()]), 0)
            with self.assertLogs("dev_data", level="ERROR"):
                self.assertEqual(dev_data.main(["--data", tmp, "--today", TODAY.isoformat()]), 1)


class EditLoopTests(unittest.TestCase):
    """Changing the data: reinstall some stores, see what changed, save edits back into the fixtures."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name) / "data"
        self.source = Path(folder.name) / "fixtures"
        self.source.mkdir()
        (self.source / "jour.json").write_text('{\n "date": "2026-11-24",\n "titre": "Jour"\n}\n', encoding="utf-8")
        (self.source / "notes.md").write_text("# Notes\n", encoding="utf-8")
        dev_data.install(self.target, TODAY, source=self.source)

    def day(self) -> dict:
        return json.loads((self.target / "stores" / "jour.json").read_text(encoding="utf-8"))

    def test_install_remembers_its_day_and_nothing_changed_yet(self) -> None:
        self.assertEqual(dev_data.installed_day(self.target), TODAY)
        self.assertEqual(dev_data.changed_stores(self.target, self.source), {})

    def test_status_names_edited_and_missing_stores(self) -> None:
        (self.target / "stores" / "jour.json").write_text('{"date": "2026-12-18", "titre": "Autre"}', encoding="utf-8")
        (self.target / "stores" / "notes.md").unlink()
        self.assertEqual(
            dev_data.changed_stores(self.target, self.source), {"jour.json": "modifié", "notes.md": "absent"}
        )

    def test_a_store_rewritten_in_another_layout_is_not_a_change(self) -> None:
        (self.target / "stores" / "jour.json").write_text('{"date":"2026-12-18","titre":"Jour"}', encoding="utf-8")
        self.assertEqual(dev_data.changed_stores(self.target, self.source), {})

    def test_save_moves_dates_back_to_the_anchor_day(self) -> None:
        (self.target / "stores" / "jour.json").write_text('{"date": "2026-12-19", "titre": "Édité"}', encoding="utf-8")
        dev_data.save(self.target, ["jour.json"], source=self.source)
        self.assertEqual(
            (self.source / "jour.json").read_text(encoding="utf-8"), '{\n "date": "2026-11-25",\n "titre": "Édité"\n}\n'
        )

    def test_install_then_save_without_edit_leaves_the_fixture_byte_for_byte(self) -> None:
        before = (self.source / "jour.json").read_bytes()
        dev_data.save(self.target, ["jour.json", "notes.md"], source=self.source)
        self.assertEqual((self.source / "jour.json").read_bytes(), before)
        self.assertEqual((self.source / "notes.md").read_text(encoding="utf-8"), "# Notes\n")

    def test_only_reinstalls_the_named_store_on_the_install_day(self) -> None:
        (self.target / "stores" / "jour.json").write_text('{"date": "x"}', encoding="utf-8")
        (self.target / "stores" / "notes.md").write_text("edited", encoding="utf-8")
        dev_data.install(self.target, TODAY + datetime.timedelta(days=5), names=["jour.json"], source=self.source)
        self.assertEqual(self.day()["date"], TODAY.isoformat())
        self.assertEqual((self.target / "stores" / "notes.md").read_text(encoding="utf-8"), "edited")

    def test_unknown_store_and_foreign_data_are_refused(self) -> None:
        with self.assertRaises(dev_data.DevDataError):
            dev_data.install(self.target, TODAY, names=["inconnu.json"], source=self.source)
        (self.target / dev_data.INSTALL_MARKER).unlink()
        with self.assertRaises(dev_data.DevDataError):
            dev_data.save(self.target, ["jour.json"], source=self.source)

    def test_every_real_fixture_survives_an_install_and_save_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "fixtures"
            copy.mkdir()
            for path in dev_data.FIXTURES_DIR.iterdir():
                (copy / path.name).write_bytes(path.read_bytes())
            dev_data.install(Path(tmp) / "data", TODAY, source=copy)
            dev_data.save(Path(tmp) / "data", dev_data.fixture_names(copy), source=copy)
            for path in sorted(dev_data.FIXTURES_DIR.iterdir()):
                with self.subTest(path.name):
                    self.assertEqual((copy / path.name).read_bytes(), path.read_bytes())


if __name__ == "__main__":
    unittest.main()
