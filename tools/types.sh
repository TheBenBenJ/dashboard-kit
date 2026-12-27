#!/usr/bin/env bash
# Type-check the kit (`kit/`, `tools/`, root entry points) and each provider/chore module.
# Providers and chores live in hyphenated folders with identical filenames (`provider.py`, `chore.py`),
# so each one is checked with `--follow-imports=silent` after checking the shared package once.
set -euo pipefail
cd "$(dirname "$0")/.."

mypy kit start.py configure.py tools
for module in providers/*/*.py chores/*/*.py; do
  [ -f "$module" ] || continue
  mypy --follow-imports=silent "$module" > /dev/null || { mypy --follow-imports=silent "$module"; exit 1; }
done
