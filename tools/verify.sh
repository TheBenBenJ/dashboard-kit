#!/usr/bin/env bash
# Every check of the CI, in the same order.
set -euo pipefail
cd "$(dirname "$0")/.."

ruff check .
ruff format --check .
tools/types.sh
biome check --error-on-warnings web tests providers chores tools biome.json
shellcheck install.sh tools/verify.sh tools/types.sh
python3 tools/provider_guide.py --check
python3 -W error::ResourceWarning -m unittest discover -s tests -t .
node --test tests/page.test.mjs
