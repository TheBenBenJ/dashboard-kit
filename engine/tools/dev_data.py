#!/usr/bin/env python3
"""Install, inspect and save back the development fixtures (`fixtures/stores/`), the data of a worktree.

A worktree on the server has no production data (`orca` cannot read `/var/lib/routines/dashboard`), so the page
could not be built there. The fixtures hold one made-up file per production store, written on the anchor day
2026-11-24 08:30 (Paris): installing them moves every ISO date and every epoch timestamp by the same number of days,
so that the page built from them looks like today's, as in production. The tests read the fixtures unshifted.

The loop to change the data: edit `data/stores/<store>`, `--build` to see it, then `--save <store>` writes it back
into `fixtures/stores/` with its dates moved back to the anchor day (the day of the install is kept in
`data/dev-data.json`), to commit with the change that needs it.

  python3 tools/dev_data.py                       install into data/ (or DASHBOARD_DATA); refuses existing stores
  python3 tools/dev_data.py --force --build       replace every store, then build the page
  python3 tools/dev_data.py --only jour.json      reinstall some stores only (the others are kept)
  python3 tools/dev_data.py --status              the stores changed since the install
  python3 tools/dev_data.py --save jour.json      write edited stores back into fixtures/stores/
  python3 tools/dev_data.py --today 2026-12-18 --data /tmp/data
"""

from __future__ import annotations

import argparse
import datetime
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.clock import paris_today  # noqa: E402
from core.json_store import write_text_atomic  # noqa: E402
from core.paths import DATA_DIR  # noqa: E402

FIXTURES_DIR = ROOT / "fixtures" / "stores"
ANCHOR_DATE = datetime.date(2026, 11, 24)  # the day the fixtures are written on (tests/brief_fixtures.py)
SECONDS_PER_DAY = 86400
# Integers in this window are epoch seconds (2020-09 to 2036-07): no amount, count or id of the fixtures gets there.
EPOCH_MIN_SECONDS = 1_600_000_000
EPOCH_MAX_SECONDS = 2_100_000_000
ISO_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})((?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?(?:Z|[+-]\d{2}:\d{2})?)")
DATA_SUBDIRS = ("stores", "cache", "logs", "output")
INSTALL_MARKER = "dev-data.json"  # in the data folder, beside stores/: the day the fixtures were dated on

logger = logging.getLogger("dev_data")


class StoresPresentError(RuntimeError):
    """The target already holds stores: installing would overwrite data someone may need."""


class DevDataError(RuntimeError):
    """A store that has no fixture, or data that were not installed by this tool."""


def shift_text(text: str, days: int) -> str:
    """`text` moved by `days` when it is exactly an ISO date or date-time, else unchanged."""
    match = ISO_DATE.fullmatch(text)
    if not match:
        return text
    try:
        day = datetime.date.fromisoformat(match.group(1))
    except ValueError:
        return text
    return (day + datetime.timedelta(days=days)).isoformat() + match.group(2)


def shift_value(value: Any, days: int) -> Any:
    """A copy of a JSON value whose dates (strings, dictionary keys) and epoch timestamps are moved by `days`."""
    if isinstance(value, dict):
        return {shift_text(key, days): shift_value(item, days) for key, item in value.items()}
    if isinstance(value, list):
        return [shift_value(item, days) for item in value]
    if isinstance(value, str):
        return shift_text(value, days)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if EPOCH_MIN_SECONDS <= value <= EPOCH_MAX_SECONDS:
            return value + days * SECONDS_PER_DAY
    return value


def shifted_fixture(path: Path, days: int) -> str:
    """The text of one fixture moved by `days`: JSON is shifted and rewritten, other files are copied as they are."""
    text = path.read_text(encoding="utf-8")
    if path.suffix != ".json":
        return text
    return json.dumps(shift_value(json.loads(text), days), ensure_ascii=False, indent=1) + "\n"


def fixture_names(source: Path = FIXTURES_DIR) -> list[str]:
    """The names of every fixture, sorted."""
    return sorted(path.name for path in source.iterdir() if path.is_file())


def _checked_names(names: list[str] | None, source: Path) -> list[str]:
    """`names` (every fixture when None), refusing a name that has no fixture."""
    known = fixture_names(source)
    if names is None:
        return known
    unknown = sorted(set(names) - set(known))
    if unknown:
        raise DevDataError(f"pas de fixture : {', '.join(unknown)} (voir --status)")
    return names


def installed_day(target: Path) -> datetime.date:
    """The day the fixtures of `target` were dated on, from the marker the install writes."""
    try:
        marker = json.loads((target / INSTALL_MARKER).read_text(encoding="utf-8"))
        return datetime.date.fromisoformat(marker["date"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        reason = f"{target} n'a pas été installé par tools/dev_data.py ({INSTALL_MARKER} illisible)"
        raise DevDataError(reason) from error


def install(
    target: Path,
    today: datetime.date,
    *,
    force: bool = False,
    names: list[str] | None = None,
    source: Path = FIXTURES_DIR,
) -> list[str]:
    """Write the fixtures (all, or `names`) into `target/stores`, dated `today`; returns the names written.

    Raises StoresPresentError when installing everything over existing stores without `force`, DevDataError for a
    name without fixture. Installing some names only replaces those, always.
    """
    stores = target / "stores"
    if names is None and not force and stores.is_dir() and any(stores.iterdir()):
        raise StoresPresentError(f"{stores} contient déjà des données (--force pour les remplacer)")
    chosen = _checked_names(names, source)
    if names is not None:
        today = installed_day(target) if (target / INSTALL_MARKER).is_file() else today
    for name in DATA_SUBDIRS:
        (target / name).mkdir(parents=True, exist_ok=True)
    days = (today - ANCHOR_DATE).days
    for name in chosen:
        write_text_atomic(stores / name, shifted_fixture(source / name, days))
    write_text_atomic(target / INSTALL_MARKER, json.dumps({"date": today.isoformat()}) + "\n")
    return chosen


def changed_stores(target: Path, source: Path = FIXTURES_DIR) -> dict[str, str]:
    """Each fixture whose installed copy differs from it: name → « modifié » or « absent »."""
    days = (installed_day(target) - ANCHOR_DATE).days
    changes = {}
    for name in fixture_names(source):
        installed = target / "stores" / name
        if not installed.is_file():
            changes[name] = "absent"
        elif _normalized(installed.read_text(encoding="utf-8"), name) != _normalized(
            shifted_fixture(source / name, days), name
        ):
            changes[name] = "modifié"
    return changes


def _normalized(text: str, name: str) -> object:
    """The content to compare: parsed JSON (a store rewritten in another layout is not a change), else the text."""
    return json.loads(text) if name.endswith(".json") else text


def save(target: Path, names: list[str], source: Path = FIXTURES_DIR) -> list[str]:
    """Write the installed copies of `names` back into the fixtures, dates moved back to the anchor day."""
    days = (installed_day(target) - ANCHOR_DATE).days
    for name in _checked_names(names, source):
        installed = target / "stores" / name
        if not installed.is_file():
            raise DevDataError(f"{installed} n'existe pas")
        write_text_atomic(source / name, shifted_fixture(installed, -days))
    return names


def build_page(target: Path) -> int:
    """Build the page from `target` (build_site.py); its exit code."""
    return subprocess.run(
        [sys.executable, str(ROOT / "build_site.py")], env={**os.environ, "DASHBOARD_DATA": str(target)}, check=False
    ).returncode


def arguments(argv: list[str]) -> argparse.Namespace:
    """The command line: target folder, day, overwrite, a choice of stores, status, save back, build."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=DATA_DIR, help="runtime data folder (default: data/)")
    parser.add_argument("--today", type=datetime.date.fromisoformat, help="day to date the fixtures on (YYYY-MM-DD)")
    parser.add_argument("--force", action="store_true", help="replace the stores already present")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--only", nargs="+", metavar="STORE", help="reinstall these stores only")
    action.add_argument("--status", action="store_true", help="list the stores changed since the install")
    action.add_argument("--save", nargs="+", metavar="STORE", help="write these edited stores back into fixtures/")
    parser.add_argument("--build", action="store_true", help="build the page afterwards (build_site.py)")
    return parser.parse_args(argv)


def _report_status(target: Path) -> None:
    """Log the stores changed since the install, or that there are none."""
    changes = changed_stores(target)
    for name, change in changes.items():
        logger.info("%-28s %s", name, change)
    if not changes:
        logger.info("aucun store modifié depuis l'installation (%d fixtures)", len(fixture_names()))


def _run(args: argparse.Namespace) -> None:
    """Carry out the action asked on the command line."""
    if args.status:
        _report_status(args.data)
    elif args.save:
        saved = save(args.data, args.save)
        logger.info("%s réenregistré(s) dans %s (dates ramenées au %s)", ", ".join(saved), FIXTURES_DIR, ANCHOR_DATE)
    else:
        today = args.today or paris_today()
        written = install(args.data, today, force=args.force, names=args.only)
        logger.info("%d fixture(s) installée(s) dans %s, datée(s) du %s", len(written), args.data / "stores", today)


def main(argv: list[str] | None = None) -> int:
    """Run the action; 1 when it is refused (existing stores, unknown store, data not installed here)."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = arguments(sys.argv[1:] if argv is None else argv)
    try:
        _run(args)
    except (StoresPresentError, DevDataError) as error:
        logger.error("%s", error)
        return 1
    return build_page(args.data) if args.build else 0


if __name__ == "__main__":
    sys.exit(main())
