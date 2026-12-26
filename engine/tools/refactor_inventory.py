#!/usr/bin/env python3
"""Measure the readability debt of the Dashboard's Python, so that each refactoring batch is checked against numbers.

Writes `docs/refactor-py-inventory.md` (docs/refactor-py-plan.md, chantier 0). The measures are approximate by design:
they rank the work, they do not judge it. Standard library only, plus `ruff` for the complexity figures.

  python3 tools/refactor_inventory.py            rewrite the inventory
  python3 tools/refactor_inventory.py --stdout   print it instead
"""

from __future__ import annotations

import ast
import collections
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "refactor-py-inventory.md"
MAX_FUNCTION_LINES = 60
RUFF_TIMEOUT_SECONDS = 120
COMPLEX_FUNCTIONS_SHOWN = 30
LONG_FUNCTIONS_SHOWN = 40
FILES_BY_DEBT_SHOWN = 30
FRENCH_NAMES_SHOWN = 80
LONG_FUNCTION_DEBT_WEIGHT = 5  # a long function weighs as much as five missing docstrings in the debt ranking
BIG_FILE_LINES = 1000
IGNORED_DIRS = {".git", ".venv", "__pycache__", "node_modules", "data"}
GENERATED = {"brief.html", "brief-publie.html", "brief-publie-allege.html"}
# Numbers that carry no domain meaning on their own.
HARMLESS_NUMBERS = {0, 1, 2, -1}
# French word stems found in identifiers: approximate, extended whenever the vocabulary of docs/decisions.md grows.
FRENCH_TOKENS = set(
    """
    lire ecrire etat jour jours semaine semaines ligne lignes carte cartes cadre bandeau titre blocs
    bloc cases case seance seances sante courbe libre pris nom noms fichier fichiers cle cles valeur
    valeurs bilan releve releves heure heures date mois annee manquant manquants absent absents enrichir
    actualiser charger envoyer ouvrir fermer liste tableau barre anneau onglet fiche lecture programme
    sortie emprunt recuperation traitement traitements ordonnance ordonnances depot depenses depense
    revenu budget courses panier repas poids sommeil pas entrainement muscu course velo natation reprise
    charge fatigue douleur brouillon attente apercu voile pied tete peindre dessiner choix cible vers
    sur sous avec sans pour chez mail mails dossier dossiers boite reception trier ranger regle regles
    ecart montant solde prelevement prelevements voiture maison piece pieces temperature batterie clim
    serrure tele chaine emission match equipe equipes classement
    """.split()
)


@dataclass(slots=True)
class FileStats:
    """The figures the inventory keeps about one Python file."""

    path: str
    lines: int = 0
    functions: int = 0
    long_functions: list[tuple[str, int]] = field(default_factory=list)
    no_docstring: int = 0
    incomplete_annotations: int = 0
    broad_excepts: int = 0
    silent_excepts: int = 0
    prints: int = 0
    magic_numbers: int = 0
    french_names: list[str] = field(default_factory=list)
    accented_comments: int = 0
    accented_docstrings: int = 0
    globals_used: int = 0
    os_path_uses: int = 0
    dict_returns: int = 0


def python_files() -> list[Path]:
    """Tracked-looking Python files of the repository, generated files and virtual environments excluded."""
    found = []
    for path in sorted(ROOT.rglob("*.py")):
        relative = path.relative_to(ROOT)
        if IGNORED_DIRS & set(relative.parts) or path.name in GENERATED:
            continue
        found.append(path)
    return found


def has_accent(text: str) -> bool:
    """Whether the text contains an accented letter."""
    return bool(re.search(r"[àâäçéèêëîïôöùûüÿœ]", text, re.IGNORECASE))


def french_tokens_of(name: str) -> list[str]:
    """The French words found among the `_`-separated words of a name."""
    return [token for token in re.split(r"_+", name.lower()) if token in FRENCH_TOKENS]


def silent(handler: ast.ExceptHandler) -> bool:
    """A handler that swallows the error: only pass, continue, break, or a bare return/None."""
    for statement in handler.body:
        if isinstance(statement, ast.Pass | ast.Continue | ast.Break):
            continue
        if isinstance(statement, ast.Return) and (
            statement.value is None or getattr(statement.value, "value", 0) is None
        ):
            continue
        return False
    return True


def is_broad(handler: ast.ExceptHandler) -> bool:
    """Whether an except clause catches Exception, BaseException or everything."""
    if handler.type is None:
        return True
    names = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any(isinstance(n, ast.Name) and n.id in {"Exception", "BaseException"} for n in names)


def incomplete(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Whether a function lacks an annotation on a parameter or on its return."""
    arguments = function.args
    every = arguments.posonlyargs + arguments.args + arguments.kwonlyargs
    if arguments.vararg:
        every.append(arguments.vararg)
    if arguments.kwarg:
        every.append(arguments.kwarg)
    missing = [a for a in every if a.annotation is None and a.arg not in {"self", "cls"}]
    return bool(missing) or function.returns is None


def is_number(node: ast.AST) -> bool:
    """Whether the node is a numeric literal (booleans excluded)."""
    return isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool)


def is_magic(node: ast.AST) -> bool:
    """Whether the node is a number that deserves a name."""
    return isinstance(node, ast.Constant) and is_number(node) and node.value not in HARMLESS_NUMBERS


def count_function(stats: FileStats, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
    """Add one function to the file's figures."""
    stats.functions += 1
    length = (node.end_lineno or node.lineno) - node.lineno + 1
    if length > MAX_FUNCTION_LINES:
        stats.long_functions.append((node.name, length))
    if ast.get_docstring(node) is None and not node.name.startswith("_") and node.name != "to_dict":
        stats.no_docstring += 1
    stats.incomplete_annotations += incomplete(node)
    if french_tokens_of(node.name):
        stats.french_names.append(node.name)


def is_print(node: ast.AST) -> bool:
    """Whether the node is a call to print()."""
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print"


def is_os_path(node: ast.AST) -> bool:
    """Whether the node is the attribute `os.path`."""
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
        and node.attr == "path"
    )


def count_node(stats: FileStats, node: ast.AST) -> None:
    """Add what one syntax node says about the file's debt."""
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        count_function(stats, node)
    elif isinstance(node, ast.ExceptHandler):
        stats.broad_excepts += is_broad(node)
        stats.silent_excepts += silent(node)
    elif isinstance(node, ast.Global):
        stats.globals_used += 1
    elif isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
        stats.dict_returns += 1
    else:
        stats.prints += is_print(node)
        stats.os_path_uses += is_os_path(node)
        stats.magic_numbers += is_magic(node)


def named_constant_numbers(tree: ast.AST) -> int:
    """Numbers on the right-hand side of an UPPER_CASE assignment: the named constants we want, not debt."""
    count = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) and t.id.isupper() for t in node.targets):
            count += sum(is_magic(child) for child in ast.walk(node.value))
    return count


def count_text(stats: FileStats, source: str, tree: ast.AST) -> None:
    """Count accented comment lines and docstrings."""
    stats.accented_comments = sum(
        1 for line in source.splitlines() if line.strip().startswith("#") and has_accent(line)
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            docstring = ast.get_docstring(node)
            stats.accented_docstrings += bool(docstring and has_accent(docstring))


def measure(path: Path) -> FileStats:
    """The figures of one file (empty past the line count when it does not parse)."""
    source = path.read_text(encoding="utf-8")
    stats = FileStats(path=str(path.relative_to(ROOT)), lines=source.count("\n") + 1)
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return stats
    for node in ast.walk(tree):
        count_node(stats, node)
    stats.magic_numbers = max(stats.magic_numbers - named_constant_numbers(tree), 0)
    count_text(stats, source, tree)
    return stats


def complexity_ranking() -> list[tuple[str, str, int]]:
    """(file, function, McCabe complexity) of the 30 most complex functions, from ruff's C901 at its lowest ceiling."""
    command = [
        "ruff",
        "check",
        "--isolated",
        "--select",
        "C901",
        "--config",
        "lint.mccabe.max-complexity = 0",
        "--output-format",
        "json",
        str(ROOT),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=RUFF_TIMEOUT_SECONDS)
        findings = json.loads(result.stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    ranking = []
    for finding in findings:
        match = re.search(r"`(.+)` is too complex \((\d+) >", finding["message"])
        if match:
            ranking.append((str(Path(finding["filename"]).relative_to(ROOT)), match.group(1), int(match.group(2))))
    return sorted(ranking, key=lambda row: -row[2])[:COMPLEX_FUNCTIONS_SHOWN]


def _total_counts(all_stats: list[FileStats]) -> collections.Counter[str]:
    """Keep the inventory totals in one order so the generated report stays stable across runs."""
    total: collections.Counter[str] = collections.Counter()
    for s in all_stats:
        total["files"] += 1
        total["lines"] += s.lines
        total["functions"] += s.functions
        total["long functions"] += len(s.long_functions)
        total["public functions without docstring"] += s.no_docstring
        total["functions with incomplete annotations"] += s.incomplete_annotations
        total["broad except (Exception, bare)"] += s.broad_excepts
        total["silent except (pass, continue, return None)"] += s.silent_excepts
        total["print() calls"] += s.prints
        total["numbers outside a named constant"] += s.magic_numbers
        total["functions with a French name"] += len(s.french_names)
        total["comment lines with accents"] += s.accented_comments
        total["docstrings with accents"] += s.accented_docstrings
        total["global statements"] += s.globals_used
        total["os.path uses"] += s.os_path_uses
        total["`return {` of a hand-built dict"] += s.dict_returns
        total[f"files over {BIG_FILE_LINES} lines"] += s.lines > BIG_FILE_LINES
    return total


def _append_long_functions(out: list[str], all_stats: list[FileStats]) -> None:
    """Show the longest functions first, since they are the primary refactoring targets."""
    out.extend(
        [
            "",
            f"## Functions over {MAX_FUNCTION_LINES} lines (longest first)",
            "",
            "| Lines | Function | File |",
            "|---:|---|---|",
        ]
    )
    longest = sorted(
        ((count, name, stats.path) for stats in all_stats for name, count in stats.long_functions), reverse=True
    )
    out.extend(f"| {count} | `{name}` | `{path}` |" for count, name, path in longest[:LONG_FUNCTIONS_SHOWN])
    if len(longest) > LONG_FUNCTIONS_SHOWN:
        out.append(f"| … | {len(longest) - LONG_FUNCTIONS_SHOWN} more | |")


def _append_complexity(out: list[str]) -> None:
    """List the most complex functions after the length ranking, to prioritize focused extractions."""
    out.extend(["", "## Most complex functions (McCabe)", "", "| Complexity | Function | File |", "|---:|---|---|"])
    out.extend(f"| {complexity} | `{name}` | `{path}` |" for path, name, complexity in complexity_ranking())


def _append_large_files(out: list[str], all_stats: list[FileStats]) -> None:
    """Call out oversized modules separately from function level debt."""
    out.extend(["", f"## Files over {BIG_FILE_LINES} lines", "", "| Lines | File |", "|---:|---|"])
    out.extend(
        f"| {stats.lines} | `{stats.path}` |"
        for stats in sorted(all_stats, key=lambda item: -item.lines)
        if stats.lines > BIG_FILE_LINES
    )


def _debt_rank(stats: FileStats) -> int:
    """Weight the debt report toward long, undocumented, untyped, broad and localized code."""
    return -(
        len(stats.long_functions) * LONG_FUNCTION_DEBT_WEIGHT
        + stats.broad_excepts
        + stats.prints
        + len(stats.french_names)
        + stats.incomplete_annotations
    )


def _append_debt_table(out: list[str], all_stats: list[FileStats]) -> None:
    """Keep per-file detail compact so the inventory points to the next batch of work."""
    ranked = sorted(all_stats, key=_debt_rank)
    out.extend(
        [
            "",
            "## Files by debt (top 30)",
            "",
            "| File | Lines | Long fn | No docstring | Annotations | Broad except | Silent | print | Magic nb | "
            "FR names | FR comments |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    out.extend(
        f"| `{stats.path}` | {stats.lines} | {len(stats.long_functions)} | {stats.no_docstring} | "
        f"{stats.incomplete_annotations} | {stats.broad_excepts} | {stats.silent_excepts} | {stats.prints} | "
        f"{stats.magic_numbers} | {len(stats.french_names)} | "
        f"{stats.accented_comments + stats.accented_docstrings} |"
        for stats in ranked[:FILES_BY_DEBT_SHOWN]
    )


def _append_french_names(out: list[str], all_stats: list[FileStats]) -> None:
    """Expose a small sample of French identifiers to guide consistent naming passes."""
    names = collections.Counter(name for stats in all_stats for name in stats.french_names)
    out.extend(
        [
            "",
            "## French-looking function names (sample)",
            "",
            ", ".join(f"`{name}`" for name in sorted(names)[:FRENCH_NAMES_SHOWN]),
            "",
        ]
    )


def _append_methodology(out: list[str]) -> None:
    """Document the measurement limits beside the numbers so readers do not mistake estimates for quality scores."""
    out.extend(
        [
            "## How the figures are made",
            "",
            "- Lengths, docstrings, annotations, `except`, `print`, `global`, `os.path` and `return {` come from "
            "the `ast` of every `*.py` file",
            "  (generated pages, virtual environments and `.git` excluded).",
            "- Complexity is ruff's C901 at its lowest ceiling.",
            "- A number is « magic » when it is an int or float other than 0, 1, 2, -1 outside an UPPER_CASE "
            "assignment: an upper bound.",
            "- A name is « French » when one of its `_`-separated words is in the stem list of "
            "`tools/refactor_inventory.py` (extend it with",
            "  the vocabulary of `docs/decisions.md`): a lower bound.",
            "- The ruff ceilings that keep the debt from growing are in `pyproject.toml` (`per-file-ignores`: a "
            "cleaned file leaves the list).",
            "",
        ]
    )


def render(all_stats: list[FileStats]) -> str:
    """Assemble the inventory from focused sections while preserving its generated Markdown layout."""
    total = _total_counts(all_stats)
    out = [
        "# Python readability inventory",
        "",
        "Generated by `python3 tools/refactor_inventory.py` (docs/refactor-py-plan.md, chantier 0). "
        "Approximate figures that rank the",
        "work; rerun after every batch and commit the result. Do not edit by hand.",
        "",
        "## Totals",
        "",
        "| Measure | Count |",
        "|---|---:|",
    ]
    out += [f"| {name} | {count} |" for name, count in total.items()]
    _append_long_functions(out, all_stats)
    _append_complexity(out)
    _append_large_files(out, all_stats)
    _append_debt_table(out, all_stats)
    _append_french_names(out, all_stats)
    _append_methodology(out)
    return "\n".join(out)


def main() -> int:
    """Write the inventory (or print it with --stdout); exit code 0."""
    text = render([measure(path) for path in python_files()])
    if "--stdout" in sys.argv:
        sys.stdout.write(text)
    else:
        OUTPUT.write_text(text, encoding="utf-8")
        sys.stdout.write(f"wrote {OUTPUT.relative_to(ROOT)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
