#!/usr/bin/env python3
"""Offline tests of tools/refactor_inventory.py: the measures that rank the readability work, on small known sources.

python3 -I tests/test_refactor_inventory.py
"""

from __future__ import annotations

import ast
import hashlib
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import refactor_inventory as inventory  # noqa: E402


def handler(source: str) -> ast.ExceptHandler:
    """The first `except` handler of a source snippet."""
    tree = ast.parse(textwrap.dedent(source))
    return next(node for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler))


def function(source: str) -> ast.FunctionDef:
    """The first function of a source snippet."""
    return ast.parse(textwrap.dedent(source)).body[0]


class ExceptTests(unittest.TestCase):
    """Broad and silent exception handlers."""

    def test_broad_handlers(self) -> None:
        """`except Exception`, a bare `except` and a tuple holding Exception are broad handlers."""
        self.assertTrue(inventory.is_broad(handler("try:\n    pass\nexcept Exception:\n    pass")))
        self.assertTrue(inventory.is_broad(handler("try:\n    pass\nexcept:\n    pass")))
        self.assertTrue(inventory.is_broad(handler("try:\n    pass\nexcept (OSError, Exception):\n    pass")))
        self.assertFalse(inventory.is_broad(handler("try:\n    pass\nexcept (OSError, ValueError):\n    pass")))

    def test_silent_handlers(self) -> None:
        """A handler that only passes or returns None is silent."""
        self.assertTrue(inventory.silent(handler("try:\n    pass\nexcept OSError:\n    pass")))
        self.assertTrue(inventory.silent(handler("try:\n    pass\nexcept OSError:\n    return None")))
        self.assertFalse(inventory.silent(handler("try:\n    pass\nexcept OSError:\n    log()")))
        self.assertFalse(inventory.silent(handler("try:\n    pass\nexcept OSError:\n    return 0")))


class SignatureTests(unittest.TestCase):
    """Incomplete annotations and French tokens of names."""

    def test_annotations(self) -> None:
        """A signature is incomplete when a parameter or the return lacks an annotation (self aside)."""
        self.assertFalse(inventory.incomplete(function("def f(a: int, *rest: str, **kw: int) -> None: ...")))
        self.assertTrue(inventory.incomplete(function("def f(a: int): ...")))
        self.assertTrue(inventory.incomplete(function("def f(a) -> None: ...")))
        self.assertFalse(inventory.incomplete(function("def f(self, a: int) -> int: ...")))

    def test_french_tokens(self) -> None:
        """French tokens of a name, and accents in a text."""
        self.assertEqual(inventory.french_tokens_of("ecrire_etat"), ["ecrire", "etat"])
        self.assertEqual(inventory.french_tokens_of("read_state"), [])
        self.assertTrue(inventory.has_accent("séance"))
        self.assertFalse(inventory.has_accent("session"))


class MeasureTests(unittest.TestCase):
    """Measures of a known file: long functions, docstrings, unparseable input."""

    def measure(self, source: str) -> inventory.FileStats:
        """Measure `source` written as a file of a temporary repository root."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.py"
            path.write_text(textwrap.dedent(source), encoding="utf-8")
            original = inventory.ROOT
            inventory.ROOT = Path(folder)
            try:
                return inventory.measure(path)
            finally:
                inventory.ROOT = original

    def test_counts_a_known_file(self) -> None:
        stats = self.measure(
            """
            import os
            LIMIT = 42

            def lire_jour(a, b: int) -> dict:
                # un commentaire accentué : séance
                print("x")
                try:
                    return {"nombre": 7 + LIMIT, "autre": 3}
                except Exception:
                    pass
                return os.path.join("a", "b")
            """
        )
        self.assertEqual(stats.functions, 1)
        self.assertEqual(stats.no_docstring, 1)
        self.assertEqual(stats.incomplete_annotations, 1)
        self.assertEqual(stats.prints, 1)
        self.assertEqual(stats.broad_excepts, 1)
        self.assertEqual(stats.silent_excepts, 1)
        self.assertEqual(stats.dict_returns, 1)
        self.assertEqual(stats.os_path_uses, 1)
        self.assertEqual(stats.french_names, ["lire_jour"])
        self.assertEqual(stats.accented_comments, 1)
        self.assertEqual(stats.magic_numbers, 2, "7 and 3 count, the named constant 42 does not")

    def test_long_functions_are_listed(self) -> None:
        body = "\n".join(f"    x{i} = {i}" for i in range(70))
        stats = self.measure(f"def long_one():\n{body}\n")
        self.assertEqual([name for name, _ in stats.long_functions], ["long_one"])

    def test_unparseable_file_is_not_fatal(self) -> None:
        self.assertEqual(self.measure("def broken(:\n").functions, 0)

    def test_to_dict_methods_are_excluded_from_no_docstring(self) -> None:
        stats = self.measure(
            """
            class WireModel:
                def to_dict(self) -> dict[str, int]:
                    return {"x": 1}

                def helper(self) -> int:
                    return 1
            """
        )
        self.assertEqual(stats.no_docstring, 1)


class RenderTests(unittest.TestCase):
    """Layout and values of the rendered report."""

    def test_render_keeps_the_report_layout_and_values(self) -> None:
        stats = inventory.FileStats(
            path="sample.py",
            lines=75,
            functions=2,
            long_functions=[("long_work", 61)],
            no_docstring=1,
            incomplete_annotations=1,
            broad_excepts=1,
            silent_excepts=1,
            prints=1,
            magic_numbers=2,
            french_names=["lire_jour"],
            accented_comments=1,
            accented_docstrings=1,
            globals_used=1,
            os_path_uses=1,
            dict_returns=1,
        )
        with mock.patch.object(inventory, "complexity_ranking", return_value=[("sample.py", "long_work", 13)]):
            report = inventory.render([stats])
        digest = hashlib.sha256(report.encode()).hexdigest()
        self.assertEqual(digest, "85e8d0ec34587cf51a099d985c7a223ed457c8287f7187429e8b7fa5e47f3a9b")


if __name__ == "__main__":
    unittest.main()
