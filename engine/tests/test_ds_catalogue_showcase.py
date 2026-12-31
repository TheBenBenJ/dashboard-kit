#!/usr/bin/env python3
"""The design-system catalogue calls the components with their current API.

The catalogue (tools/build_ds_catalogue.py, demo in tools/ds_catalogue_assets/showcase.js) once kept calling the
components with their former French options (`rkButton(…, {bleu, icone, desactive})`, positional `rkListRow`, `[value,
label]` segments, `.poser()` on switches): the regenerated catalogue showed empty lists, segments, sheet and rings and a
primary button that was not blue, without any JavaScript error. Offline: reads the sources only.

Checked: every component the demo calls exists, every option object passed to a component listed in CALLS has only
properties of its JSDoc typedef in src/js/core/00-types.js, the arguments that take one object get an object literal,
and every RK_GLYPHS member the demo reads exists.

python3 -I tests/test_ds_catalogue_showcase.py
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOWCASE = ROOT / "tools" / "ds_catalogue_assets" / "showcase.js"
SCRIPTS = ROOT / "src" / "js"
TYPES = SCRIPTS / "core" / "00-types.js"
GLYPHS = SCRIPTS / "core" / "04-ranketta.js"

# component -> (index of its options argument, typedef of that argument)
CALLS: dict[str, tuple[int, str]] = {
    "rkButton": (1, "ButtonOptions"),
    "rkListRow": (0, "ListRowOptions"),
    "rkOpenSheetModal": (0, "SheetOptions"),
    "sportRenderRing": (0, "SportRingOptions"),
    "rkMiniBars": (1, "MiniBarsOptions"),
    "rkMiniRange": (3, "MiniRangeOptions"),
    "rkMiniSwitch": (0, "MiniSwitchOptions"),
    "rkMiniSegments": (3, "MiniSegmentsOptions"),
}
# component -> (index of its list argument, typedef of each item)
ITEM_LISTS: dict[str, tuple[int, str]] = {
    "rkMiniSegments": (0, "SegmentChoice"),
    "rkSheetRows": (1, "SheetRow"),
}
OPENERS = {"(": ")", "[": "]", "{": "}"}
QUOTES = "'\"`"


def typedef_properties(name: str) -> set[str]:
    """The property names of one `@typedef {Object} name` block of 00-types.js."""
    text = TYPES.read_text(encoding="utf-8")
    block = re.search(rf"@typedef \{{Object\}} {name}\b(.*?)\*/", text, re.S)
    if not block:
        raise AssertionError(f"no typedef {name} in {TYPES.name}")
    return set(re.findall(r"@property \{(?:[^{}]|\{[^{}]*\})*\} \[?([A-Za-z_$][\w$]*)", block.group(1)))


def _skip_string(text: str, start: int) -> int:
    """Index just after the string literal opening at `start`."""
    quote = text[start]
    i = start + 1
    while text[i] != quote:
        i += 2 if text[i] == "\\" else 1
    return i + 1


def split_top_level(text: str, start: int, closer: str, separator: str = ",") -> tuple[list[str], int]:
    """The pieces of `text` from `start` up to the matching `closer`, cut at top-level separators."""
    pieces, depth, i, last = [], 0, start, start
    while True:
        char = text[i]
        if char in QUOTES:
            i = _skip_string(text, i)
            continue
        if char in OPENERS:
            depth += 1
        elif char in OPENERS.values():
            if depth == 0 and char == closer:
                pieces.append(text[last:i].strip())
                return [piece for piece in pieces if piece], i
            depth -= 1
        elif char == separator and depth == 0:
            pieces.append(text[last:i].strip())
            last = i + 1
        i += 1


def call_arguments(source: str, name: str) -> list[list[str]]:
    """The argument sources of every call to `name(` in `source`."""
    calls = []
    for match in re.finditer(rf"(?<![\w$.]){name}\(", source):
        arguments, _ = split_top_level(source, match.end(), ")")
        calls.append(arguments)
    return calls


def object_keys(literal: str) -> set[str]:
    """The top-level keys of an object literal source (`{ a: 1, b }`)."""
    entries, _ = split_top_level(literal, 1, "}")
    keys = set()
    for entry in entries:
        head = re.match(r"([A-Za-z_$][\w$]*)\s*(?::|$|\()", entry)
        if head:
            keys.add(head.group(1))
    return keys


def list_items(literal: str) -> list[str]:
    """The top-level items of an array literal source."""
    items, _ = split_top_level(literal, 1, "]")
    return items


class ShowcaseApiTest(unittest.TestCase):
    """The demo builds each component the way the dashboard does."""

    source = SHOWCASE.read_text(encoding="utf-8")

    def test_components_it_calls_exist(self) -> None:
        program = "\n".join(path.read_text(encoding="utf-8") for path in SCRIPTS.rglob("*.js"))
        defined = set(re.findall(r"^(?:async )?(?:function|const|let) (\w+)", program, re.M))
        called = set(re.findall(r"(?<![\w$.])(rk[A-Z]\w*)\(", self.source))
        self.assertIn("rkCardFrame", called)
        self.assertEqual(sorted(called - defined), [])

    def test_option_objects_use_typedef_properties(self) -> None:
        for name, (index, typedef) in CALLS.items():
            allowed = typedef_properties(typedef)
            for arguments in call_arguments(self.source, name):
                if len(arguments) <= index:
                    continue
                options = arguments[index]
                with self.subTest(component=name, options=options[:60]):
                    self.assertFalse(
                        options[0] in QUOTES + "[" or options[0].isdigit(), f"{name} takes an options object"
                    )
                    if options.startswith("{"):
                        self.assertLessEqual(object_keys(options), allowed)

    def test_list_items_are_typedef_objects(self) -> None:
        for name, (index, typedef) in ITEM_LISTS.items():
            allowed = typedef_properties(typedef)
            for arguments in call_arguments(self.source, name):
                if len(arguments) <= index or not arguments[index].startswith("["):
                    continue
                for item in list_items(arguments[index]):
                    with self.subTest(component=name, item=item[:60]):
                        self.assertTrue(item.startswith("{"), f"{name} items are {typedef} objects")
                        self.assertLessEqual(object_keys(item), allowed)

    def test_switches_move_through_set_on(self) -> None:
        self.assertNotIn(".poser(", self.source)

    def test_read_glyphs_exist(self) -> None:
        glyph_source = GLYPHS.read_text(encoding="utf-8")
        table = re.search(r"const RK_GLYPHS = \{(.*?)\n\};", glyph_source, re.S)
        self.assertIsNotNone(table)
        defined = set(re.findall(r"^\s+([A-Za-z_$][\w$]*):", table.group(1), re.M))
        for glyph in set(re.findall(r"RK_GLYPHS\.([A-Za-z_$][\w$]*)", self.source)):
            with self.subTest(glyph=glyph):
                self.assertIn(glyph, defined)


class ParserTest(unittest.TestCase):
    """The small JavaScript reader the checks rely on."""

    def test_nested_arguments_and_strings(self) -> None:
        source = "rkButton('a, b', { primary: true, onClick: () => { f(1, 2); } }, [1, 2]);"
        (arguments,) = call_arguments(source, "rkButton")
        self.assertEqual(len(arguments), 3)
        self.assertEqual(object_keys(arguments[1]), {"primary", "onClick"})

    def test_shorthand_and_method_keys(self) -> None:
        self.assertEqual(object_keys("{ label, value: 1, fill(zone) { return zone; } }"), {"label", "value", "fill"})

    def test_member_calls_are_not_component_calls(self) -> None:
        self.assertEqual(call_arguments("x.rkButton(1); rkButton(2);", "rkButton"), [["2"]])


if __name__ == "__main__":
    unittest.main()
