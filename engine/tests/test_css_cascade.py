#!/usr/bin/env python3
"""A phone or container rule of the current design must not be silently overridden by a later rule.

Offline: reads the stylesheets only. A failure names the rule that loses and the one that wins; move the
conditional rule right after its base rule (same file), see `tools/check_css_cascade.py`.

python3 -I tests/test_css_cascade.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_css_cascade as cascade  # noqa: E402


class CssCascadeTests(unittest.TestCase):
    def test_no_conditional_rule_of_the_current_design_is_overridden(self) -> None:
        findings = [cascade.describe(earlier, winner) for earlier, winner in cascade.current_design_findings()]
        self.assertEqual(findings, [], "\n".join(findings))

    def test_a_later_unconditional_rule_is_reported(self) -> None:
        declarations = [
            cascade.Declaration(0, ("@media (max-width: 860px)",), "body.rk .x", "padding", "14px", False, "a.css", 1),
            cascade.Declaration(1, (), "body.rk .x", "padding", "18px", False, "b.css", 9),
        ]
        self.assertEqual(
            cascade.overridden_conditional_declarations(declarations), [(declarations[0], declarations[1])]
        )

    def test_important_survives_a_later_normal_rule(self) -> None:
        declarations = [
            cascade.Declaration(
                0, ("@media (max-width: 860px)",), "body.rk .x", "padding", "14px !important", True, "a.css", 1
            ),
            cascade.Declaration(1, (), "body.rk .x", "padding", "18px", False, "b.css", 9),
        ]
        self.assertEqual(cascade.overridden_conditional_declarations(declarations), [])

    def test_a_rule_placed_after_its_base_is_kept(self) -> None:
        declarations = [
            cascade.Declaration(0, (), "body.rk .x", "padding", "18px", False, "b.css", 1),
            cascade.Declaration(1, ("@media (max-width: 860px)",), "body.rk .x", "padding", "14px", False, "b.css", 9),
        ]
        self.assertEqual(cascade.overridden_conditional_declarations(declarations), [])

    def test_grouped_selectors_and_nested_queries_are_parsed(self) -> None:
        declarations = cascade.read_declarations()
        self.assertTrue(
            any(declaration.context and declaration.selector.startswith("body.rk") for declaration in declarations)
        )
        # a grouped selector list is split into one declaration per selector (`:is(a, b)` stays whole)
        self.assertTrue(all(len(cascade.split_top_level(item.selector, ",")) == 1 for item in declarations))


if __name__ == "__main__":
    unittest.main()
