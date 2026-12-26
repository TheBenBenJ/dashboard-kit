#!/usr/bin/env python3
"""Characterization test of the admin tiles (build/admin/tiles.py): files to tidy and Outlook mails to check.

The routines' state files are made in a temporary folder (HOME and the sorting variables point at it, `xattr` is
replaced): no network, nothing real is read. The behaviour below was frozen before the module's readability refactoring
(its long functions were split) and must not change; the old and the new code were also compared on 3000 random
fixtures.

python3 -I tests/test_admin_tiles.py
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# A synthetic `build.context`: the real one reads untracked data files.
from core.dates_fr import date_fr as _date_fr  # noqa: E402

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.CONFIG = {}
_context.INCIDENTS = []
_context.DAY_DATA = {}
_context.WEB_DATA = {}
_context.date_fr = _date_fr
sys.modules.setdefault("build.context", _context)

from build.admin import tiles  # noqa: E402

CONTEXT = sys.modules["build.context"]
NOW = datetime.datetime.now()


def plain(text: str) -> str:
    """The text with its non-breaking spaces (French typography) as plain spaces."""
    return text.replace("\u00a0", " ")


def hours_ago(hours: float) -> str:
    """ISO timestamp (seconds) of `hours` hours before the frozen NOW."""
    return (NOW - datetime.timedelta(hours=hours)).isoformat(timespec="seconds")


class TileCase(unittest.TestCase):
    """Sandbox shared by the tile tests: fresh files, and the module state saved and restored around each test."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.home = self.base / "home"
        (self.home / "Downloads").mkdir(parents=True)
        patches = [
            mock.patch.object(tiles, "TODO_STATE_FILE", self.base / "a-faire-etat.json"),
            mock.patch.dict(os.environ, {"HOME": str(self.home)}),
            mock.patch.object(subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout="")),
            mock.patch.dict(CONTEXT.CONFIG, {}, clear=True),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        CONTEXT.INCIDENTS.clear()
        for name in ("DASHBOARD_FILE_SORTING", "DASHBOARD_OUTLOOK_SORTING", "DASHBOARD_MAIL_SORTING"):
            os.environ.pop(name, None)

    def saved_state(self) -> dict:
        """The tile state file as the build left it."""
        return json.loads((self.base / "a-faire-etat.json").read_text(encoding="utf-8"))


class HelperTests(unittest.TestCase):
    """Pure helpers of the admin tiles: script-safe JSON, French spacing, file-name flaws, newest copy."""

    def test_a_text_from_someone_else_cannot_close_a_script_tag(self) -> None:
        self.assertEqual(tiles.page_safe_text("a </script> b"), "a ‹/script> b")
        self.assertIsNone(tiles.page_safe_text(None))

    def test_french_spacing_is_applied_in_place_to_the_listed_keys_only(self) -> None:
        tile = {"titre": "x : y", "motif": "il a dit « oui » à 5 %", "fiche": {"groups": [{"action": "a : b"}]}}
        tiles.french_spacing(tile)
        self.assertEqual(tile["titre"], "x : y")
        self.assertEqual(tile["motif"], "il a dit «\u00a0oui\u00a0» à 5\u00a0%")
        self.assertEqual(tile["fiche"]["groups"][0]["action"], "a : b")

    def test_name_flaws(self) -> None:
        self.assertEqual(tiles.tidy_name_flaw("Scan 12.pdf"), "nom donné par le scanner ou le navigateur")
        self.assertEqual(tiles.tidy_name_flaw("IMG_0001.jpg"), "nom donné par l'appareil photo, tiret bas dans le nom")
        self.assertEqual(tiles.tidy_name_flaw("a (2).pdf"), "« (2) » : même nom qu'un autre document")
        self.assertEqual(tiles.tidy_name_flaw("fine name.pdf"), "hors de la convention")
        self.assertEqual(
            tiles.tidy_name_flaw("2026-03 Bank - Releve 02F8EBBC-0002.pdf"),
            "« 02F8EBBC-0002 » passe pour un identifiant : le nom suit la convention, rien à faire",
        )

    def test_the_freshest_copy_wins_and_dirs_are_unique(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            one, two = Path(folder) / "one", Path(folder) / "two"
            one.mkdir(), two.mkdir()
            (one / "s.json").write_text(json.dumps({"maj": "2026-01-01T00:00:00"}), encoding="utf-8")
            (two / "s.json").write_text(json.dumps({"maj": "2026-02-01T00:00:00"}), encoding="utf-8")
            data, when, path = tiles.freshest_copy("s.json", [one, two], "maj")
            self.assertEqual((data["maj"], when.month, path), ("2026-02-01T00:00:00", 2, two / "s.json"))
            self.assertEqual(tiles.freshest_copy("missing.json", [one, two]), (None, None, None))
            with mock.patch.dict(os.environ, {"X_VAR": str(one)}):
                self.assertEqual(tiles.candidate_dirs("X_VAR", one, str(two), None), [one, two])


class TidyTileTests(TileCase):
    """The "files to tidy" tile built from the audit of the cloud folders."""

    def seed(self, date_hours_ago: float = 1) -> None:
        """Lay out cloud folders, an audit dated `date_hours_ago` hours back, a review and the files config."""
        icloud = self.base / "icloud"
        for sub in ("Docs/Sub1", "Docs/Sub2"):
            (icloud / sub).mkdir(parents=True)
        (icloud / "Docs" / "old.pdf").write_bytes(b"x" * 3_000_000)
        os.utime(icloud / "Docs" / "old.pdf", (NOW.timestamp() - 9 * 86400,) * 2)
        sorting = self.base / "sorting"
        sorting.mkdir()
        audit = {
            "date": hours_ago(date_hours_ago),
            "total": 4,
            "vrac": ["iCloud/Docs/a.pdf", "iCloud/Docs/b.pdf"],
            "noms": ["iCloud/Docs/Scan 1.pdf"],
            "a_trier_vieux": ["iCloud/Docs/old.pdf"],
        }
        (sorting / "tidiness-state.json").write_text(json.dumps(audit), encoding="utf-8")
        review = {"files": {"icloud|Docs/a.pdf|10": {"decision": "archiver", "time": 1, "reason": "ancien <b>"}}}
        (sorting / "review.json").write_text(json.dumps(review), encoding="utf-8")
        CONTEXT.CONFIG["papiers"] = {"racine": str(icloud), "extensions": ["pdf"], "dossiers_exclus": []}
        os.environ["DASHBOARD_FILE_SORTING"] = str(sorting)

    def test_no_audit_gives_no_tile(self) -> None:
        self.assertIsNone(tiles.tidy_tile())

    def test_the_tile_and_its_sheet(self) -> None:
        """The tidy tile counts the files to sort, loose and badly named, and its sheet groups them by folder."""
        self.seed()
        tile = tiles.tidy_tile()
        self.assertEqual(tile["titre"], "4 fichiers à ranger")
        self.assertEqual(
            plain(tile["motif"]), "iCloud · 2 en vrac dans 1 dossier · 1 mal nommé · 1 dans « 00 À trier »"
        )
        self.assertEqual((tile["theme"], tile["priorite"], tile["ico"]), ("papiers", "basse", "papiers"))
        groups = tile["fiche"]["groups"]
        self.assertEqual([g["count"] for g in groups], [2, 1, 1])
        self.assertNotIn(" · 2", groups[0]["title"])
        folder = groups[0]["folders"][0]
        self.assertEqual(folder["label"], "iCloud Drive › Docs")
        self.assertEqual(
            plain(folder["info"]), "À côté de 2 sous-dossiers : Sub1, Sub2 · le tri propose d'en archiver 1"
        )
        self.assertEqual([f["name"] for f in folder["files"]], ["a.pdf", "b.pdf"])
        self.assertEqual(folder["files"][0]["decision"], "archiver")
        self.assertEqual(folder["files"][0]["reason"], "ancien ‹b>")
        self.assertEqual(folder["files"][0]["open"], "/documents/Docs/a.pdf")
        self.assertIn("files_app", folder)
        self.assertIn("proposals", groups[0])
        self.assertEqual(groups[1]["files"][0]["why"], "nom donné par le scanner ou le navigateur")
        self.assertRegex(groups[2]["files"][0]["meta"], r"^3,0\u00a0Mo · depuis le ")
        self.assertEqual(CONTEXT.INCIDENTS, [])

    def test_the_listed_subfolders_are_remembered(self) -> None:
        self.seed()
        tiles.tidy_tile()
        self.assertEqual(self.saved_state()["subfolders"]["iCloud/Docs"][1], ["Sub1", "Sub2"])

    def test_a_stale_audit_is_dated_and_reported(self) -> None:
        self.seed(date_hours_ago=30)
        tile = tiles.tidy_tile()
        self.assertTrue(plain(tile["motif"]).startswith("Au relevé du "))
        self.assertTrue(tile["fiche"]["dated"].startswith("État du relevé du "))
        self.assertEqual([theme for theme, _ in CONTEXT.INCIDENTS], ["papiers"])


class OutlookTileTests(TileCase):
    """The Outlook tile built from the state of the mail check: mails to check, expired session, failures."""

    def seed(self, failure: str = "", to_check: int = 3) -> None:
        """Write the Outlook sorting state (failure, mails to check), the waiting list and the activity log."""
        folder = self.base / "outlook"
        folder.mkdir()
        os.environ["DASHBOARD_OUTLOOK_SORTING"] = str(folder)
        (folder / "outlook-state.json").write_text(
            json.dumps({"maj": hours_ago(0.5), "a_verifier": to_check, "echec": failure}), encoding="utf-8"
        )
        (folder / "activity-waiting.json").write_text(
            json.dumps(["INBOX:10:spam", "Junk:11:legitime"]), encoding="utf-8"
        )
        events = [
            {
                "action": "à vérifier",
                "from": "Boîte de réception Outlook",
                "detail": "pub@x.fr : jugé spam (sûr à 77 %)",
                "object": "Promo <script>",
                "time": hours_ago(5),
                "run": "r1",
            },
            {
                "action": "à vérifier",
                "from": "Courrier indésirable",
                "detail": "ami@y.fr : jugé légitime (sûr à 91 %)",
                "object": "Salut",
                "time": hours_ago(4),
                "run": "r1",
            },
            {"action": "passage terminé", "time": hours_ago(0.5)},
        ]
        (folder / "activity.jsonl").write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")

    def test_no_state_gives_no_tile(self) -> None:
        self.assertEqual(tiles.outlook_tiles(), [])

    def test_the_mails_to_check_with_their_sheet(self) -> None:
        """The Outlook tile counts the mails to check, and its sheet groups them by box with their verdict."""
        self.seed()
        (tile,) = tiles.outlook_tiles()
        self.assertEqual(tile["titre"], "3 mails Outlook à vérifier")
        self.assertEqual(plain(tile["motif"]), "1 dans le courrier indésirable, 1 dans la boîte de réception")
        groups = tile["fiche"]["groups"]
        self.assertEqual(
            [(g["title"], g["count"]) for g in groups],
            [("Courrier indésirable · jugés légitimes", 1), ("Boîte de réception · jugés spam", 1)],
        )
        spam = groups[1]["mails"][0]
        self.assertEqual((spam["subject"], spam["sender"], spam["verdict"]), ("Promo ‹script>", "pub@x.fr", "spam"))
        self.assertEqual(spam["confidence"], 0.77)
        self.assertEqual((spam["key"], groups[0]["mails"][0]["key"]), ("INBOX:10", "Junk:11"))
        self.assertEqual(tiles.outlook_state_folder(), self.base / "outlook")
        self.assertEqual(groups[0]["link"], "https://outlook.live.com/mail/0/junkemail")
        self.assertEqual(
            plain(tile["fiche"]["more"]),
            "Et 1 mail que le journal du tri ne détaille pas : "
            "ouvre le courrier indésirable et la boîte de réception d'Outlook.",
        )
        self.assertEqual(sorted(self.saved_state()["outlook"]), ["INBOX:10", "Junk:11"])

    def test_the_binding_is_stable_across_passes(self) -> None:
        self.seed()
        first = tiles.outlook_tiles()
        self.assertEqual(tiles.outlook_tiles(), first)

    def test_an_expired_session_asks_for_a_reconnection(self) -> None:
        self.seed(failure="Session Outlook expirée", to_check=0)
        (tile,) = tiles.outlook_tiles()
        self.assertEqual(tile["titre"], "Reconnecter le compte Outlook")
        self.assertEqual(tile["priorite"], "moyenne")
        self.assertEqual(tile["fiche"], {"kind": "reconnexion", "cle": "outlook"})

    def test_another_failure_goes_to_the_incidents(self) -> None:
        self.seed(failure="boum", to_check=0)
        self.assertEqual(tiles.outlook_tiles(), [])
        self.assertEqual(CONTEXT.INCIDENTS, [("a-traiter", "Tri Outlook en échec : boum")])


if __name__ == "__main__":
    unittest.main()
