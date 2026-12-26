# Lessons learned by agents

Traps already met, by subject. Read the section of what you are doing, not the whole file. One line per lesson; remove it when a check or the code makes it impossible.

## Tests and demo data

- Tests stay off the network: mock `local_ai` (or set `ctx.use_model = False`) as soon as a `write_brief_parts` pipeline is called. Test the real functions, never a copy of their regex.
- A new test must fail when the rule it guards is broken. An existing test changes only when the requested behaviour changes, and the note says so.
- A test copied from another: reread every line (exemptions, failure message, golden file name). An exemption that belongs to the other rule opens a hole in the new one.
- A `TestCase` class goes before `unittest.main()`.
- Before writing that a test « already fails on `main` », run it on `origin/main` in a temporary worktree and paste both outputs.
- Wire keys of demo data: check `core/models.py`, `build/calendar/models.py` and `src/js/core/03-nav.js` first (`taches_semaine` may be `None`; the `ref` of an `a-traiter` tile is the `id` of an item of `brief["themes"]`).
- `brief` has no `"mails"` key: handled mails are in `CONFIG["mails"]["traites"]`, key `"cle"`.
- Demo data of `tools/capture_demo.py` takes its date from `core/clock.py`, never from "datetime.now()".
- `tests/golden/inline_dict_appends.json` is indented by 1 space: change only your lines (remove the key when its count reaches 0), never reformat the file.

## Captures

- The first argument of `tools/capture.py` is the PNG; the value of `--eval` goes to stdout: `capture.py out.png … --eval '…' > out.txt 2> out.err`. `--eval` only sees the DOM (the JavaScript is in an IIFE).
- iOS drops the click of a tap when a link or a button is inserted or shown anywhere on the screen between the touch and the click (WebKit's `ContentChangeObserver`): put nothing clickable in place while a finger is down (`04d-glass-lens.js`, `04i-lift-tap.js`). WebKitGTK does not do it, so no capture shows it: count the insertions during a simulated touch instead.
- iOS can keep the area of its keyboard once it is gone: every `position: fixed` or sticky element then goes up by that height while scrolling down, and comes back while scrolling up. Never compute a place from `innerHeight` or `visualViewport.height` (stale), only from `visualViewport.offsetTop` (`04j-screen-follow.js`); `tests/test_screen_follow.py` models it, no capture shows it.
- iOS sometimes opens the Home Screen app under its status bar: `env(safe-area-inset-top)` goes from 0 to 59 px, and iOS blurs that area and about 24 px below, which no CSS removes (WebKit bug 301994). Anything at the top of a phone screen starts from `--rk-top-clear` (`95-verre.css`), never from 0; to see it in a capture, `--js "document.body.style.setProperty('--rk-top-clear', '75px')"`.
- Production links to its style sheet (`<link>`), the single-file page has it in a `<style>`: code that reads the page's own rules or scripts handles both (`04d-glass-lens.js`). Captures show the production shell.
- Prefix with `.diapo.active ` a selector present on several screens. A capture that fell back to `#accueil` is not a capture of the intended screen.
- A block missing from `--demo-jour`: capture without that option, on the fixtures dated today (`python3 tools/dev_data.py --data /tmp/<id>-data --build`, then `DASHBOARD_DATA=/tmp/<id>-data python3 tools/capture.py …`): treatments, car log, trips, Drive and budget are there; Notes and Music come from `tools/capture_demo_media.py`. Still missing: complete `fixtures/stores/`.
- « NaN », « Bloc illisible » or an error message in a capture: the demo data has the wrong format. Fix it from the model's `to_dict()` (for example `core/market_models.py`) before attaching anything.
- An interaction capture (zoom, sheet, full screen) must differ from the base capture (`md5sum`). Redo every attached capture after the last commit.
- Before comparing two outputs, check exit code 0 and a non-empty JSON: an empty `diff` between two `failed (not found)` proves nothing (retry with a longer `--wait`).
- Workflow diagrams: `--hash workflows --selector ".sy-sch-b"` works without `jour.json`. The `flux` class of the arrows depends on whether the service is running: remove it before an SVG `diff`, or capture both versions in the same state, and say so.
- WebKitGTK does not draw `backdrop-filter`: glass looks clearer in a capture than on the iPhone.
- On the Mac, the dark theme is `document.documentElement.dataset.theme = 'dark'`, never the browser's emulation; reload with `?v=N`.
- A gesture (drag, long press) is checked with a real pointer: `xdotool` in the `xvfb-run` display of the capture. Events dispatched by a script skip what the browser does itself: a disabled button keeps the `mouseup`, and Safari ignores `user-select` without `-webkit-`. The first broke the drag of the sessions while every scripted test passed; a finger on iOS cannot be checked here, so say it.

## JavaScript and refactoring tools

- `check_js_wire.cjs origin/main HEAD` and `check_js_shadowing.cjs origin/main HEAD` compare commits: run them after the commit, on a rebased branch. `files 0` means nothing was compared.
- `node tools/refactor_inventory_js.cjs --stdout` reads the inventory without writing its report.
- `tools/refactor_rename.cjs` refuses (CLASH) a target already declared in the file: never work around it with a numbered suffix. Choose another new name, or start again from the `origin/main` file with one cumulative table.
- One-letter names: only true indices `i`/`j` and coordinates `x`/`y` stay; `n` and `k` are renamed. The name says the role of the data ("colWidths", "colonIndex"), never its construction ("segLoop2", "stateVar").
- JSDoc: replace the existing block, never stack two.
- After `biome format`, check that the functions you touched are still ≤ 60 lines. For `biome check` only the exit code counts, not the message about the schema version.

## News and sport feeds

- Adding a source to a feed of `config/routine-config.json`: check the displayed source end to end (`fetch_feeds` sets `flux`, `build_pipeline/sports.py` can force a source or a block title), and test with articles of several sources mixed.
- `fetch_feeds`: `max` applies per URL on reading, then to the whole section when there are several URLs; do not announce « N par source ».

## Ticket notes

- A note with backticks: `--note-stdin <<'EOF'` (single quotes), otherwise the shell runs them and the commands vanish from the note.
- A `review` note holds the last line of `tools/verify.sh --vs origin/main` (run after the commit) and the output of every proof the specification asks for, such as the failure provoked then removed.
