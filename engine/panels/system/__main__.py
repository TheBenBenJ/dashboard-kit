"""Command line of the System tab: `python3 -m panels.system [start <unit.service> | activite [routine]]`."""

from __future__ import annotations

import json
import sys

from panels import system
from panels.system import COMMAND_WITH_ARGUMENT_ARGC, activity, start, state


def main(argv: list[str]) -> None:
    """Run one command, as the page does; exit with the error, or with the usage on a wrong command."""
    if len(argv) == COMMAND_WITH_ARGUMENT_ARGC and argv[1] == "start":
        try:
            sys.stdout.write(json.dumps(start(argv[2]), ensure_ascii=False) + "\n")
        except (PermissionError, ValueError, RuntimeError) as e:
            sys.exit(f"{type(e).__name__}: {e}")
    elif len(argv) == 1:
        sys.stdout.write(json.dumps(state(), ensure_ascii=False, indent=1) + "\n")
    elif argv[1] == "activite" and len(argv) <= COMMAND_WITH_ARGUMENT_ARGC:
        listing = activity({"routine": argv[2] if len(argv) == COMMAND_WITH_ARGUMENT_ARGC else ""})
        sys.stdout.write(json.dumps(listing, ensure_ascii=False, indent=1) + "\n")
    else:
        sys.exit(system.__doc__)


if __name__ == "__main__":
    main(sys.argv)
