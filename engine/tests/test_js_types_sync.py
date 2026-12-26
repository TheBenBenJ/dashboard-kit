#!/usr/bin/env python3
"""The JSDoc typedefs of `src/js/core/00-types.js` must follow the dataclasses that write the wire JSON.

Offline: reads source files only. Fix a failure with `python3 tools/gen_js_types.py`.

python3 -I tests/test_js_types_sync.py
"""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_js_types as generator  # noqa: E402


class TypesSyncTests(unittest.TestCase):
    """The generated typedefs stay in step with the wire dataclasses."""

    def test_generated_region_is_up_to_date(self) -> None:
        text = generator.TARGET.read_text(encoding="utf-8")
        start = text.index(generator.BEGIN)
        end = text.index(generator.END) + len(generator.END)
        self.assertEqual(text[start:end], generator.generated_region(), "run: python3 tools/gen_js_types.py")

    def test_every_wire_key_of_every_dataclass_is_declared(self) -> None:
        text = generator.TARGET.read_text(encoding="utf-8")
        for shape in generator.read_shapes():
            self.assertIn(f"@typedef {{Object}} {shape.name}\n", text, shape.name)
            for wire in shape.keys:
                self.assertRegex(text, rf"@property \{{[^}}]*\}} \[?{wire.key}\]?[ \n]", f"{shape.name}.{wire.key}")

    def test_every_dataclass_with_to_dict_has_a_typedef(self) -> None:
        names = {shape.name for shape in generator.read_shapes()}
        for relative in generator.MODEL_FILES:
            tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
            for node in tree.body:
                has_to_dict = isinstance(node, ast.ClassDef) and any(
                    isinstance(item, ast.FunctionDef) and item.name == "to_dict" for item in node.body
                )
                if has_to_dict:
                    self.assertIn(node.name, names)

    def test_a_conditional_key_is_optional_and_a_constant_is_a_literal(self) -> None:
        shapes = {shape.name: shape for shape in generator.read_shapes()}
        kpi = {wire.key: wire for wire in shapes["KpiItem"].keys}
        self.assertFalse(kpi["libelle"].optional)
        self.assertTrue(kpi["note"].optional)
        note = {wire.key: wire for wire in shapes["NoteBlock"].keys}
        self.assertEqual(note["type"].literal, '"note"')
        self.assertEqual(kpi["libelle"].attribute, "label")

    def test_the_hand_written_part_is_kept_by_the_generator(self) -> None:
        text = generator.TARGET.read_text(encoding="utf-8")
        self.assertIn("@typedef {Object} Brief", text.split(generator.END)[1])


if __name__ == "__main__":
    unittest.main()
