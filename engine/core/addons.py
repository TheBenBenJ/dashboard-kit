"""The modules added to this program (`addons/<name>/`): found at start, asked by role, never named by the program.

The generic Dashboard (dashboard-kit) and the owner's run the same code; what makes sense on one machine alone, such as
the admin screens, is a module beside it. A module is a folder with any of these files:

- `themes.py`: `THEMES`, screen id -> builder of its themes, and the names `api/screens.py` shows;
- `routes.py`: `GET_ROUTES`, `GET_PREFIXES` and `POST_ROUTES`, the same shapes as in `api/`;
- `actions.py`: `ACTIONS`, what the rest of the program may ask of it, by name;
- `steps.py`: `SCRIPTS`, a script of the refresh pass this program may lack -> the module that does it;
- `js/*.js` and `css/*.css`: what it adds to the page (`build/assemble.py`).

Each part is imported when it is first needed, so that building the page never loads the server.
"""

from __future__ import annotations

import importlib
import importlib.util
from collections.abc import Callable
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Any

import addons


class ActionRefusedError(Exception):
    """A module could not do what was asked; the message is its own."""


@cache
def addon_folders() -> tuple[Path, ...]:
    """The folder of each module, in the order of their names; the first one found wins."""
    found: dict[str, Path] = {}
    for place in addons.__path__:
        for folder in Path(place).iterdir() if Path(place).is_dir() else ():
            if folder.is_dir() and folder.name.isidentifier() and not folder.name.startswith("_"):
                found.setdefault(folder.name, folder)
    return tuple(found[name] for name in sorted(found))


@cache
def addon_parts(part: str) -> tuple[ModuleType, ...]:
    """The modules' files of this role (`themes`, `routes`, `actions`); a file that does not load is an error."""
    return tuple(
        importlib.import_module(f"addons.{folder.name}.{part}")
        for folder in addon_folders()
        if (folder / f"{part}.py").is_file()
    )


def gathered(part: str, name: str) -> dict[str, Any]:
    """The tables called `name` of every module, as one."""
    return {key: value for module in addon_parts(part) for key, value in getattr(module, name, {}).items()}


def addon_action(name: str) -> Callable[..., Any] | None:
    """What a module does under this name, None when no module does it."""
    action: Callable[..., Any] | None = gathered("actions", "ACTIONS").get(name)
    return action


def added_script(script: str) -> str | None:
    """The module that does this script of the refresh pass, None when no added module brings it."""
    module: str | None = gathered("steps", "SCRIPTS").get(script)
    return module
