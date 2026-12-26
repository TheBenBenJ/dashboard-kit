#!/usr/bin/env python3
"""Find CSS declarations of a media or container query that a later rule silently overrides.

  python3 tools/check_css_cascade.py          # current design (`body.rk` selectors); exit 1 on a finding
  python3 tools/check_css_cascade.py --all    # also list the legacy layers (selectors without `body.rk`)

The page concatenates `src/css/core/*.css`, then `src/css/blocks/*.css` with the modules' `addons/*/css/*.css`, each in
alphabetical order (`page_files` of `build/assemble.py`). A phone rule written in `core/07-responsive.css` therefore
loses against a rule with the same selector in `blocks/`: same specificity, later wins. This once left the Reading view
in two 150 px columns on the phone and the Trips screen without its phone layout. Write a phone rule right after its
base rule, in the same file.

Offline: reads the stylesheets only. Only exact selector matches are compared (a different selector of equal
specificity can override too); an `!important` declaration is only overridden by a later `!important` one.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS_DIR = ROOT / "src" / "css"
sys.path.insert(0, str(ROOT))

from build.assemble import page_files  # noqa: E402

CURRENT_DESIGN_PREFIX = "body.rk"
COMMENT = re.compile(r"/\*.*?\*/", re.S)

# Known findings kept on purpose, each with its reason.
ALLOWED = {
    # grouped with `.onglet.plus.actif`, whose phone background is still live
    ("core/07-responsive.css", "body.rk nav.themes .onglet[aria-selected='true']", "background"),
}


@dataclass(frozen=True)
class Declaration:
    """One property set by one selector of a rule, with where it sits in the cascade."""

    order: int
    context: tuple[str, ...]  # enclosing at-rules, outermost first; empty for an unconditional rule
    selector: str
    prop: str
    value: str
    important: bool
    file: str
    line: int


def split_top_level(text: str, separator: str) -> list[str]:
    """Split on a separator that is outside parentheses, brackets and strings."""
    parts: list[str] = []
    depth, quote, start = 0, "", 0
    for index, char in enumerate(text):
        if quote:
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == separator and depth == 0:
            parts.append(text[start:index])
            start = index + 1
    parts.append(text[start:])
    return parts


def matching_brace(text: str, opening: int) -> int:
    """Index just past the brace that closes the one at `opening`."""
    depth, index = 1, opening + 1
    while index < len(text) and depth:
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
        index += 1
    return index


def rule_declarations(body: str) -> list[tuple[str, str, bool]]:
    """The `(property, value, important)` triples of a declaration block."""
    found = []
    for chunk in split_top_level(body, ";"):
        if ":" not in chunk:
            continue
        prop, value = chunk.split(":", 1)
        value = " ".join(value.split())
        found.append((prop.strip().lower(), value, value.endswith("!important")))
    return found


def parse_file(path: Path, first_order: int) -> list[Declaration]:
    """Every declaration of a stylesheet, numbered from `first_order` in source order."""
    raw = path.read_text(encoding="utf-8")
    text = COMMENT.sub(lambda match: re.sub(r"[^\n]", " ", match.group(0)), raw)
    relative = path.relative_to(CSS_DIR if path.is_relative_to(CSS_DIR) else ROOT).as_posix()
    context: list[str] = []
    declarations: list[Declaration] = []
    order, index, start = first_order, 0, 0
    while index < len(text):
        char = text[index]
        if char == "{":
            prelude = text[start:index].strip()
            if prelude.startswith("@"):
                context.append(" ".join(prelude.split()))
                index += 1
                start = index
                continue
            end = matching_brace(text, index)
            line = text.count("\n", 0, index) + 1
            selectors = [" ".join(part.split()) for part in split_top_level(prelude, ",") if part.strip()]
            for prop, value, important in rule_declarations(text[index + 1 : end - 1]):
                for selector in selectors:
                    declarations.append(
                        Declaration(order, tuple(context), selector, prop, value, important, relative, line)
                    )
                order += 1
            index = start = end
            continue
        if char == "}":
            if context:
                context.pop()
            start = index + 1
        elif char == ";" and not context:
            start = index + 1
        index += 1
    return declarations


def read_declarations() -> list[Declaration]:
    """All declarations of the page's stylesheets, in the order the page loads them."""
    declarations: list[Declaration] = []
    for path in page_files(CSS_DIR, ".css"):
        declarations.extend(parse_file(path, len(declarations)))
    return declarations


def overridden_conditional_declarations(declarations: list[Declaration]) -> list[tuple[Declaration, Declaration]]:
    """Pairs (conditional declaration, later unconditional declaration that always beats it)."""
    by_target: dict[tuple[str, str], list[Declaration]] = {}
    for declaration in declarations:
        by_target.setdefault((declaration.selector, declaration.prop), []).append(declaration)
    findings = []
    for group in by_target.values():
        group.sort(key=lambda declaration: declaration.order)
        for position, earlier in enumerate(group):
            if not earlier.context:
                continue
            winner = next(
                (
                    later
                    for later in group[position + 1 :]
                    if not later.context and (later.important or not earlier.important)
                ),
                None,
            )
            if winner:
                findings.append((earlier, winner))
    return findings


def current_design_findings() -> list[tuple[Declaration, Declaration]]:
    """Overridden conditional declarations of the current design, minus the allowed ones."""
    return [
        (earlier, winner)
        for earlier, winner in overridden_conditional_declarations(read_declarations())
        if earlier.selector.startswith(CURRENT_DESIGN_PREFIX)
        and (earlier.file, earlier.selector, earlier.prop) not in ALLOWED
    ]


def describe(earlier: Declaration, winner: Declaration) -> str:
    """One line of the report: the lost declaration, then the rule that wins."""
    return (
        f"src/css/{earlier.file}:{earlier.line} [{' / '.join(earlier.context)}] {earlier.selector} "
        f"{{ {earlier.prop}: {earlier.value} }}  loses to src/css/{winner.file}:{winner.line} "
        f"{{ {winner.prop}: {winner.value} }}"
    )


def main() -> int:
    """Print the findings; exit 1 when the current design has one."""
    if "--all" in sys.argv[1:]:
        for earlier, winner in overridden_conditional_declarations(read_declarations()):
            sys.stdout.write(describe(earlier, winner) + "\n")
        return 0
    findings = current_design_findings()
    for earlier, winner in findings:
        sys.stdout.write(describe(earlier, winner) + "\n")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
