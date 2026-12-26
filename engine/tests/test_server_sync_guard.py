"""Verify server.py only starts background Google Tasks sync when DASHBOARD_SYNC_TASKS=1."""

from __future__ import annotations

from pathlib import Path


def test_tasks_sync_is_opt_in() -> None:
    source = Path(__file__).resolve().parent.parent.joinpath("server.py").read_text(encoding="utf-8")
    assert 'os.environ.get("DASHBOARD_SYNC_TASKS") == "1"' in source
    assert 'os.environ.get("DASHBOARD_PORT", "8765")' in source


if __name__ == "__main__":
    test_tasks_sync_is_opt_in()
