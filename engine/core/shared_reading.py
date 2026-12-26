"""One reading of an outside source for every device that watches it, at most once per `max_age` seconds."""

from __future__ import annotations

import http.client
import threading
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from typing import Generic, TypeVar

from core.refresh_log import record_incident

T = TypeVar("T")

INCIDENT_CATEGORY = "direct"
KEPT_SECONDS = 900  # a source that stops answering keeps its last contents that long
SOURCE_ERRORS = (OSError, ValueError, LookupError, TypeError, http.client.HTTPException, ET.ParseError)


class SourceUnavailableError(RuntimeError):
    """The source does not answer and nothing recent enough is kept."""


class SharedReading(Generic[T]):
    """The last contents of a source, read again when they are too old and somebody asks.

    Several phones open on the same view cost one request: those who ask during a reading wait for it. A failing
    source is not asked again before `max_age` either, and its failure is written once in the incident journal.
    """

    def __init__(
        self, name: str, read: Callable[[], T], max_age: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._name, self._read, self._max_age, self._clock = name, read, max_age, clock
        self._lock = threading.Lock()
        self._contents: T | None = None
        self._read_at = self._tried_at = float("-inf")
        self._is_failing = False

    def get(self) -> T:
        """The contents, at most `max_age` old while the source answers."""
        with self._lock:
            if self._clock() - self._tried_at >= self._max_age:
                self._refresh()
            if self._contents is None or self._clock() - self._read_at > KEPT_SECONDS:
                raise SourceUnavailableError(f"{self._name} ne répond pas")
            return self._contents

    def _refresh(self) -> None:
        """Read the source; on failure the last contents stay."""
        self._tried_at = self._clock()
        try:
            self._contents = self._read()
        except SOURCE_ERRORS as error:
            if not self._is_failing:
                record_incident(INCIDENT_CATEGORY, f"{self._name} illisible ({type(error).__name__})")
            self._is_failing = True
            return
        self._read_at = self._tried_at
        self._is_failing = False
