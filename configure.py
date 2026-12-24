#!/usr/bin/env python3
"""Fills the dashboard from the command line: what an agent uses to install it. See docs/agent-setup.md."""

import sys

if sys.version_info < (3, 11):  # noqa: UP036 - the person may start it with an older Python
    sys.exit("Il faut Python 3.11 ou plus récent.")

from kit.command import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
