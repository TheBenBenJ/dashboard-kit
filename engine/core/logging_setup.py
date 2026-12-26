"""Centralized diagnostic logging and unprefixed CLI stdout emission for the Dashboard.

Diagnostic loggers write formatted lines to dynamic `sys.stderr` so `RefreshRun.run_script()` stdout summary
capture and `contextlib.redirect_stdout` tests remain clean and byte-for-byte predictable. CLI entrypoints emit
unprefixed lines to dynamic `sys.stdout` through `cli_emit` instead of raw `sys.stdout.write`.
"""

from __future__ import annotations

import logging
import sys
from typing import Literal, TextIO

DEFAULT_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
CLI_LOGGER_NAME = "dashboard.cli"


class _DynamicStreamHandler(logging.StreamHandler[TextIO]):
    """Stream handler resolving `sys.stdout` or `sys.stderr` dynamically at emit time."""

    def __init__(self, stream_name: Literal["stdout", "stderr"] = "stderr") -> None:
        self._stream_name = stream_name
        super().__init__()

    @property
    def stream(self) -> TextIO:
        """Return the active standard stream so `contextlib.redirect_*` always intercepts output."""
        return sys.stdout if self._stream_name == "stdout" else sys.stderr

    @stream.setter
    def stream(self, _value: TextIO | None) -> None:
        """Ignore static stream assignment so standard-stream redirection remains effective."""


def configure_logging(level: int = logging.INFO, *, force: bool = False) -> None:
    """Configure root diagnostic logging on dynamic `sys.stderr` (idempotent unless `force=True`)."""
    root_logger = logging.getLogger()
    if root_logger.handlers and not force:
        return
    if force:
        for existing in list(root_logger.handlers):
            root_logger.removeHandler(existing)
    handler = _DynamicStreamHandler("stderr")
    handler.setFormatter(logging.Formatter(DEFAULT_LOG_FORMAT, datefmt=DEFAULT_DATE_FORMAT))
    root_logger.addHandler(handler)
    root_logger.setLevel(level)


def _cli_logger() -> logging.Logger:
    """Return the dedicated unprefixed stdout CLI logger, initializing its handler lazily."""
    cli_logger = logging.getLogger(CLI_LOGGER_NAME)
    cli_logger.propagate = False
    cli_logger.setLevel(logging.INFO)
    if not any(isinstance(h, _DynamicStreamHandler) for h in cli_logger.handlers):
        handler = _DynamicStreamHandler("stdout")
        handler.setFormatter(logging.Formatter("%(message)s"))
        cli_logger.addHandler(handler)
    return cli_logger


def cli_emit(text: str, *, flush: bool = False) -> None:
    """Emit one unprefixed CLI output line to dynamic `sys.stdout` via the `dashboard.cli` logger."""
    cli_logger = _cli_logger()
    cli_logger.info("%s", text)
    if flush:
        for handler in cli_logger.handlers:
            handler.flush()
