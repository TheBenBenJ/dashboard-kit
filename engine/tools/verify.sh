#!/bin/bash
# One command before every commit and every push: the checks of CLAUDE.md, in the order of their cost, stopping at the
# first failure. The CI runs the same family of checks and refuses a push that fails them (a green push to main goes to
# production), so run this first.
#
#   tools/verify.sh                 fast checks: lint, types, layers, tests, build, JS names
#   tools/verify.sh --vs REV        also compares the JS with revision REV (default for a feature branch: origin/main):
#                                   no new shadowed variable, and every string or property that appeared or disappeared
#                                   is printed to be explained (wire keys and displayed texts never change by accident)
#
# A tool that is not installed (mypy, biome, node, TypeScript) is reported as skipped, never silently ignored: the CI
# installs them, so a skipped check here still fails there.
set -uo pipefail
cd "$(dirname "$0")/.."
BASE=""
if [ "${1:-}" = "--vs" ]; then BASE="${2:-origin/main}"; fi

# the tests' temporary folders go away with this run: /tmp is memory on the server, and they had filled it
SCRATCH=$(mktemp -d); export TMPDIR="$SCRATCH"; trap 'rm -rf "$SCRATCH"' EXIT

# the program without anybody's settings (as the kit holds it) is checked with a copy of those of an invented person:
# the build rewrites some of them (the budget it proposes)
if [ ! -f config/routine-config.json ] && [ -z "${DASHBOARD_CONFIG:-}" ]; then
  cp -R fixtures/config "$SCRATCH/config"; export DASHBOARD_CONFIG="$SCRATCH/config"
fi

failed=0
step() { printf '%-34s' "$1"; }
ok() { echo "ok"; }
skipped() { echo "skipped ($1)"; }
fail() { echo "FAILED"; shift; [ "$#" -gt 0 ] && printf '%s\n' "$@" | head -20; failed=1; }
run() { # run LABEL COMMAND...: prints ok, or the first lines of the output on failure
  local label="$1"; shift; step "$label"
  local out; if out=$("$@" 2>&1); then ok; else fail "" "$out"; exit_now; fi
}
exit_now() { echo "stopped at the first failure"; exit 1; }

run "ruff (lint)" ruff check .
run "ruff (format)" ruff format --check .
run "compileall" python3 -m compileall -q -x '\.git|\.venv' .
run "layers (core < build < api)" python3 tools/check_layers.py
run "names other modules import" python3 tools/refactor_import_names.py
run "no silent revert" python3 tools/check_silent_revert.py "${BASE:-origin/main}"
step "mypy"; if command -v mypy >/dev/null 2>&1; then out=$(tools/types.sh 2>&1) && ok || { fail "" "$out"; exit_now; }; else skipped "pip install mypy"; fi
step "tests (python3 -I)"
# each test gets an empty TMPDIR and must leave it empty: /tmp is RAM on the server and leaked test dirs filled it
# (four at a time: 50 s instead of two minutes and a half on the server; VERIFY_JOBS=1 to run them one by one)
run_test() {
  local t="$1" tdir ddir left items
  tdir=$(mktemp -d); ddir=$(mktemp -d)   # a test that forgets to give itself a data folder writes in this one
  if ! TMPDIR="$tdir" DASHBOARD_DATA="$ddir" python3 -I "$t" >/dev/null 2>&1; then
    echo "FAIL $t"
  fi
  left=$(ls -A "$tdir" 2>/dev/null || true)
  if [ -n "$left" ]; then
    items=$(printf '%s\n' "$left" | awk 'NR<=5{s=s (s?" ":"") $0} END{print s (NR>5?" (+"(NR-5)" more)":"")}')
    echo "LEAK $t: $items"
  fi
  left=$(cd "$ddir" && find . -type f | tr '\n' ' ')
  if [ -n "$left" ]; then echo "DATA $t writes in the program's data folder: $left"; fi
  rm -rf "$tdir" "$ddir"
}
export -f run_test
# tests/own/ holds the tests of this installation's modules and settings, where there are any
out=$(find tests -name 'test_*.py' -print0 | sort -z | xargs -0 -P "${VERIFY_JOBS:-4}" -I{} bash -c 'run_test "$1"' _ {} 2>&1 | sort)
if [ -z "$out" ]; then ok; else fail "" "$out"; exit_now; fi

step "build_site.py"
# a worktree without data builds on a private copy of the main checkout's (never on its files, the build writes),
# else on the development fixtures installed dated today (tools/dev_data.py)
DATA=""; MAIN=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
if [ -f data/stores/jour.json ]; then DATA="$PWD/data"
elif [ -f "$MAIN/data/stores/jour.json" ]; then
  COPY=$(mktemp -d)
  { cp -Rc "$MAIN/data" "$COPY/data" 2>/dev/null || cp -R "$MAIN/data" "$COPY/data"; } && DATA="$COPY/data"
else
  COPY=$(mktemp -d)
  out=$(python3 tools/dev_data.py --data "$COPY/data" 2>&1) && DATA="$COPY/data" || { fail "" "$out"; exit_now; }
fi
rm -f "$DATA/cache/js-check.json"   # build_site.py skips node --check when this fingerprint matches: force it
out=$(DASHBOARD_DATA="$DATA" python3 build_site.py 2>&1) && ok || { fail "" "$out"; exit_now; }

step "biome (js, css)"; if command -v biome >/dev/null 2>&1; then out=$(biome check src/js src/css $(ls -d addons 2>/dev/null) 2>&1) && ok || { fail "" "$out"; exit_now; }; else skipped "npm i -g @biomejs/biome"; fi

step "js: duplicate top-level names"
dups=$(grep -nE "^(const|let|var|function|class) " src/js/core/*.js src/js/blocks/*.js addons/*/js/*.js 2>/dev/null \
  | sed -E 's/^([^:]+):[0-9]+:(const|let|var|function|class) ([A-Za-z_$][A-Za-z0-9_$]*).*/\3 \1/' | sort \
  | awk '{c[$1]++; f[$1]=f[$1]" "$2} END {for (k in c) if (c[k]>1) print k":"f[k]}')
if [ -z "$dups" ]; then ok; else fail "" "$dups" "(the JS files are concatenated into ONE script: a top-level name must be unique)"; exit_now; fi

step "js: undefined names"
if command -v node >/dev/null 2>&1; then
  base_names=$(mktemp); out=$(node tools/refactor_undefined_names.cjs --save "$base_names" 2>&1) || { skipped "TypeScript not found"; out=""; }
  if [ -n "$out" ]; then
    # the 4 known globals defined by the template (PUBLIE, briefs, dayIndex, themeIndex) are the accepted baseline
    count=$(echo "$out" | head -1 | grep -oE '^[0-9]+')
    alone=$(node tools/refactor_undefined_names.cjs --save "$base_names" --without-addons 2>&1)   # the generic page
    alone_count=$(echo "$alone" | head -1 | grep -oE '^[0-9]+')
    if [ "${count:-99}" -gt 4 ]; then fail "" "$out"; exit_now; fi
    if [ "${alone_count:-99}" -gt 4 ]; then fail "" "without addons/: $alone"; exit_now; fi
    ok
  fi
  rm -f "$base_names"
else skipped "node not installed"; fi

if [ -n "$BASE" ]; then
  git fetch -q origin 2>/dev/null || true
  step "js: new shadowing vs $BASE"
  if command -v node >/dev/null 2>&1; then
    out=$(node tools/check_js_shadowing.cjs "$BASE" HEAD 2>&1) && ok || { fail "" "$out"; exit_now; }
  else skipped "node not installed"; fi
  echo "js: wire guard vs $BASE (read, then explain every line; nothing here is an error by itself)"
  node tools/check_js_wire.cjs "$BASE" HEAD 2>&1 | grep -E "^(str|tpl):|files " | head -40
fi

echo
if [ "$failed" = 0 ]; then echo "ALL CHECKS PASSED"; else exit 1; fi
