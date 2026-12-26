#!/bin/bash
# The types of the program (the list in pyproject.toml), then those of what this installation adds to it: its modules
# (addons/) and the bridge to its car. Another installation has neither.
set -euo pipefail
cd "$(dirname "$0")/.."

mypy
MINE=()
if [ -d addons ]; then MINE+=(-p addons); fi
if [ -f car_bridge.py ]; then MINE+=(-m car_bridge); fi
if [ "${#MINE[@]}" -gt 0 ]; then mypy "${MINE[@]}"; fi
