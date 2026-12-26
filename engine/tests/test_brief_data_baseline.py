#!/usr/bin/env python3
"""Offline deterministic characterization test for DashboardBuilder().run().

Populates an isolated temporary DASHBOARD_DATA directory with 100% synthetic JSON
fixtures (zero personal data, zero network calls), pins Europe/Paris time to
2026-11-24 08:30:00, runs DashboardBuilder().run(), and verifies determinism and
theme/block coverage.

Usage:
    python3 -I tests/test_brief_data_baseline.py
    python3 -I tests/test_brief_data_baseline.py --export /path/to/brief-data-before.json
"""

from __future__ import annotations

import argparse
import atexit
import contextlib
import copy
import datetime
import importlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIXED_DATE_ISO = "2026-11-24"
FIXED_EPOCH = 1795505400.0  # 2026-11-24 08:30:00 CET (Europe/Paris)
PARIS_TZ = ZoneInfo("Europe/Paris")


def _bootstrap_temp_env() -> None:
    """Point DASHBOARD_DATA and external panel paths to an isolated temp dir before importing build_site."""
    if "build.context" in sys.modules:
        return
    boot = tempfile.TemporaryDirectory()
    atexit.register(boot.cleanup)
    base = Path(boot.name)
    data_dir = base / "data"
    for sub in ("stores", "cache", "logs", "output"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    ext = base / "ext"
    ext.mkdir(parents=True, exist_ok=True)
    os.environ["DASHBOARD_DATA"] = str(data_dir)
    os.environ["DASHBOARD_PROBLEMS"] = str(data_dir / "stores" / "problems.json")
    os.environ["DASHBOARD_FILE_SORTING"] = str(ext / "file-sorter")
    os.environ["DASHBOARD_MAIL_SORTING"] = str(ext / "mail-sorter")
    os.environ["DASHBOARD_OUTLOOK_SORTING"] = str(ext / "outlook-sorter")
    os.environ["HOME_SERVER_SERVICES"] = str(ext / "services.json")
    os.environ["HOME_SERVER_NOTIFICATIONS"] = str(ext / "notifications.json")
    os.environ["NOTIFICATIONS_DIR"] = str(ext / "notifications")
    os.environ["TICKETS_ROOT"] = str(ext / "tickets")
    os.environ["TICKET_CLI"] = str(ext / "missing-ticket-cli")


_bootstrap_temp_env()

import build.admin.tiles  # noqa: E402
import build.budget.bank  # noqa: E402
import build.context  # noqa: E402
import build.files  # noqa: E402
import build.health.easy_hr  # noqa: E402
import build.health.recovery  # noqa: E402
import build.health.sports_logos  # noqa: E402
import build.pacing  # noqa: E402
import build.publishing  # noqa: E402
import build_site  # noqa: E402
import collectors.weekly_workouts  # noqa: E402
import core.budget_categories  # noqa: E402
import core.paths  # noqa: E402
import core.problem_answers  # noqa: E402
import core.refresh_log  # noqa: E402

_ORIG_DATE = datetime.date
_ORIG_DATETIME = datetime.datetime

sys.path.insert(0, str(Path(__file__).resolve().parent))
from brief_fixtures import (  # noqa: E402
    synthetic_config,
    synthetic_day,
    synthetic_web_data,
    write_stores,
)
from parts import HAS_ADMIN  # noqa: E402


class _DateMeta(type):
    """Keep `isinstance(x, datetime.date)` true for real dates while the class is patched."""

    def __instancecheck__(cls, instance: object) -> bool:
        return _ORIG_DATE.__instancecheck__(instance)


class _DateTimeMeta(type):
    """Keep `isinstance(x, datetime.datetime)` true for real datetimes while the class is patched."""

    def __instancecheck__(cls, instance: object) -> bool:
        return _ORIG_DATETIME.__instancecheck__(instance)


class _FakeDate(_ORIG_DATE, metaclass=_DateMeta):
    """`datetime.date` whose `today()` is the frozen baseline day."""

    @classmethod
    def today(cls) -> _ORIG_DATE:
        return _ORIG_DATE(2026, 11, 24)


class _FakeDateTime(_ORIG_DATETIME, metaclass=_DateTimeMeta):
    """`datetime.datetime` whose `now()` and `today()` are the frozen baseline moment."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> _ORIG_DATETIME:
        if tz is None:
            return _ORIG_DATETIME(2026, 11, 24, 8, 30, 0)
        return _ORIG_DATETIME(2026, 11, 24, 8, 30, 0, tzinfo=PARIS_TZ).astimezone(tz)

    @classmethod
    def today(cls) -> _ORIG_DATETIME:
        return _ORIG_DATETIME(2026, 11, 24, 8, 30, 0)


def _create_synthetic_icloud(icloud_dir: Path) -> None:
    """Create minimal deterministic synthetic PDFs in a temporary iCloud tree."""
    files = (
        icloud_dir / "10 Impôts" / "2026-10-01 DGFiP - Avis.pdf",
        icloud_dir / "20 Santé" / "2026-11-10 Ordonnance.pdf",
    )
    for pdf in files:
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(b"%PDF-1.4\n% synthetic\n")
        os.utime(pdf, (FIXED_EPOCH, FIXED_EPOCH))


def _admin_paths(data_dir: Path, ext_dir: Path) -> list[tuple[ModuleType, str, object]]:
    """The paths of the admin module, for an installation that has it."""
    if not HAS_ADMIN:
        return []
    notifications, runs, shared, tickets = (
        importlib.import_module(f"addons.admin.{name}")
        for name in ("notifications", "system.runs", "system.shared", "tickets")
    )
    return [
        (runs, "REFRESH_LOG", data_dir / "logs" / "actualisations.log"),
        (shared, "REGISTRY", ext_dir / "services.json"),
        (notifications, "REGISTRY", ext_dir / "notifications.json"),
        (notifications, "FOLDER", ext_dir / "notifications"),
        (tickets, "ROOT", ext_dir / "tickets"),
        (tickets, "CLI", str(ext_dir / "missing-ticket-cli")),
    ]


def _patch_module_paths(stack: contextlib.ExitStack, data_dir: Path, ext_dir: Path) -> None:
    """Redirect import-time cached module path globals to temporary directories."""
    patches = (
        (core.paths, "DATA_DIR", data_dir),
        (core.paths, "STORES_DIR", data_dir / "stores"),
        (core.paths, "CACHE_DIR", data_dir / "cache"),
        (core.paths, "LOGS_DIR", data_dir / "logs"),
        (core.paths, "OUTPUT_DIR", data_dir / "output"),
        (build.admin.tiles, "TODO_STATE_FILE", data_dir / "stores" / "a-faire-etat.json"),
        (build.files, "FILES_INDEX_PATH", data_dir / "cache" / "papiers-index.json"),
        (collectors.weekly_workouts, "STATE_FILE", data_dir / "stores" / "seances-semaine.json"),
        (collectors.weekly_workouts, "PLAN_FILE", data_dir / "stores" / "seances-semaine-plan.json"),
        (core.refresh_log, "JOURNAL_PATH", data_dir / "logs" / "actualisations.log"),
        (core.problem_answers, "LIST", data_dir / "stores" / "problems.json"),
        *_admin_paths(data_dir, ext_dir),
    )
    for mod, attr, value in patches:
        stack.enter_context(mock.patch.object(mod, attr, value))


def _reset_build_caches() -> None:
    """Clear per-build mutable caches across build_site and build.*."""
    build.pacing.reset_pacing_state()
    build.health.easy_hr.EFFORT_RECOVERY = {}
    build.health.recovery.RECOVERY_DAY = None
    build.budget.bank._CATEGORY_OVERRIDES.clear()
    build.health.sports_logos._LOGOS.clear()


def _install_context_data(stack: contextlib.ExitStack, icloud_dir: Path) -> None:
    """Mutate build.context dicts in place for the duration of a synthetic build and restore on exit."""
    orig_cfg = copy.deepcopy(build.context.CONFIG)
    orig_day = copy.deepcopy(build.context.DAY_DATA)
    orig_web = copy.deepcopy(build.context.WEB_DATA)
    orig_titles = copy.deepcopy(build.context.TITLES)
    orig_incidents = list(build.context.INCIDENTS)

    def restore() -> None:
        build.context.CONFIG.clear()
        build.context.CONFIG.update(orig_cfg)
        build.context.DAY_DATA.clear()
        build.context.DAY_DATA.update(orig_day)
        build.context.WEB_DATA.clear()
        build.context.WEB_DATA.update(orig_web)
        build.context.TITLES.clear()
        build.context.TITLES.update(orig_titles)
        build.context.INCIDENTS[:] = orig_incidents
        _reset_build_caches()

    stack.callback(restore)
    cfg = synthetic_config(icloud_dir)
    build.context.CONFIG.clear()
    build.context.CONFIG.update(cfg)
    build.context.TITLES.clear()
    build.context.TITLES.update(cfg["themes"]["titres"])
    build.context.DAY_DATA.clear()
    build.context.DAY_DATA.update(synthetic_day())
    build.context.WEB_DATA.clear()
    build.context.WEB_DATA.update(synthetic_web_data())
    build.context.INCIDENTS.clear()
    _reset_build_caches()


def generate_synthetic_brief_data(out_path: Path | None = None) -> dict[str, Any]:
    """Run DashboardBuilder().run() inside an isolated synthetic temp workspace and return brief-data.json."""
    with contextlib.ExitStack() as stack:
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        data_dir, home_dir, icloud_dir, ext_dir = tmp / "data", tmp / "home", tmp / "icloud", tmp / "ext"
        for sub in ("stores", "cache", "logs", "output"):
            (data_dir / sub).mkdir(parents=True, exist_ok=True)
        for directory in (home_dir, ext_dir):
            directory.mkdir(parents=True, exist_ok=True)

        _create_synthetic_icloud(icloud_dir)
        write_stores(data_dir / "stores")

        env = {
            "TZ": "Europe/Paris",
            "HOME": str(home_dir),
            "DASHBOARD_DATA": str(data_dir),
            "DASHBOARD_FILE_SORTING": str(ext_dir / "file-sorter"),
            "DASHBOARD_MAIL_SORTING": str(ext_dir / "mail-sorter"),
            "DASHBOARD_OUTLOOK_SORTING": str(ext_dir / "outlook-sorter"),
            "DASHBOARD_PROBLEMS": str(data_dir / "stores" / "problems.json"),
            "HOME_SERVER_SERVICES": str(ext_dir / "services.json"),
            "HOME_SERVER_NOTIFICATIONS": str(ext_dir / "notifications.json"),
            "NOTIFICATIONS_DIR": str(ext_dir / "notifications"),
            "TICKETS_ROOT": str(ext_dir / "tickets"),
            "TICKET_CLI": str(ext_dir / "missing-ticket-cli"),
        }
        stack.callback(time.tzset)
        stack.enter_context(mock.patch.dict(os.environ, env))
        time.tzset()

        stack.enter_context(mock.patch.object(Path, "home", return_value=home_dir))
        _patch_module_paths(stack, data_dir, ext_dir)
        stack.enter_context(mock.patch.object(datetime, "date", _FakeDate))
        stack.enter_context(mock.patch.object(datetime, "datetime", _FakeDateTime))
        stack.enter_context(mock.patch.object(time, "time", return_value=FIXED_EPOCH))
        stack.enter_context(mock.patch.object(build.publishing, "embedded_image", return_value=None))
        _install_context_data(stack, icloud_dir)

        with contextlib.redirect_stdout(io.StringIO()):
            build_site.DashboardBuilder().run()

        raw = core.paths.output_path("brief-data.json").read_text(encoding="utf-8")
        if out_path is not None:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(raw, encoding="utf-8")
        return json.loads(raw)


def _collect_block_types(themes: list[dict[str, Any]]) -> set[str]:
    """Collect all block types across themes, recursively unwrapping `deux` containers."""
    found: set[str] = set()
    for theme in themes:
        for block in theme.get("blocs", []):
            found.add(block["type"])
            for nested in block.get("blocs", []):
                found.add(nested["type"])
    return found


class TestBriefDataBaseline(unittest.TestCase):
    """Offline characterization tests for end-to-end DashboardBuilder output."""

    def test_end_to_end_build_determinism(self) -> None:
        first = generate_synthetic_brief_data()
        second = generate_synthetic_brief_data()
        self.assertEqual(
            json.dumps(first, ensure_ascii=False, sort_keys=False),
            json.dumps(second, ensure_ascii=False, sort_keys=False),
        )

    def test_expected_themes_and_block_types_present(self) -> None:
        """The synthetic brief holds every expected key, theme and block type."""
        payload = generate_synthetic_brief_data()
        brief = payload["briefs"][0]
        for key in (
            "date",
            "genere_a",
            "meteo_du_lieu",
            "chiffres",
            "journee",
            "semaine",
            "taches_semaine",
            "savoir",
            "tuiles",
            "donnees_a",
            "cours_a",
            "themes",
        ):
            self.assertIn(key, brief)

        by_id = {theme["id"]: theme for theme in brief["themes"]}
        expected_ids = {
            "a-traiter",
            "finances",
            "freelance",
            "budget",
            "foot",
            "actu",
            "sante",
            "forme",
            "pacing",
            "courses",
            "patrimoine",
            "papiers",
            "maison",
            "voiture",
            "musique",
            "notes",
        }
        self.assertTrue(expected_ids.issubset(by_id.keys()), f"Missing themes: {expected_ids - by_id.keys()}")
        self.assertNotIn("deplacements", by_id)
        self.assertEqual([p["id"] for p in by_id["freelance"]["parties"]], ["activite", "missions"])
        self.assertEqual([p["id"] for p in by_id["patrimoine"]["parties"]], ["bilan", "maison", "voiture"])

        block_types = _collect_block_types(brief["themes"])
        expected_types = {
            "analyse",
            "kpis",
            "anneau",
            "lignes",
            "barres",
            "table",
            "liens",
            "agenda",
            "note",
            "pacing_jour",
            "budget_mois",
        }
        self.assertTrue(expected_types.issubset(block_types), f"Missing block types: {expected_types - block_types}")

    def test_export_helper_writes_json_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            target = Path(tmp_dir) / "nested" / "brief-data.json"
            payload = generate_synthetic_brief_data(out_path=target)
            self.assertTrue(target.is_file())
            loaded = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(loaded, payload)
            self.assertIn("briefs", loaded)


def main() -> int:
    """CLI entrypoint supporting `--export PATH` or running the unittest suite."""
    parser = argparse.ArgumentParser(description="Deterministic DashboardBuilder baseline characterization test.")
    parser.add_argument("--export", type=Path, help="Write synthetic brief-data.json to PATH and exit 0.")
    args, remaining = parser.parse_known_args()
    if args.export is not None:
        generate_synthetic_brief_data(out_path=args.export)
        return 0
    unittest.main(argv=[sys.argv[0], *remaining])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
