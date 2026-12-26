"""The routes of the added modules (`core/addons.py`), asked after those of the program."""

from __future__ import annotations

from collections.abc import Callable

from api.state import HttpHandler
from core.addons import gathered

GetRoute = Callable[[HttpHandler, str], None]


def addon_get_route(path: str) -> GetRoute | None:
    """The module's route of a GET: by its exact path, else by the beginning it answers for."""
    exact: GetRoute | None = gathered("routes", "GET_ROUTES").get(path)
    if exact:
        return exact
    prefixes: dict[str, GetRoute] = gathered("routes", "GET_PREFIXES")
    return next((route for prefix, route in prefixes.items() if path.startswith(prefix)), None)


def addon_post_routes() -> dict[str, Callable[[HttpHandler], None]]:
    """The POST routes of the modules, which join those the server accepts."""
    return gathered("routes", "POST_ROUTES")
