#!/usr/bin/env python3
"""Block renderers must return their DOM element unconditionally.

Regression test for commit 2aaf75b, where removing two-line `if (...) rkInfo(...)` calls left
the `if (...)` guard attached to the trailing `return card;` / `return panel;`, causing
renderBleusBlock, sportRenderLigue1Standings, renderLigue1Block (in tile mode) and
cardioDayPanel (without conclusion) to return `undefined` and crash Home page rendering
before the Ranketta theme could mount.

python3 -I tests/test_block_renderer_returns.py
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

BLOCKS_DIR = ROOT / "src" / "js" / "blocks"

TARGET_FUNCTIONS: tuple[tuple[str, str], ...] = (
    ("02-home-sports.js", "renderBleusBlock"),
    ("02-home-sports.js", "sportRenderLigue1Standings"),
    ("02-home-sports.js", "renderLigue1Block"),
    ("03c-cardio-dossier.js", "cardioDayPanel"),
)

FUNC_START_RX = re.compile(r"^function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\(")
CONDITIONAL_RETURN_RX = re.compile(r"^\s*if\s*\([^)]+\)\s*return\b")
UNCONDITIONAL_RETURN_RX = re.compile(r"^\s*return\s+\S")


def _extract_top_level_functions(source: str) -> dict[str, list[str]]:
    """Return a mapping of top-level JS function names to their lines."""
    functions: dict[str, list[str]] = {}
    lines = source.splitlines()
    i = 0
    while i < len(lines):
        match = FUNC_START_RX.match(lines[i])
        if not match:
            i += 1
            continue
        name = match.group(1)
        body = [lines[i]]
        i += 1
        while i < len(lines):
            body.append(lines[i])
            if lines[i] == "}":
                break
            i += 1
        functions[name] = body
        i += 1
    return functions


def _last_code_line(body: list[str]) -> str:
    """Return the last non-empty line before the closing brace of a function body."""
    for line in reversed(body[:-1]):
        stripped = line.strip()
        if stripped:
            return line
    return ""


class BlockRendererReturnsTests(unittest.TestCase):
    def test_fixed_renderers_end_with_unconditional_return(self) -> None:
        for filename, func_name in TARGET_FUNCTIONS:
            source = (BLOCKS_DIR / filename).read_text(encoding="utf-8")
            functions = _extract_top_level_functions(source)
            self.assertIn(func_name, functions, f"{func_name} not found in {filename}")
            last_line = _last_code_line(functions[func_name])
            self.assertRegex(
                last_line,
                UNCONDITIONAL_RETURN_RX,
                f"{filename}:{func_name} must end with an unconditional return, got: {last_line!r}",
            )

    def test_no_render_block_ends_with_conditional_return(self) -> None:
        violations: list[str] = []
        for path in page_files("js"):
            functions = _extract_top_level_functions(path.read_text(encoding="utf-8"))
            for func_name, body in functions.items():
                if not func_name.startswith("render"):
                    continue
                last_line = _last_code_line(body)
                if CONDITIONAL_RETURN_RX.match(last_line):
                    violations.append(f"{path.name}:{func_name}: {last_line.strip()}")
        self.assertEqual(violations, [], "Renderer ends with a conditional return: " + ", ".join(violations))


if __name__ == "__main__":
    unittest.main()
