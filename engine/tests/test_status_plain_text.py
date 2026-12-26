"""A state is plain neutral text, never a pill. Offline."""

from __future__ import annotations

import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

PLAIN_CLASSES = "rk-etat|rk-ch-pil|pastille-t|etiquette|rk-badge|compte|tk-col-n|hm-bulle"
PLAIN_TEXT = re.compile(
    rf"\.(?:{PLAIN_CLASSES})(?![\w-])[^\s>+~]*$"
    r"|(?:\.legende span|\.nw-poster > span|\.so-top > span|summary em|\.rk-col-t em|\.sem-jour h3 em)$"
)
PILL = re.compile(
    r"(?:^|;)\s*(?:background(?:-color)?|border|outline|box-shadow)\s*:(?!\s*(?:none|0|transparent))",
)
COLOUR = re.compile(r"(?:^|;)\s*color\s*:\s*([^;]+)")
NEUTRALS = {"var(--rk-texte)", "var(--rk-t2)", "var(--rk-t3)"}


def _rules(path: pathlib.Path) -> list[tuple[str, str]]:
    css = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
    return re.findall(r"([^{}]+)\{([^{}]*)\}", css)


def _targets(selector: str) -> list[str]:
    """The branches of a selector list that end on a plain-text class, `:is(...)` lists opened."""
    flat = re.sub(r":is\(([^()]*)\)", lambda found: ",".join(found.group(1).split(",")), selector)
    return [part.strip() for part in flat.split(",") if "::" not in part and PLAIN_TEXT.search(part.strip())]


class StatusPlainTextTest(unittest.TestCase):
    def test_no_theme_rule_draws_a_pill_around_a_state(self) -> None:
        checked = 0
        for path in page_files("css"):
            for selector, body in _rules(path):
                if not re.search(r"body\.rk|\.hero", selector) or not _targets(selector):
                    continue
                checked += 1
                with self.subTest(file=path.name, selector=" ".join(selector.split())):
                    self.assertNotRegex(body, PILL)
        self.assertGreater(checked, 5)

    def test_a_state_has_no_colour_of_its_own(self) -> None:
        for path in page_files("css"):
            for selector, body in _rules(path):
                if any(".rk-etat" in target for target in _targets(selector)):
                    for colour in COLOUR.findall(body):
                        with self.subTest(file=path.name, selector=" ".join(selector.split())):
                            self.assertIn(colour.strip(), NEUTRALS)

    def test_a_chart_writes_its_values_without_a_box(self) -> None:
        for name in ("00-charts.js", "00b-charts-glass.js"):
            source = (ROOT / "src/js/blocks" / name).read_text(encoding="utf-8")
            for drawing in source.split("class: 'rk-g-pill'")[1:]:
                self.assertNotIn("svg('rect'", drawing[:500])

    def test_plain_information_has_no_label(self) -> None:
        for name in ("core/03-nav.js", "blocks/01a-items-agenda.js"):
            source = (ROOT / "src/js" / name).read_text(encoding="utf-8")
            self.assertIn("'Cette semaine'", source)
            self.assertNotIn("'Info'", source)


if __name__ == "__main__":
    unittest.main()
