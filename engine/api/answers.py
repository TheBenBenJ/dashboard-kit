"""How a GET answers with what it read, or says in one line why it could not."""

from __future__ import annotations

import http.client
import logging
import subprocess
import urllib.error
import urllib.parse
from collections.abc import Callable
from http import HTTPStatus
from typing import Any

from api.security import send_json
from api.state import HttpHandler

logger = logging.getLogger(__name__)

ERROR_DETAIL_MAX_CHARS = 160  # how much of an exception message a client may read

READ_ERRORS = (
    OSError,
    ValueError,
    LookupError,
    TypeError,
    AttributeError,
    RuntimeError,
    subprocess.SubprocessError,
    urllib.error.URLError,
    http.client.HTTPException,
)


def send_guarded_json(
    handler: HttpHandler, loader: Callable[[], Any], error_status: int = HTTPStatus.INTERNAL_SERVER_ERROR
) -> None:
    """Send `loader()` as JSON; a recoverable failure becomes {"erreur": ...} with `error_status`."""
    try:
        return send_json(handler, HTTPStatus.OK, loader())
    except READ_ERRORS as exc:
        logger.warning("GET %s: %s: %s", handler.path.split("?")[0], type(exc).__name__, exc)
        return send_json(handler, error_status, {"erreur": str(exc)[:ERROR_DETAIL_MAX_CHARS]})


def query_route(read: Callable[[dict[str, str]], dict[str, Any]]) -> Callable[[HttpHandler, str], None]:
    """A route read with the query string, given to `read` as a dict."""

    def route(handler: HttpHandler, raw_path: str) -> None:
        query = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(raw_path).query).items()}
        return send_guarded_json(handler, lambda: read(query))

    return route
