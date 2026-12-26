#!/usr/bin/env python3
"""Check project import resolution and Python package layer boundaries (chantier 0 / M1B).

The unit tests stub some modules, so a renamed name that another module still imports
(`from build.calendar import JOUR`) can pass every test and break the build. This script also
verifies strict downward layer dependencies (`core/` -> stdlib & `core/`, `build/` -> `core/`,
`collectors/` -> `core/`, `panels/` -> `core/` + `build/`, `api/` -> `core/` + `build/` + `panels/`).

python3 tools/refactor_import_names.py                              # check missing imported names (exit 1 on errors)
python3 tools/refactor_import_names.py --check-layers --layers core # also gate layer boundaries for selected layers
python3 tools/refactor_import_names.py --report-layers              # report all layer violations without failing
"""

from __future__ import annotations

import argparse
import ast
import importlib
import pathlib
import sys
from collections.abc import Sequence

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROJECT_PACKAGES = ("build", "core", "api", "panels")
SKIPPED_PARTS = {".git", ".venv", "node_modules", "__pycache__", "data"}
LAYER_ALLOWED: dict[str, frozenset[str]] = {
    "core": frozenset({"core"}),
    "build": frozenset({"core", "build"}),
    "collectors": frozenset({"core", "collectors"}),
    "panels": frozenset({"core", "build", "panels"}),
    "api": frozenset({"core", "build", "panels", "api"}),
}
INTERNAL_TOP_LEVELS = frozenset(LAYER_ALLOWED) | frozenset(
    {"tools", "server", "build_site", "write_brief", "refresh", "car_bridge"}
)


def _iter_python_files(root: pathlib.Path) -> list[pathlib.Path]:
    """Return sorted project Python files excluding ignored directories."""
    return [path for path in sorted(root.rglob("*.py")) if not (SKIPPED_PARTS & set(path.relative_to(root).parts))]


def _parse_ast(path: pathlib.Path) -> ast.AST | None:
    """Parse Python source into an AST, returning None on syntax errors."""
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return None


def _is_submodule(package: str, name: str) -> bool:
    """Return True if `package.name` can be imported as a submodule."""
    try:
        importlib.import_module(f"{package}.{name}")
    except ImportError:
        return False
    return True


def _check_import_from(rel_path: str, node: ast.ImportFrom) -> list[tuple[str, int, str, str]]:
    """Verify every imported symbol in `from <project module> import ...` resolves."""
    if not node.module or node.level != 0 or node.module.split(".")[0] not in PROJECT_PACKAGES:
        return []
    try:
        module = importlib.import_module(node.module)
    except ImportError:
        return [(rel_path, node.lineno, node.module, "(module)")]
    return [
        (rel_path, node.lineno, node.module, alias.name)
        for alias in node.names
        if alias.name != "*" and not hasattr(module, alias.name) and not _is_submodule(node.module, alias.name)
    ]


def missing_names(root: pathlib.Path = ROOT) -> list[tuple[str, int, str, str]]:
    """Return `(file, line, module, name)` for every project import that does not resolve."""
    missing: list[tuple[str, int, str, str]] = []
    for path in _iter_python_files(root):
        tree = _parse_ast(path)
        if tree is None:
            continue
        rel_path = str(path.relative_to(root))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                missing.extend(_check_import_from(rel_path, node))
    return missing


def _node_layer_violations(
    node: ast.AST, rel: pathlib.Path, source_layer: str, allowed: frozenset[str]
) -> list[tuple[str, int, str, str]]:
    """Extract upward or cross-layer import violations from a single AST import node."""
    pkg_depth = len(rel.parts) - 1
    if isinstance(node, ast.Import):
        return [
            (str(rel), node.lineno, source_layer, alias.name)
            for alias in node.names
            if (top := alias.name.split(".")[0]) in INTERNAL_TOP_LEVELS and top not in allowed
        ]
    if isinstance(node, ast.ImportFrom):
        if node.level > 0:
            if node.level > pkg_depth:
                return [(str(rel), node.lineno, source_layer, "." * node.level + (node.module or ""))]
            return []
        if node.module and (top := node.module.split(".")[0]) in INTERNAL_TOP_LEVELS and top not in allowed:
            return [(str(rel), node.lineno, source_layer, node.module)]
    return []


def _file_layer_violations(path: pathlib.Path, root: pathlib.Path) -> list[tuple[str, int, str, str]]:
    """Return `(file, line, source_layer, target)` for upward or cross-layer imports in one file."""
    rel = path.relative_to(root)
    if len(rel.parts) < 2 or rel.parts[0] not in LAYER_ALLOWED:
        return []
    tree = _parse_ast(path)
    if tree is None:
        return []
    source_layer = rel.parts[0]
    allowed = LAYER_ALLOWED[source_layer]
    violations: list[tuple[str, int, str, str]] = []
    for node in ast.walk(tree):
        violations.extend(_node_layer_violations(node, rel, source_layer, allowed))
    return violations


def layer_violations(root: pathlib.Path = ROOT, layers: Sequence[str] | None = None) -> list[tuple[str, int, str, str]]:
    """Return `(file, line, source_layer, target)` for layer violations in `layers` (all layers when None)."""
    checked = set(layers) if layers is not None else set(LAYER_ALLOWED)
    found: list[tuple[str, int, str, str]] = []
    for path in _iter_python_files(root):
        rel = path.relative_to(root)
        if len(rel.parts) >= 2 and rel.parts[0] in checked:
            found.extend(_file_layer_violations(path, root))
    return found


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for missing-name and layer-boundary verification."""
    parser = argparse.ArgumentParser(description="Check project import names and Python layer boundaries.")
    parser.add_argument(
        "--check-layers",
        action="store_true",
        help="Verify layer boundaries in addition to missing imported names and exit 1 on violations.",
    )
    parser.add_argument(
        "--layers",
        default="",
        help="Comma-separated list of source layers to gate with --check-layers (default: all layers).",
    )
    parser.add_argument(
        "--report-layers",
        action="store_true",
        help="Report all layer violations across core, build, collectors, panels, and api without failing.",
    )
    args = parser.parse_args(argv)
    selected = [item.strip() for item in args.layers.split(",") if item.strip()] if args.layers else []
    unknown = [item for item in selected if item not in LAYER_ALLOWED]
    if unknown:
        parser.error(f"unknown layer(s): {', '.join(unknown)}")
    args.selected_layers = selected
    return args


def _emit_violations(violations: Sequence[tuple[str, int, str, str]]) -> None:
    """Write formatted layer-violation lines to stdout."""
    for file, line, layer, target in violations:
        sys.stdout.write(f"{file}:{line}: layer violation ({layer} -> {target})\n")


def main(argv: Sequence[str] | None = None, *, root: pathlib.Path = ROOT) -> int:
    """Run import resolution checks and optional layer-boundary checks/reports."""
    args = _parse_args(argv)
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    missing = missing_names(root=root)
    for file, line, module, name in missing:
        sys.stdout.write(f"{file}:{line}: {module} has no {name}\n")

    gated_layers: Sequence[str] | None = args.selected_layers or None
    if args.report_layers:
        all_violations = layer_violations(root=root)
        _emit_violations(all_violations)
        gated_violations = [v for v in all_violations if gated_layers is None or v[2] in gated_layers]
    elif args.check_layers:
        gated_violations = layer_violations(root=root, layers=gated_layers)
        _emit_violations(gated_violations)
    else:
        gated_violations = []

    if missing or (args.check_layers and gated_violations):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
