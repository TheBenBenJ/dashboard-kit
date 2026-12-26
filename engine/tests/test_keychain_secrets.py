#!/usr/bin/env python3
"""Characterization test of the secrets store (core/keychain_secrets.py).

Secrets live in the macOS Keychain, or in one mode-600 file per secret on the Linux server. The tests drive both
back-ends without touching the real Keychain or the real secrets folder (a temporary folder, `subprocess.run` replaced),
then the command line (`etat`, `set gmail`, `set google`). The behaviour below was frozen before the module's
readability refactoring and must not change (only the Python names may).

python3 -I tests/test_keychain_secrets.py
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import keychain_secrets as ks  # noqa: E402


class FileBackendTests(unittest.TestCase):
    """The Linux server: one file per secret in a private folder."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        for patch in (
            mock.patch.object(ks, "IS_MAC", False),
            mock.patch.object(ks, "SECRETS_DIR", os.path.join(self.folder, "secrets")),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_written_secret_is_read_back_and_the_file_is_private(self) -> None:
        ks.write_secret("gmail", '{"adresse": "a"}')
        path = Path(ks.SECRETS_DIR) / "gmail"
        self.assertEqual(ks.read_secret("gmail"), '{"adresse": "a"}')
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(Path(ks.SECRETS_DIR).stat().st_mode), 0o700)

    def test_rewriting_replaces_the_file_in_one_step(self) -> None:
        ks.write_secret("strava_jeton", "old")
        ks.write_secret("strava_jeton", "new")
        self.assertEqual(ks.read_secret("strava_jeton"), "new")
        self.assertEqual(sorted(os.listdir(ks.SECRETS_DIR)), ["strava_jeton"])

    def test_the_value_is_stripped_and_an_empty_file_reads_as_none(self) -> None:
        ks.write_secret("a", "  value \n")
        ks.write_secret("b", "  \n")
        self.assertEqual(ks.read_secret("a"), "value")
        self.assertIsNone(ks.read_secret("b"))

    def test_a_missing_secret_reads_as_none(self) -> None:
        self.assertIsNone(ks.read_secret("nothing"))
        self.assertIsNone(ks.read_json_secret("nothing"))

    def test_json_secrets_are_decoded_and_damaged_ones_give_none(self) -> None:
        ks.write_secret("good", json.dumps({"k": 1}))
        ks.write_secret("bad", "{not-valid-secret-json")
        self.assertEqual(ks.read_json_secret("good"), {"k": 1})
        with self.assertLogs("core.keychain_secrets", level="WARNING") as logs:
            self.assertIsNone(ks.read_json_secret("bad"))
        self.assertFalse(any("not-valid-secret-json" in msg for msg in logs.output))

    def test_unreadable_secret_file_warns_and_returns_none(self) -> None:
        secret_dir = Path(ks.SECRETS_DIR) / "dir_secret"
        secret_dir.mkdir(parents=True, exist_ok=True)
        with self.assertLogs("core.keychain_secrets", level="WARNING"):
            self.assertIsNone(ks.read_secret("dir_secret"))


class KeychainBackendTests(unittest.TestCase):
    """The Mac: the `security` command, replaced here."""

    def setUp(self) -> None:
        patch = mock.patch.object(ks, "IS_MAC", True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_reading_asks_the_keychain_and_strips_the_answer(self) -> None:
        done = subprocess.CompletedProcess([], 0, stdout="secret\n", stderr="")
        with mock.patch.object(ks.subprocess, "run", return_value=done) as run:
            self.assertEqual(ks.read_secret("gmail"), "secret")
        run.assert_called_once_with(
            ["security", "find-generic-password", "-s", "dashboard", "-a", "gmail", "-w"],
            capture_output=True,
            text=True,
        )

    def test_a_failing_lookup_reads_as_none(self) -> None:
        done = subprocess.CompletedProcess([], 44, stdout="", stderr="not found")
        with mock.patch.object(ks.subprocess, "run", return_value=done):
            self.assertIsNone(ks.read_secret("gmail"))

    def test_writing_updates_the_keychain_entry(self) -> None:
        with mock.patch.object(ks.subprocess, "run") as run:
            ks.write_secret("gmail", "value")
        run.assert_called_once_with(
            ["security", "add-generic-password", "-U", "-s", "dashboard", "-a", "gmail", "-w", "value"],
            check=True,
            capture_output=True,
        )


class CommandLineTests(unittest.TestCase):
    """The secrets command line: status, help, Gmail and Google service-account settings."""

    def run_main(self, *args: str) -> str:
        """Run the secrets command line with `args` and return what it printed."""
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["keychain_secrets.py", *args]), contextlib.redirect_stdout(out):
            ks.main()
        return out.getvalue()

    def test_the_status_command_names_what_is_configured_without_values(self) -> None:
        stored = {"gmail": "x", "google": "y"}
        with mock.patch.object(ks, "read_secret", lambda key: stored.get(key)):
            text = self.run_main("etat")
        lines = text.splitlines()
        self.assertEqual(
            lines,
            [
                "gmail: configuré",
                "strava_app: absent",
                "strava_jeton: absent",
                "google: configuré",
                "keep_notes: absent",
                "google_oauth_app: absent",
                "google_taches_jeton: absent",
            ],
        )

    def test_no_command_prints_the_help(self) -> None:
        self.assertIn("python3 ", self.run_main())

    def test_set_gmail_stores_the_address_and_the_application_password_without_spaces(self) -> None:
        saved = {}
        with (
            mock.patch.object(ks, "write_secret", lambda key, value: saved.update({key: value})),
            mock.patch("builtins.input", return_value="  me@example.org "),
            mock.patch.object(ks.getpass, "getpass", return_value="abcd efgh ijkl mnop"),
        ):
            text = self.run_main("set", "gmail")
        self.assertEqual(json.loads(saved["gmail"]), {"adresse": "me@example.org", "mot_de_passe": "abcdefghijklmnop"})
        self.assertEqual(text, "gmail enregistré dans le trousseau.\n")

    def test_set_google_keeps_only_the_service_account_fields(self) -> None:
        key = {
            "type": "service_account",
            "client_email": "bot@example.org",
            "private_key": "PK",
            "token_uri": "https://t",
            "project_id": "dropped",
        }
        saved = {}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "key.json"
            path.write_text(json.dumps(key), encoding="utf-8")
            with mock.patch.object(ks, "write_secret", lambda name, value: saved.update({name: value})):
                text = self.run_main("set", "google", str(path))
        self.assertEqual(
            json.loads(saved["google"]),
            {"client_email": "bot@example.org", "private_key": "PK", "token_uri": "https://t"},
        )
        self.assertIn("Partage le Sheet en lecture seule avec : bot@example.org", text)

    def test_set_google_refuses_a_file_that_is_not_a_service_account_key(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "key.json"
            path.write_text(json.dumps({"type": "authorized_user"}), encoding="utf-8")
            with mock.patch.object(ks, "write_secret") as write, self.assertRaises(SystemExit) as caught:
                self.run_main("set", "google", str(path))
        write.assert_not_called()
        self.assertIn("service_account", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
