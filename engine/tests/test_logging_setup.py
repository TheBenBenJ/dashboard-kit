#!/usr/bin/env python3
"""Offline tests for core/logging_setup.py (dynamic stderr diagnostics and unprefixed CLI stdout).

python3 -I tests/test_logging_setup.py
"""

from __future__ import annotations

import contextlib
import io
import logging
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import logging_setup  # noqa: E402


class LoggingSetupTests(unittest.TestCase):
    """Logging targets the current stderr once, and the CLI lines go unprefixed to the current stdout."""

    def tearDown(self) -> None:
        root_logger = logging.getLogger()
        for handler in list(root_logger.handlers):
            root_logger.removeHandler(handler)
        cli_logger = logging.getLogger(logging_setup.CLI_LOGGER_NAME)
        for handler in list(cli_logger.handlers):
            cli_logger.removeHandler(handler)

    def test_configure_logging_targets_dynamic_stderr_and_is_idempotent(self) -> None:
        logging_setup.configure_logging(force=True)
        root_logger = logging.getLogger()
        first_handlers = list(root_logger.handlers)
        self.assertEqual(len(first_handlers), 1)

        # Idempotent when handlers already exist and force=False.
        logging_setup.configure_logging(level=logging.DEBUG, force=False)
        self.assertEqual(root_logger.handlers, first_handlers)

        first_err = io.StringIO()
        second_err = io.StringIO()
        test_logger = logging.getLogger("tests.logging_setup")
        with contextlib.redirect_stderr(first_err):
            test_logger.warning("first message")
        with contextlib.redirect_stderr(second_err):
            test_logger.warning("second message")

        self.assertIn("WARNING tests.logging_setup: first message", first_err.getvalue())
        self.assertIn("WARNING tests.logging_setup: second message", second_err.getvalue())

    def test_cli_emit_writes_unprefixed_lines_to_dynamic_stdout(self) -> None:
        logging_setup.configure_logging(force=True)
        first_out = io.StringIO()
        second_out = io.StringIO()
        err_out = io.StringIO()

        with contextlib.redirect_stdout(first_out), contextlib.redirect_stderr(err_out):
            logging_setup.cli_emit("alpha")
            logging_setup.cli_emit("beta", flush=True)
        with contextlib.redirect_stdout(second_out), contextlib.redirect_stderr(err_out):
            logging_setup.cli_emit('{"ok": true}')

        self.assertEqual(first_out.getvalue(), "alpha\nbeta\n")
        self.assertEqual(second_out.getvalue(), '{"ok": true}\n')
        self.assertEqual(err_out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
