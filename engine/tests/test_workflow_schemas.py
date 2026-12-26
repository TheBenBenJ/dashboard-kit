#!/usr/bin/env python3
"""A new data flow ships with its workflow schema in docs/workflows/.

A collector (`collectors/<name>.py`) or a step of `refresh.py`'s `PLAN` that is not in the list below needs
`docs/workflows/<name>.md` with the four headings of docs/workflows/README.md (Inputs, Steps, Outputs, Failures). The
flows that existed before this check are listed as exceptions: a schema written for one of them removes its line (the
second check fails otherwise), and no line is ever added.

python3 -I tests/test_workflow_schemas.py
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / "docs" / "workflows"
REQUIRED_HEADINGS = ("## Inputs", "## Steps", "## Outputs", "## Failures")
MIN_PLAN_STEPS = 10  # refresh.py runs about twenty steps; fewer means the PLAN was not found

# Flows without a schema when this check was written (file names without extension). Never add a line.
UNDOCUMENTED_FLOWS: frozenset[str] = frozenset(
    {
        "agenda",
        "batteries",
        "betting",
        "build_site",
        "calendar_workouts",
        "daily_recap",
        "exercises",
        "football",
        "freelance",
        "garmin",
        "gmail",
        "groceries",
        "health",
        "keep",
        "knowledge",
        "maps",
        "missions",
        "strava",
        "trips",
        "tv_schedule",
        "write_brief",
    }
)


def refresh_plan() -> tuple[str, ...]:
    """The `PLAN` tuple of refresh.py, read from its source without importing it."""
    tree = ast.parse((ROOT / "refresh.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PLAN" for t in node.targets):
            return tuple(ast.literal_eval(node.value))
    return ()


def flow_names() -> set[str]:
    """Names of the flows: every step of the PLAN and every collector script, by file name without extension."""
    plan = refresh_plan()
    scripts = [path.name for path in (ROOT / "collectors").glob("*.py") if path.name != "__init__.py"]
    return {Path(name).stem for name in (*plan, *scripts)}


def schema_problems(name: str) -> list[str]:
    """What is wrong with docs/workflows/<name>.md: empty list when the schema is there and complete."""
    path = WORKFLOWS / f"{name}.md"
    if not path.is_file():
        return [f"docs/workflows/{name}.md is missing"]
    text = path.read_text(encoding="utf-8")
    return [
        f"docs/workflows/{name}.md has no `{heading}` heading" for heading in REQUIRED_HEADINGS if heading not in text
    ]


class WorkflowSchemaTests(unittest.TestCase):
    """Every flow outside the frozen list has a complete schema; documented flows leave the list."""

    def test_the_plan_is_found(self) -> None:
        self.assertGreaterEqual(len(refresh_plan()), MIN_PLAN_STEPS)

    def test_new_flows_have_a_schema(self) -> None:
        problems = [problem for name in sorted(flow_names() - UNDOCUMENTED_FLOWS) for problem in schema_problems(name)]
        self.assertEqual(problems, [], "write the schema from docs/workflows/README.md before adding the flow")

    def test_documented_flows_leave_the_exception_list(self) -> None:
        stale = sorted(name for name in UNDOCUMENTED_FLOWS if not schema_problems(name))
        self.assertEqual(stale, [], "these flows have a complete schema now: delete their line from UNDOCUMENTED_FLOWS")

    def test_exception_list_only_names_existing_flows(self) -> None:
        gone = sorted(UNDOCUMENTED_FLOWS - flow_names())
        self.assertEqual(gone, [], "these flows no longer exist: delete their line from UNDOCUMENTED_FLOWS")


if __name__ == "__main__":
    unittest.main()
