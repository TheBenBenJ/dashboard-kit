#!/usr/bin/env python3
"""One scale for the text, the corners and the shadows: the sizes live in `00-tokens.css`, a screen picks one of them
and never writes its own.

python3 -I tests/test_one_scale.py
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

TOKENS_CSS = "00-tokens.css"
# Pictures drawn in CSS, kept apart on purpose: the sky of the weather card and the yellow sheets of the notes.
DRAWN = {"01b-weather-card.css", "06l-notes.css"}
WEIGHTS = {"400", "500", "600", "700"}
# This number only goes down: an `!important` hides a rule that should be deleted or placed better.
IMPORTANT_CEILING = 796

COMMENT = re.compile(r"/\*.*?\*/", re.S)
RAW_SIZE = re.compile(r"(?<![\w-])font-size:\s*[\d.]+(?:px|rem)\b[^;]*")
RAW_FONT = re.compile(r"(?<![\w-])font:\s*[^;]*?[\d.]+(?:px|rem)[^;]*")
RAW_CORNER = re.compile(
    r"border(?:-(?:top|bottom)-(?:left|right))?-radius:\s*[^;]*?(?<![\w.-])(?:\d*\.)?\d*[1-9]\d*px[^;]*"
)
SHADOW = re.compile(r"box-shadow:\s*([^;}]+)")
# a font file declares a range (« 300 800 »): it is not a weight given to a text
WEIGHT = re.compile(r"font-weight:\s*(\d+)\s*[;!}]")
# An offset and a blur in pixels painted with a written colour: rings and hairlines have no blur, a glow has a subject.
DROP = re.compile(r"^-?[\d.]+(?:px)? -?[1-9][\d.]*px [1-9][\d.]*px[^,]*?(?:rgba?\(|#)")


def _sources(*skipped: str) -> dict[str, str]:
    paths = page_files("css")
    return {path.name: COMMENT.sub("", path.read_text(encoding="utf-8")) for path in paths if path.name not in skipped}


def _written(pattern: re.Pattern[str], *skipped: str) -> list[str]:
    return [f"{name}: {match.group(0)}" for name, css in _sources(*skipped).items() for match in pattern.finditer(css)]


def drop_shadows(value: str) -> list[str]:
    """The layers of a `box-shadow` that draw a shadow of their own instead of naming one of the scale."""
    layers = re.split(r",(?![^(]*\))", " ".join(value.split()))
    return [layer.strip() for layer in layers if DROP.match(layer.strip())]


class OneScale(unittest.TestCase):
    def test_a_text_size_comes_from_the_scale(self) -> None:
        self.assertEqual(_written(RAW_SIZE, *DRAWN), [])
        self.assertEqual(_written(RAW_FONT, *DRAWN), [])

    def test_a_corner_comes_from_the_scale(self) -> None:
        self.assertEqual(_written(RAW_CORNER), [])

    def test_a_drop_shadow_comes_from_the_scale(self) -> None:
        found = [
            f"{name}: {layer}"
            for name, css in _sources(TOKENS_CSS, *DRAWN).items()
            for value in SHADOW.findall(css)
            for layer in drop_shadows(value)
        ]
        self.assertEqual(found, [])

    def test_the_detector_tells_a_shadow_from_a_ring(self) -> None:
        self.assertEqual(len(drop_shadows("inset 0 0 0 1px #fff, 0 4px 14px rgba(0, 0, 0, 0.2)")), 1)
        self.assertEqual(drop_shadows("0 0 0 3px rgba(0, 0, 0, 0.2), var(--rk-ombre-m)"), [])

    def test_four_weights(self) -> None:
        found = {weight for css in _sources().values() for weight in WEIGHT.findall(css)}
        self.assertEqual(found - WEIGHTS, set())

    def test_every_step_used_is_declared(self) -> None:
        css = "".join(_sources().values())
        used = set(re.findall(r"var\((--(?:fs|r)-[\w-]+|--rk-ombre-(?:s|m|l|haut))\)", css))
        declared = set(re.findall(r"(--[\w-]+):", _sources()[TOKENS_CSS]))
        self.assertGreater(len(used), 15)
        self.assertEqual(used - declared, set())

    def test_important_only_goes_down(self) -> None:
        count = sum(css.count("!important") for css in _sources().values())
        self.assertLessEqual(count, IMPORTANT_CEILING)

    def test_title_and_rows_share_one_left_edge(self) -> None:
        card = _sources()["94-card.css"]
        self.assertIn("padding: 18px var(--rk-card-in) 2px;", card)
        self.assertRegex(card, r"> \.rk-liste:not\(\.rk-lc, \.rk-alim\)[^{]*\{\s*margin-inline: -8px;")


if __name__ == "__main__":
    unittest.main()
