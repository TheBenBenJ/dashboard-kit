#!/usr/bin/env python3
"""The Mac helper apps' folder of collectors/shared/mac_apps.py: the move out of the former `brief-perso`, offline.

python3 -I tests/test_mac_apps.py
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from collectors.shared import mac_apps  # noqa: E402

BATTERIES_APP = "Dashboard batteries.app"
AGENDA_APP = "Dashboard perso.app"
DEX = "battremote.dex"


def make_app(folder: Path, name: str, binary: str = "reader", content: str = "signed") -> Path:
    """A fake app bundle with one binary, its content standing for its signature."""
    executable = folder / name / "Contents" / "MacOS" / binary
    executable.parent.mkdir(parents=True)
    executable.write_text(content)
    return folder / name


class AppsFolderTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        support = Path(scratch.name)
        self.legacy = support / "brief-perso"
        self.folder = support / "Dashboard perso"

    def adopt(self) -> list[str]:
        return mac_apps.adopt_legacy_apps(self.legacy, self.folder)

    def test_folder_is_named_after_the_dashboard(self) -> None:
        self.assertEqual(mac_apps.APPS_FOLDER.name, "Dashboard perso")
        self.assertEqual(mac_apps.LEGACY_APPS_FOLDER.name, "brief-perso")
        self.assertEqual(mac_apps.app_path(BATTERIES_APP), mac_apps.APPS_FOLDER / BATTERIES_APP)

    def test_nothing_to_move_leaves_everything_alone(self) -> None:
        self.assertEqual(self.adopt(), [])
        self.assertFalse(self.folder.exists())

    def test_legacy_contents_are_moved_unchanged_and_the_folder_dropped(self) -> None:
        make_app(self.legacy, AGENDA_APP, "collecte-agenda", "calendars granted")
        make_app(self.legacy, BATTERIES_APP, "collecte-batteries-ble", "bluetooth granted")
        (self.legacy / DEX).write_bytes(b"dex")
        self.assertEqual(sorted(self.adopt()), sorted([DEX, BATTERIES_APP, AGENDA_APP]))
        self.assertFalse(self.legacy.exists())
        moved = self.folder / AGENDA_APP / "Contents" / "MacOS" / "collecte-agenda"
        self.assertEqual(moved.read_text(), "calendars granted")  # moved, not rebuilt: same signature
        self.assertEqual((self.folder / DEX).read_bytes(), b"dex")

    def test_second_pass_has_nothing_left(self) -> None:
        make_app(self.legacy, BATTERIES_APP)
        self.adopt()
        self.assertEqual(self.adopt(), [])
        self.assertTrue((self.folder / BATTERIES_APP).is_dir())

    def test_an_app_already_in_the_new_folder_is_never_overwritten(self) -> None:
        make_app(self.legacy, BATTERIES_APP, content="former")
        make_app(self.folder, BATTERIES_APP, content="current")
        make_app(self.legacy, AGENDA_APP)
        with self.assertLogs(mac_apps.LOGGER, "WARNING"):
            self.assertEqual(self.adopt(), [AGENDA_APP])
        current = self.folder / BATTERIES_APP / "Contents" / "MacOS" / "reader"
        self.assertEqual(current.read_text(), "current")
        self.assertTrue((self.legacy / BATTERIES_APP).is_dir())  # kept where it was, the folder with it

    def test_finder_view_settings_do_not_keep_the_former_folder(self) -> None:
        self.legacy.mkdir()
        self.folder.mkdir()
        (self.legacy / ".DS_Store").write_bytes(b"former view")
        (self.folder / ".DS_Store").write_bytes(b"current view")
        self.assertEqual(self.adopt(), [])
        self.assertFalse(self.legacy.exists())
        self.assertEqual((self.folder / ".DS_Store").read_bytes(), b"current view")

    def test_an_entry_moved_meanwhile_by_another_collector_is_skipped(self) -> None:
        make_app(self.legacy, BATTERIES_APP)
        make_app(self.legacy, AGENDA_APP)
        original_rename = Path.rename

        def racing_rename(entry: Path, target: Path) -> Path:
            if entry.name == BATTERIES_APP:  # the other collector moves it first
                original_rename(entry, target)
                raise FileNotFoundError(entry)
            return original_rename(entry, target)

        with mock.patch.object(Path, "rename", racing_rename):
            moved = self.adopt()
        self.assertEqual(moved, [AGENDA_APP])
        self.assertTrue((self.folder / BATTERIES_APP).is_dir())
        self.assertFalse(self.legacy.exists())


if __name__ == "__main__":
    unittest.main()
