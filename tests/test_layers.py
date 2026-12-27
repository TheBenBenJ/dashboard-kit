"""The order of docs/architecture.md: a provider knows the contract and the shared doors, never the core."""

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYERS = (
    {"shapes", "contract", "wording", "naming", "bookings", "mail_text", "sport", "treatment", "loan"},
    {
        "capabilities",
        "brands",
        "store",
        "http",
        "recurrence",
        "ics",
        "mailbox",
        "desktop",
        "schedule",
        "journal",
        "abilities",
        "records",
        "pdf_text",
    },
    {
        "filing",
        "attachments",
        "feeds",
        "forecast",
        "ofx",
        "files",
        "google",
        "notes",
        "home",
        "homeassistant",
        "papers",
    },
    {"registry", "oauth", "merge", "question", "choosing", "shelf"},
    {"connections", "auth", "inbox", "chores", "intake"},
    {"collector", "routines", "detection", "engine_sources", "passes", "needs"},
    {"installed", "parts"},
    {"runner", "worker", "giving"},
    {"dashboard", "engine"},
    {"page", "relay", "moving", "gateway"},
    {"server", "command"},
)
DOORS = {
    "http",
    "ics",
    "mailbox",
    "filing",
    "attachments",
    "desktop",
    "feeds",
    "forecast",
    "ofx",
    "files",
    "google",
    "notes",
    "home",
    "homeassistant",
}
CHORES_USE = {"chores", "choosing", "naming", "bookings", "contract", "shapes", "wording"}
OPEN_TO_PROVIDERS = {"contract", "naming", "mail_text", "shapes", "wording", "sport", "treatment", *DOORS}


def imported(path: Path) -> set[str]:
    """The modules of `kit` a file imports."""
    nodes = ast.walk(ast.parse(path.read_text(encoding="utf-8")))
    names = [node.module for node in nodes if isinstance(node, ast.ImportFrom) and node.module]
    return {name.split(".")[1] for name in names if name.startswith("kit.")}


class Layers(unittest.TestCase):
    """Who imports whom."""

    def test_the_core_imports_downwards(self) -> None:
        rank = {name: index for index, layer in enumerate(LAYERS) for name in layer}
        modules = {path.stem: imported(path) for path in (ROOT / "kit").glob("*.py") if path.stem != "__init__"}
        modules["page"] = set().union(*map(imported, (ROOT / "kit" / "page").glob("*.py")))
        self.assertEqual(set(modules), set(rank))
        for name, found in modules.items():
            with self.subTest(module=name):
                self.assertTrue(all(rank[other] <= rank[name] for other in found), found)

    def test_a_provider_imports_the_doors_only(self) -> None:
        for path in (ROOT / "providers").glob("*/provider.py"):
            with self.subTest(provider=path.parent.name):
                self.assertLessEqual(imported(path), OPEN_TO_PROVIDERS)

    def test_a_chore_imports_its_contract_only(self) -> None:
        for path in (ROOT / "chores").glob("*/chore.py"):
            with self.subTest(chore=path.parent.name):
                self.assertLessEqual(imported(path), CHORES_USE)


if __name__ == "__main__":
    unittest.main()
