#!/usr/bin/env python3
"""Freeze the steps of a Home shortcut run (`etapes`): success, failure, exception.

python3 -I tests/test_dto_shortcut_step.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402,F401

from api.home import kit  # noqa: E402


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class ShortcutStepTest(unittest.TestCase):
    """No real shortcut is ever run: `subprocess.run` and the wait are always replaced."""

    def _run(self, outcomes: list[Any], follow_up: str = "") -> dict[str, Any] | None:
        """run_home_shortcut("Allumer") on a fake Mac whose Shortcuts runs give these outcomes."""
        with (
            mock.patch.object(kit.sys, "platform", "darwin"),
            mock.patch.object(kit, "home_shortcuts", return_value=["Allumer", "Éteindre"]),
            mock.patch.object(kit.time, "sleep"),
            mock.patch.object(kit.subprocess, "run", side_effect=outcomes),
        ):
            return kit.run_home_shortcut("Allumer", follow_up, 2.0)

    def test_success_of_two_shortcuts(self) -> None:
        """Both steps are kept, with an empty error."""
        done = subprocess.CompletedProcess([], 0, stdout="", stderr="ignored")
        steps = [{"nom": "Allumer", "ok": True, "erreur": ""}, {"nom": "Éteindre", "ok": True, "erreur": ""}]
        self.assertEqual(_wire(self._run([done, done], "Éteindre")), _wire({"ok": True, "etapes": steps, "delai": 2.0}))

    def test_failure_stops_the_run(self) -> None:
        """A non-zero exit keeps the end of stderr and the second shortcut is not run."""
        failed = subprocess.CompletedProcess([], 1, stdout="", stderr=" refused \n")
        steps = [{"nom": "Allumer", "ok": False, "erreur": "refused"}]
        self.assertEqual(_wire(self._run([failed], "Éteindre")), _wire({"ok": False, "etapes": steps, "delai": 2.0}))

    def test_exception(self) -> None:
        """A run that times out is a failed step named after the exception."""
        steps = [{"nom": "Allumer", "ok": False, "erreur": "TimeoutExpired"}]
        self.assertEqual(
            _wire(self._run([subprocess.TimeoutExpired("shortcuts", 1)])),
            _wire({"ok": False, "etapes": steps, "delai": None}),
        )


if __name__ == "__main__":
    unittest.main()
