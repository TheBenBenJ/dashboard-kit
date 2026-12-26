#!/usr/bin/env python3
"""A sheet's label/value list is an invisible table, and its commands read apart from its prose.

Else the value runs into the label's side, and a shell command looks like any sentence. `rkSheetTextParts` runs in node.
Offline: reads the sources only.

python3 -I tests/test_sheet_rows_table.py
"""

from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEET_JS = ROOT / "src" / "js" / "blocks" / "03b-modals-treatments-recovery.js"
SHEET_CSS = ROOT / "src" / "css" / "blocks" / "90-overrides.css"


def _commands(text: str) -> list[str]:
    """The commands `rkSheetTextParts` finds in a text, after checking the parts give the text back."""
    source = SHEET_JS.read_text(encoding="utf-8")
    declarations = re.findall(r"^const SHEET_COMMAND\w* = .*?;\n", source, re.S | re.M)
    function = re.search(r"^function rkSheetTextParts\(.*?^}\n", source, re.S | re.M)
    assert function, "no rkSheetTextParts"
    code = "".join(declarations) + function.group(0)
    code += f"console.log(JSON.stringify(rkSheetTextParts({json.dumps(text)})));"
    result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    parts = json.loads(result.stdout)
    assert "".join(part["text"] for part in parts) == text
    return [part["text"] for part in parts if part["code"]]


class SheetCommandTests(unittest.TestCase):
    def test_a_command_stops_where_the_sentence_resumes(self) -> None:
        text = "sudo systemctl disable --now x.timer (jusqu’au prochain) ; tout : mac/deploy.sh server/x.sh --remove"
        self.assertEqual(
            _commands(text), ["sudo systemctl disable --now x.timer", "mac/deploy.sh server/x.sh --remove"]
        )

    def test_a_whole_command_and_a_path_are_code(self) -> None:
        journal = "ssh serveur-admin journalctl -u x -n 30 --no-pager"
        self.assertEqual(_commands(journal), [journal])
        self.assertEqual(_commands("server/game-mode.sh"), ["server/game-mode.sh"])

    def test_parentheses_of_the_sentence_and_of_the_command(self) -> None:
        self.assertEqual(_commands("server/a.sh (mac/b.sh)"), ["server/a.sh", "mac/b.sh"])
        command = "launchctl bootout gui/$(id -u)/com.example.job"
        self.assertEqual(_commands(f"{command} (sur le Mac)"), [command])

    def test_prose_stays_prose(self) -> None:
        for text in ("réseau local seulement : ssh depuis la maison", "git revert sur main, poussé", "3 / 5"):
            self.assertEqual(_commands(text), [], text)


def _is_long(value: str) -> bool:
    """Whether `rkSheetIsLong` treats `value` as a long/command row (left-aligned table mode)."""
    source = SHEET_JS.read_text(encoding="utf-8")
    declarations = re.findall(r"^const SHEET_(?:COMMAND|VALUE_LONG)\w* = .*?;\n", source, re.S | re.M)
    functions = "".join(
        re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M).group(0)  # type: ignore[union-attr]
        for name in ("rkSheetTextParts", "rkSheetIsLong")
    )
    code = "".join(declarations) + functions + f"console.log(JSON.stringify(rkSheetIsLong({json.dumps(value)})));"
    result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return bool(json.loads(result.stdout))


def _css_rule(css: str, selector: str) -> str:
    match = re.search(rf"{re.escape(selector)} \{{(.*?)\}}", css, re.S)
    assert match is not None, f"missing CSS rule: {selector}"
    return match.group(1)


class SheetTableTests(unittest.TestCase):
    def test_short_rows_align_right_and_long_or_command_rows_stack_left(self) -> None:
        css = SHEET_CSS.read_text(encoding="utf-8")
        self.assertIn("justify-content: space-between", _css_rule(css, "body.rk .rk-fiche-dl .rk-f-kv"))
        self.assertIn("text-align: right", _css_rule(css, "body.rk .rk-fiche-dl .rk-f-kv dd"))
        self.assertIn("justify-content: flex-end", _css_rule(css, "body.rk .rk-fiche-dl .rk-f-kv.ouvrable dd"))
        self.assertNotIn("margin-left: auto", _css_rule(css, "body.rk .rk-f-chev"))
        self.assertIn("flex-direction: column", _css_rule(css, "body.rk .rk-fiche-dl .rk-f-kv.rk-f-long"))
        self.assertIn("text-align: left", _css_rule(css, "body.rk .rk-fiche-dl .rk-f-kv.rk-f-long dd"))
        self.assertIn(
            "justify-content: space-between", _css_rule(css, "body.rk .rk-fiche-dl .rk-f-kv.rk-f-long.ouvrable dd")
        )

    def test_long_sentences_multiline_and_commands_stack_without_category_icon(self) -> None:
        for short in ("Whitefields", "Restaurants", "Revolut · Compte Courant", "Enveloppe Alimentation"):
            self.assertFalse(_is_long(short), short)
        for long_val in (
            "Hors budget : rangée dans aucune enveloppe, elle compte en dépassement de la semaine",
            "server/game-mode.sh",
            "ssh serveur-admin journalctl -u x -n 30 --no-pager",
            "ligne 1\nligne 2",
        ):
            self.assertTrue(_is_long(long_val), long_val)
        js = SHEET_JS.read_text(encoding="utf-8")
        self.assertIn("if (rkSheetIsLong(value)) return null;", js)


if __name__ == "__main__":
    unittest.main()
