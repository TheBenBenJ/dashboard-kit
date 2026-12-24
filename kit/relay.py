"""Passes a request on to the program of the page and its answer back, for a person the kit has let in.

The program trusts whoever has the key of the kit: who may ask, and from which page, is therefore checked before.
"""

from __future__ import annotations

import http.client
from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from kit.engine import GATE_HEADER, Engine

TIMEOUT_SECONDS = 180  # an answer about a screen waits for the AI
# What the browser says that the program reads, and what the program answers that the browser reads: nothing else goes
# through, the session cookie least of all.
ASKED = ("Accept", "Accept-Encoding", "Content-Type", "If-None-Match", "If-Modified-Since", "Range", "X-Dashboard")
ANSWERED = (
    "Content-Type",
    "Content-Length",
    "Content-Encoding",
    "Content-Disposition",
    "Content-Range",
    "Content-Security-Policy",
    "Accept-Ranges",
    "Cache-Control",
    "ETag",
    "Last-Modified",
    "Location",
    "Service-Worker-Allowed",
    "Vary",
)


def comes_from_here(headers: Mapping[str, str]) -> bool:
    """Whether a change is asked by the page itself: a browser names the site a request comes from."""
    host = headers.get("Host") or ""
    return headers.get("Origin") in (None, f"http://{host}", f"https://{host}")


@contextmanager
def asked(
    engine: Engine, method: str, path: str, headers: Mapping[str, str], body: bytes | None = None
) -> Iterator[http.client.HTTPResponse]:
    """The answer of the program to a request; OSError or HTTPException when it does not answer."""
    connection = http.client.HTTPConnection("127.0.0.1", engine.port, timeout=TIMEOUT_SECONDS)
    sent = {name: value for name in ASKED if (value := headers.get(name))}
    try:
        connection.request(method, path, body, {**sent, GATE_HEADER: engine.key})
        yield connection.getresponse()
    finally:
        connection.close()


def answered(response: http.client.HTTPResponse) -> dict[str, str]:
    """The headers of the answer that the browser may know."""
    return {name: value for name in ANSWERED if (value := response.headers.get(name))}
