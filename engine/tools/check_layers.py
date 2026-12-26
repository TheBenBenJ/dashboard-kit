#!/usr/bin/env python3
"""Fail when a Python package imports from a layer above it (docs/refactor-py-plan.md, chantier 9).

Layers, from the bottom: `core/` depends on nothing, `build/` and `collectors/` depend on `core/` only, `panels/` on
`core/` and `build/`, `api/` on `core/`, `build/` and `panels/`, `addons/` on all of them; nobody imports `addons/`.
Every `import` statement counts, including the lazy
ones inside functions. Tests, tools and the root entry points are not constrained.

  python3 tools/check_layers.py        exit code 1 and one line per violation when a layer is crossed
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED_DEPENDENCIES: dict[str, frozenset[str]] = {
    "core": frozenset(),
    "build": frozenset({"core"}),
    "collectors": frozenset({"core"}),
    "panels": frozenset({"core", "build"}),
    "api": frozenset({"core", "build", "panels"}),
    "addons": frozenset({"core", "build", "collectors", "panels", "api"}),
}
# Crossings that exist today in files owned by other cleanup batches: (file, imported package). Each entry is debt to
# remove, never a precedent; a new crossing is not added here.
KNOWN_VIOLATIONS: frozenset[tuple[str, str]] = frozenset(
    {
        ("core/addons.py", "addons"),  # finds the modules, names none
        ("collectors/betting.py", "addons"),  # the command of the morning routine, for the module that does it
        ("build/health/workouts.py", "collectors"),
        ("api/write/__init__.py", "collectors"),
    }
)


def imported_top_level_packages(tree: ast.AST) -> list[tuple[int, str]]:
    """(line, top-level package) of every absolute import found anywhere in a syntax tree."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name.split(".")[0]) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.append((node.lineno, node.module.split(".")[0]))
    return found


def violations_in(path: Path, layer: str) -> list[str]:
    """Violation messages for one file of `layer`."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    allowed = ALLOWED_DEPENDENCIES[layer] | {layer}
    messages = []
    for line, package in imported_top_level_packages(tree):
        relative = path.relative_to(ROOT).as_posix()
        if package in ALLOWED_DEPENDENCIES and package not in allowed and (relative, package) not in KNOWN_VIOLATIONS:
            messages.append(f"{path.relative_to(ROOT)}:{line}: layer '{layer}' must not import '{package}'")
    return messages


def check(root: Path = ROOT) -> list[str]:
    """All violations of the layer rules under `root`."""
    messages: list[str] = []
    for layer in ALLOWED_DEPENDENCIES:
        for path in sorted((root / layer).rglob("*.py")):
            messages.extend(violations_in(path, layer))
    return messages


def main() -> int:
    """Print the violations and return the process exit code."""
    messages = check()
    for message in messages:
        sys.stderr.write(message + "\n")
    return 1 if messages else 0


if __name__ == "__main__":
    raise SystemExit(main())
