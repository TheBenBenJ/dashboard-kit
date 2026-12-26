"""Shared sandbox of the home-routes characterization tests (not a test module).

It holds the config folder, the state reset and `SandboxCase`.

Importing it redirects every runtime path into a throw-away folder (through `api_fakes`) BEFORE any `api.*` import.
"""

from __future__ import annotations

import json
import sys
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Never
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402

from api import home as hr  # noqa: E402
from api.home import batteries as home_batteries  # noqa: E402
from api.home import car as home_car  # noqa: E402
from api.home import kit as home_kit  # noqa: E402
from api.home import tv_wishes as home_tv_wishes  # noqa: E402
from core.paths import store_path  # noqa: E402

CONFIG_DIR = api_fakes.SANDBOX / "config"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def write_config(data: dict[str, object]) -> None:
    """Write the sandbox `routine-config.json` the home modules read."""
    (CONFIG_DIR / "routine-config.json").write_text(json.dumps(data), encoding="utf-8")


def sandbox_config_path(name: str, *args: object, **kwargs: object) -> Path:
    """Stand-in for `config_path`: every config name lives in the sandbox folder."""
    return CONFIG_DIR / name


def raiser(error: BaseException, name: str) -> Callable[[], Never]:
    """A named source function that fails (batteries_state logs the source name)."""

    def source() -> Never:
        raise error

    source.__name__ = name
    return source


def reset_state() -> None:
    """Empty the car, home and battery caches the routes keep between calls."""
    hr.CAR_STATE.update(vin=None, last_summary=None, sent_at={}, caches={}, remembered=None)
    hr.HOME_STATE.update(list=None, t_list=0, all=[], state=None, t_state=0)
    hr.BATTERIES_STATE.update(read_at=0, devices=[])


class SandboxCase(unittest.TestCase):
    """Test case whose home-route modules read an empty sandbox config and empty stores."""

    def setUp(self) -> None:
        """Reset the caches, write an empty config and point every home module at the sandbox."""
        reset_state()
        write_config({})
        for module in (home_car, home_batteries, home_kit, home_tv_wishes):
            patcher = mock.patch.object(module, "config_path", sandbox_config_path)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name in (
            "voiture.json",
            "batteries.json",
            "tv-souhaits.json",
            "maison-index.json",
            "maison-raccourcis.json",
            "maison-lus.json",
            "voiture-releve.json",
            "garmin.json",
        ):
            store_path(name, ensure=True).unlink(missing_ok=True)
