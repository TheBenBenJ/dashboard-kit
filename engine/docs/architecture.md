# Architecture: Detailed Map

Layer boundaries, refresh pipeline, site builder, HTTP server routes, relays, and machine-specific configuration. What starts the program (systemd units, launch agents, a deployment) belongs to the installation.

## 0. Clean Architecture & Bounded Contexts

The repository uses a pragmatic Clean Architecture / tactical DDD layout (stdlib-only, `python3 -I` compatible), separating tracked static resources from runtime state via `core/paths.py`:

| Layer | Directory | Responsibility |
|---|---|---|
| **Infrastructure / Collectors** | `collectors/`, `collectors/mac/` | External data ingestion (Gmail IMAP, Google Calendar, Garmin, Strava, XMLTV, LFP/ESPN, Free-Work, RSS, Keep, maps) and macOS Swift/AppleScript helpers (`collecte-agenda.swift`, `collecte-agenda.applescript`, `collecte-batteries-ble.swift`, `messages-reader.swift`, compiled into apps in `~/Library/Application Support/Dashboard perso` by `collectors/shared/mac_apps.py`); the entry scripts started by path stay flat in `collectors/`, and the parts of the long ones live in one package per domain: `collectors/sports/{football,lineups,tv_schedule}/`, plus `collectors/shared/` (§ 0.1). |
| **Domain Core** | `core/` | Canonical path registry (`paths.py`, supporting `DASHBOARD_DATA` override and automatic startup migration from legacy flat root), atomic JSON writes (`json_store.py`), clock seam (`clock.py`), typed `@dataclass(slots=True)` models (`models.py`, `budget_models.py`, `groceries_models.py`, `health_models.py`, `pacing_models.py`, `market_models.py`, `messages_relay.py`), registries (`stadiums.py`, `budget_categories.py`, `calendar_categories.py`), the last list of the documents (`documents_index.py`: Fichiers and the papers of the car while their folder is out of reach), shared pure rules (`dates_fr.py`, `lfp.py`, `google_tasks.py`, `google_reminders.py`, `refresh_log.py`). |
| **Application / Builders** | `build/` | Domain builders assembling typed dashboard themes from collected snapshots, one package per bounded context of more than one module (`calendar/`, `pacing/`, `wealth/`, `groceries/`, `budget/`, `admin/`, `health/`), its facade over the pure modules listed in § 0.1; the shared plumbing and the single-module contexts stay at the root of `build/`; typed wire shapes live in `models.py` or `*_models.py` next to their builder, with the `OMITTED` sentinel of `wire_fields.py`. |
| **Delivery / HTTP API** | `api/`, `panels/` | Local HTTP server (`server.py` → `api/{state,security,background,read_routes,answers,addon_routes}.py`, `api/write/{__init__,health,ticks}.py`, `api/home/{__init__,car,batteries,kit,tv_wishes}.py`); `panels/live.py` (« En direct »). |
| **Presentation & Static Resources** | `src/`, `templates/`, `assets/`, `config/`, `prompts/` | Modular CSS (`src/css/{core,blocks}/`), modular JS (`src/js/{core,blocks}/`), HTML templates (`templates/brief-template.html`) and the Service Worker (`templates/service-worker.js`), static icons & muscle maps (`assets/`), tracked configs (`config/`), and AI routine prompts (`prompts/`). |
| **Runtime State (out of git)** | `data/` (`DASHBOARD_DATA`) | Typed runtime subdirectories managed via `core/paths.py`: `data/stores/` (persistent domain stores & collector snapshots), `data/cache/` (rebuildable caches, map tiles, logos, exercises, Home shortcuts), `data/logs/` (logs, `activity.jsonl`, `incidents.json`, lock files), `data/output/` (`brief.html`, `brief-data.json`, `recap-du-jour.json`, `services.json`). |
| **Added modules** | `addons/` | What one Dashboard has and the generic one has not: a folder per module (`themes.py`, `routes.py`, `actions.py`, its panels, pictures, scripts `js/` and styles `css/`; `steps.py` for a script of the refresh pass; `services.py` for the services it uses beside the program). `core/addons.py` finds them there or in `DASHBOARD_ADDONS`, and nothing else names them. |
| **Entry-point pipelines** | `build_pipeline/`, `write_brief_parts/` | The stages of `build_site.py` (`DashboardBuilder`) and the pure building blocks of `write_brief.py` (§ 0.1); like the root entry points, `tools/check_layers.py` does not constrain them. |
| **Tools & Tests** | `tools/`, `tests/`, `fixtures/` | Development fixtures (`fixtures/stores/`, installed dated today by `tools/dev_data.py` in worktrees without production data, read unshifted by the baseline test), Read-only Playwright design audit (`tools/audit_design.py`), screenshots (`tools/capture.py`), Home shortcuts (`tools/home_shortcuts.py`), merchant logos (`tools/brand_logo.py`), offline tests (`tests/test_*.py`; `tests/own/` for the modules and the settings of one installation), the settings of an invented person they run with (`fixtures/config/`). |

### 0.1 Module map

In `build/`, the facades keep every reader of stores, configuration and clock (the names the tests patch) and assemble pure modules that receive their data as parameters; [`decisions.md`](decisions.md) (« Splitting a module that tests patch ») says why.

Each bounded context of more than one module is a package of `build/` (paths below are relative to `build/`). A facade is its package's `__init__.py`, so `build.calendar`, `build.pacing`, `build.wealth`, `build.groceries` and `build.budget.tracking` keep their import path and the names the tests patch there; `budget/__init__.py` and `admin/__init__.py` stay empty because their modules are siblings, not parts of one facade ([`decisions.md`](decisions.md), « One folder per domain in `build/` »).

**`build/`**

| Context | Facade | Modules |
|---|---|---|
| Calendar, home | `calendar/__init__.py` | `grid.py` (agenda grid: sport markers, MMA evenings, France, Formula 1 and budget events), `week.py` (markers of the 7-day strip taken from the other tabs), `today.py` (daily figures, priorities, rituals), `models.py` (wire shapes) |
| Pacing | `pacing/__init__.py` | `rules.py` (configuration defaults, journal symptoms, stages), `labels.py` (French labels of days and post-effort windows), `night.py` (night baselines, morning-check markers), `trends.py` (timeline days, post-effort window, traffic light, trends, streaks), `view.py` (KPIs, reading points, stage block), `state_models.py` (shapes of the computed state) |
| Wealth, loans | `wealth/__init__.py` | `formatting.py` (euros, thousands, French dates), `car_loan.py` (car financing section), `mortgage.py` (home loan: amortization schedules, consolidation, timeline, KPIs), `settings.py` (what somebody typed, completed), `overview.py` (wealth tab: emergency buffer, KPI strip, breakdowns), `models.py` (amortization schedule) |
| Groceries | `groceries/__init__.py` | `aisles.py` (aisle order and keywords), `boxes.py` (meal boxes: HelloFresh pause, unpaid invoices, PrepMyMeal), `drive.py` (Carrefour Drive amounts, pickup rhythm, recurring list, week budget), `meals.py` (the 14 meals of the week, who covers them, cost per meal) |
| Budget, bank | `budget/finances.py` (monthly budget, Budget and Finances tabs, re-exports of the bank and tracking names; `budget/__init__.py` stays empty) | `bank.py` (merchants, categories, colours, monthly recurrences), `models.py` (monthly recurrence, parsed movement, deferral choices), `balances.py` (balance table, liquidity trend); `tracking/__init__.py` (expense tracking: store readers and writers, tab assembly) over `tracking/state.py` (tracking state, date, amount and deferral helpers), `tracking/week.py` (weekly KPI strip), `tracking/views.py` (envelopes, Bankin' budget, weeks, recent expenses, alerts) |
| Health, fitness | `health/theme_health.py` | `build/health/` below |
| Admin, files | | `admin/themes.py` (media tabs), `admin/tiles.py` (to-do, file-tidying and Outlook tiles, read by `build_pipeline/tiles.py`; `admin/__init__.py` stays empty); single modules at the root of `build/`: `files.py` (Drive and iCloud file index), `mail_reading.py` (sender matching and failure scrubbing of the « À traiter » tab) |
| Freelance | | `freelance.py` (freelance tab, direct Free-Work missions), `activity.py` (the year typed in the settings, without a Sheet) |
| Shared (root of `build/`) | | `context.py` (runtime context), `formatters.py`, `wire_fields.py` (`OMITTED`), `store_incidents.py` (unreadable stores to the incident journal), `assemble.py` (CSS, JS, font and pictures into the template), `shell_assets.py` (the page served in parts), `slim_sources.py` (comments and indentation out of the served code), `publishing.py` (standalone pages), `health_fitness.py` (compatibility facade of `build.health`) |

**`build/health/`**

| Part | Modules |
|---|---|
| Santé tab | `theme_health.py` (facade, `build_health_theme`) over `health_window.py` (data window, output buffers), `health_daily.py` (steps, sleep, resting heart rate, weight, live Garmin values), `health_training.py` (running summary points, weekly distance and effort charts, workouts), `health_extras.py` (calendar entries, intraday heart rate, source note, live steps KPI, title); `themes.py` (Santé / Forme split) |
| Forme tab | `workouts.py` (latest activity, calendar overrides, weekly program), `workout_cards.py` (10 km plan, weekly schedule, session timelines, exercise cards), `running.py`, `strength.py`, `post_run.py`, `easy_hr.py`, `recovery.py`, `energy.py`, `readings.py` |
| Garmin | `garmin_enrich.py`, `shared.py` (constants, Garmin and Strava deduplication) |
| Treatments | `treatments.py` |
| Sport | `sports_agenda.py`, `sports_betting.py`, `sports_logos.py` |
| Wire shapes | `program_models.py` (latest run, today's card, session timeline and summary, strength meta), `sport_models.py` (France, Formula 1, MMA, Ligue 1, evening bets), `training_models.py`, `treatment_models.py`, `wire_models.py` (post-run reading, recovery grid, morning check, index, conclusion) |

**`collectors/`** (the entry scripts stay flat in `collectors/` with their name and command line, since `refresh.py` and the scripts of a server start them by path; their parts live in one package per collector under `collectors/sports/`, without the old file-name prefix)

| Collector | Modules |
|---|---|
| `tv_schedule.py` (imported by `web.py`) | `sports/tv_schedule/`: `model.py` (constants, data types, pure parsing helpers, shared state), `matchups.py` (whether two titles name the same match, pure), `parsing.py` (XMLTV `<programme>` reading), `calendars.py` (official calendars, ESPN scoreboard), `naming.py` (the teams of a match the guide titles by its competition), `filters.py` (live broadcast or replay), `grid.py` (per-day grid: one row per match, LFP injection, clashes, caps), `night.py` (matches of the night) |
| `lineups.py` | `sports/lineups/`: `seams.py` (outside-world seams the tests patch), `model.py` (constants, URLs, vocabulary, shapes), `official.py` (schedule, rosters, official match sheets), `press.py` (probable lineups: Rue des joueurs, club squad, press, local model), `text.py` (names, press lines, formations) |
| `football.py` | `sports/football/`: `seams.py` (outside-world seams the tests patch), `model.py` (constants, league tables, flag codes), `logos.py` (`logos-equipes.json`), `bleus_f1.py` (Bleus, Formula 1), `mma.py` (UFC and PFL nights) |
| shared | `shared/incident_log.py` (trace of a source failure a collector recovers from) |

**`api/`, `panels/`**: `write/__init__.py` (the POST dispatcher) re-exports the mutators of `write/health.py` (treatments, pacing journal) and `write/ticks.py` (UI ticks shared across devices); `write/outlook.py` answers `/outlook-decision` (`docs/workflows/outlook-decisions.md`); `home/__init__.py` is the facade of `home/car.py` (Peugeot bridge client, logbook), `home/batteries.py` (battery aggregator), `home/kit.py` (HomeKit shortcuts, Mac relay mailbox) and `home/tv_wishes.py` (TV calendar wishes). `addons/admin/system/__init__.py` orchestrates `system/shared.py` (registry loading, file and process helpers), `system/units.py` (live systemd state), `system/runs.py` (steps of a routine's last run, deployments), `system/activity_journal.py` (activity journal, summary figures) and `system/supervision.py` (alerts, power, processor, temperatures, graphics card); `system/__main__.py` is its command line (`python3 -m panels.system`). The last two are not named `activity` and `resources` because the facade re-exports functions of those names.

**`build_pipeline/`** (stages of `build_site.py`, run in this order by `DashboardBuilder` of `builder.py`): `free_themes.py` (themes of `jour.json`; the calendar agenda after the sport stage), `inbox.py` (« À traiter »: direct Gmail merge, handled and ignored mails, action tiles), `news.py` (Le Monde articles), `sports.py` (TV guide, sports feeds, fixtures, evening bets, missions, stadium backdrops), `themes.py` (pacing state, theme assembly), `bank.py` (Bankin' balances and movements), `output.py` (the brief document), `tiles.py` (home tiles), `output.py` again (merge with the archived days, rendering, publishing); shared: `common.py` (status output, tolerated build errors, incidents), `shapes.py` (typed shapes of the documents read and of the blocks written).

**`write_brief_parts/`** (pure building blocks of `write_brief.py`): `context.py` (`RunContext`), `generated_text.py` (date labels, validated and cached model readings), `fallbacks.py` (deterministic readings), `prompts.py`, `text.py` (validation patterns), `tunables.py`; mail: `mail_pipeline.py` (triage, series grouping, action block), `mail_rules.py`, `mail_constants.py`; messages: `message_events.py` (events read in one conversation, their hours checked by `core/stated_times.py`, over or not), `message_pipeline.py` (events of the relayed WhatsApp and Messages conversations and calls to return, merged into the mails' items); day and sections: `day_data.py`, `bank_section.py`, `sports_pipeline.py`, `sports_section.py`, `news_pipeline.py`, `news_constants.py`; `shapes.py` (typed shapes of the documents read).

## 1. Refresh Run (`refresh.py`)

- Triggered every 10 minutes by systemd, or on demand via `POST /refresh` (`--tout`).
- Protected by `data/logs/.actualiser.verrou`; live step status is recorded by `core/refresh_log.py` (`data/logs/actualisations.log`).
- Steps run in `PLAN` order with per-step timeouts and freshness skipping (`--tout` forces all steps).

| Step | Source | Writes | Runs when |
|---|---|---|---|
| `collectors/web.py` | Markets, news/sport RSS, weather (Open-Meteo), TV guide (`collectors/tv_schedule.py` + `collectors/sports/tv_schedule/`) | `data/stores/web-data.json`, `data/stores/programme-tv.json` | Every run |
| `collectors/garmin.py` | Garmin Connect (`.venv-garmin`) | `data/stores/garmin.json`, `data/stores/garmin-historique.json` | Data > 20 min |
| `collectors/health.py` | Apple Health export, iPhone shortcut, Garmin, Strava | `data/stores/sante.json` | Every run |
| `collectors/batteries.py` | Mac (`pmset`/`ioreg`/BLE via `collectors/mac/collecte-batteries-ble.swift`) or server Chromecast adb | `data/stores/batteries.json` | Every run |
| `collectors/gmail.py` | Gmail read-only IMAP (`core/gmail_imap.py`) | `data/stores/mails-direct.json`, `data/stores/mails-extraits.json`, `data/stores/banque-*.json` | Data > 10 min |
| `collectors/strava.py` | Strava API | `data/stores/seances-strava.json`, `data/stores/courses-historique.json`, `data/stores/muscu-historique.json` | Data > 20 min |
| `collectors/maps.py` | Route map tiles (`core/maps_renderer.py`) | `data/stores/cartes.json`, `data/cache/cartes/` | When Strava changes |
| `collectors/missions.py` | Free-Work public API | `data/stores/missions.json` | Every 2 hours |
| `collectors/groceries.py` | Carrefour Drive / meal-kit order mails | `data/stores/courses-carrefour.json`, `data/stores/courses-suivi.json` | Every 30 min |
| `collectors/trips.py` | Google Maps Timeline export (`core/trips_store.py`) + Nominatim | `data/stores/deplacements-*.json`, `data/cache/lieux-cache.json` | Every 30 min |
| `collectors/agenda.py` | Mac EventKit (`collectors/mac/collecte-agenda.swift`) / server Google Calendar API (`core/google_api.py`) | `data/stores/agenda.json`, `data/stores/agenda-calendrier.json` | Every 15 min |
| `collectors/calendar_colors.py` | Google Calendar API + `core/calendar_categories.py` | `data/stores/google-calendar-colors.json` (checkpoint) | Every run (non-macOS) |
| `collectors/calendar_workouts.py` | Google Calendar workout events | `data/stores/seances-agenda.json` | Every hour |
| `collectors/weekly_workouts.py` | Weekly workout schedule sync | `data/stores/seances-semaine*.json` | Every run |
| `collectors/football.py` (+ `collectors/sports/football/`) | Official LFP API + ESPN crests/flags (`core/lfp.py`); the league is the one of the club chosen (`core/clubs.py`) | `data/stores/foot-l1.json`, `data/stores/sport-agenda.json`, `data/stores/logos-equipes.json` | Every run (logos weekly) |
| `collectors/knowledge.py` | Wikipedia, Wiktionary, CNRS, NASA | `data/stores/savoir.json` | Daily |
| `collectors/exercises.py` | `free-exercise-db` | `data/stores/exercices.json`, `data/cache/exercices/` | Daily (missing only) |
| `collectors/keep.py` | Google Keep via Orca browser | `data/stores/notes-etat.json`, secret `keep_notes` | Mac only, every hour |
| `collectors/lineups.py` (+ `collectors/sports/lineups/`) | Next match lineups + `config/compos-manuel.json` | `data/stores/compos.json` | Near kick-off |
| `addons/betting/collect.py` (named `collectors/betting.py` in the pass) | Public odds pages | `data/stores/paris.json` | Every 30 min (07:00–00:00) |
| `collectors/freelance.py` | Freelance Google Sheet (read-only service account) | `data/stores/freelance.json`, `data/stores/freelance-sheet.json` | Hourly or on change |
| `write_brief.py` | Local LLM (`core/local_ai.py`) + deterministic verifiers | `data/stores/jour.json`, `data/cache/redaction-cache.json` | Every run within budget |
| `build_site.py` | `DashboardBuilder` (`build_pipeline/`) + `build/*` + `src/*` + `templates/` | `data/output/brief.html`, `data/output/brief-data.json`, `data/output/services.json` (what the added modules use, for the settings of the kit), `data/logs/incidents.json` | Every run |
| `collectors/daily_recap.py` | `data/output/brief-data.json` | Voice assistant recap (`DASHBOARD_RECAP` or `data/output/recap-du-jour.json`) | Every run |

Outside `PLAN`, `collectors/messages.py --relay` runs on the Mac every 5 minutes via the Mac relay (`collectors/mac/messages-reader.swift`) and pushes `dashboard-messages.json` to `DASHBOARD_MAC_RELAY`, which `write_brief_parts/message_pipeline.py` reads.

## 2. Texts & Page Build (`write_brief.py` + `build_site.py`)

- **`write_brief.py`**: generates `data/stores/jour.json` using the local model only when inputs changed, with deterministic guardrails (e.g., pacing intensity guard, non-sport calendar appointment guard) and automatic fallback to cached/computed text on failure.
  - State of a pass (clock, settings, caches, incidents, model state) is a `write_brief_parts.context.RunContext` created by `main` and passed as first parameter to the pipeline modules (`generated_text`, `mail_pipeline`, `day_data`, `sports_pipeline`, `news_pipeline`); tests build their own context.
- **`build_site.py`** (entry point; `DashboardBuilder` and its stages in `build_pipeline/`):
  - Assembles `src/css/{core,blocks}/*.css` and `src/js/{core,blocks}/*.js` into `templates/brief-template.html` via `build/assemble.py`, the `js/` and `css/` of the added modules taking their rank among the blocks by file name (a module declares its screens with `rkAddScreens`, `src/js/core/04k-admin-mode.js`); `src/js/boot/ghost.js` is inlined at the top of the page (and of the shell) to paint the loading shapes before the application starts.
  - Runs `node --check` on every `src/js/**/*.js` and `addons/*/js/*.js` file and every executable `<script>` block in the generated HTML, skipped when that exact JavaScript (and `node`) already passed (fingerprint in `data/cache/js-check.json`).
  - Embeds the data in `brief.html` as compact JSON (`brief-data.json` keeps `indent=1`) and replaces both files atomically through `core/json_store.py`; the standalone `brief-publie*.html` pages are written only with `--publier`.
  - Injects version-controlled stadium backdrops and fallback club crests from `core/stadiums.py` merged with `config/routine-config.json`.
  - Reads cross-app state from `DASHBOARD_MAIL_SORTING` (`mail-state.json`) and `DASHBOARD_FILE_SORTING` (`tidiness-state.json`, `vat-state.json`).
  - Strips source failure copy from the UI and logs incidents to `data/logs/incidents.json` (30-day retention).

## 3. HTTP Server (`server.py` + `api/`)

`server.py` exposes the local dashboard on port `8765` (loopback & Tailscale only, anti-DNS-rebinding `Host` check, `Origin` + `X-Dashboard: 1` protection on writes). `GET /` is gzip-compressed when the browser accepts it: compressed once per build and kept in memory (only the gzip bytes), `Cache-Control: no-store`:

- `api/state.py`: shared paths, locks, editable context schemas, refresh scopes, POST whitelists.
- `api/settings_schemas.py`, `api/settings_rows.py`: the fields of the money screens (placements, loan, wealth, the months of a freelance without a Sheet: `context_schemas`) and the settings that are a list of things (`lignes`), whose hidden keys survive a change made from the page; `api/settings_week.py`: a week of lunches and dinners (`semaine`), the meals a box covers, or some of its days (`jours`), those of a training session.
- `api/security.py`: host/IP/origin guards and response helpers.
- `api/background.py`: debounced 3 s page rebuilds, 1-minute bidirectional Google Tasks sync (`core/google_tasks.py` for the week's tasks, `core/google_reminders.py` + `api/reminders_sync.py` for the « Rappels » card), section refreshes, 5-minute battery polling.
- `api/home/` (facade `__init__.py` of `car.py`, `batteries.py`, `kit.py`, `tv_wishes.py`): the car (the bridge of its maker, a service plugged in around, or what the person writes: `core/followed_car.py`), battery aggregator, HomeKit shortcuts & Mac relay mailbox, TV calendar wishes.
- `api/addon_routes.py`: the routes of an added module.
- `api/write/__init__.py`: POST handlers (`/tick`, `/tasks`, `/context`, `/budget*`, `/expense-*`, `/pacing`, `/treatments`, `/home`, `/car*`, `/trips/import`, `/game-mode`, `/system/run`, `/tickets/*`). The treatment and pacing mutators live in `api/write/health.py` and the shared UI ticks in `api/write/ticks.py` (`__init__.py` re-exports them). Manually added one-off tasks in `/tasks` are stored with `jusqua_fait: true` so they persist across weeks until checked off; one with a day (`echeance`) can be moved, and may hold a shopping list (`docs/workflows/dated-tasks.md`). `/weekly-workout` moves, removes or plans a session (`core/workout_planning.py`).
- `api/section_chat/` (`__init__.py` service and routes `GET /section-chat/<section>`, `POST /section-chat`; `engine.py` one tool-less `claude` answer; `actions.py` what the owner validated): the « Discuter » panel ([`workflows/section-chat.md`](workflows/section-chat.md)); shapes and stores in `core/section_chat_store.py`, proposals in `core/section_chat_actions.py`, what is sent in `build/section_chat_context.py`.
- `api/route_aliases.py`: the former French route names, renamed before the access checks and logged once a day per caller (table in `docs/decisions.md`).
- `api/read_routes.py`: GET handlers (`/`, `/status`, `/refresh-runs`, `/screens`, `/documents/*`, `/emprunt`, `/ticks`, `/tv-wishes`, `/context`, `/batteries`, `/home*`, `/car`, `/trips*`, `/notes*`, `/system*`, `/tickets*`).

## 4. Secrets & Machine-Specific Settings

**Whose Dashboard it is** is said in three files of `config/`, never in the code: `owner.json` (`core/owner.py`: name, city, calendar, banks, car, followed club, machines, words of the server, and `history`, the dates and events the texts quote), `pacing.json` (`core/pacing_plan.py`: symptoms followed, their signs, stages of the plan) and `car-contract.json` (`build/wealth/car_contract.py`: what the car's papers say). The page receives the part it needs as `proprietaire` beside `briefs` and reads it through `RK_OWNER` (`src/js/core/00a-owner.js`). `tests/test_owner.py` refuses a string of the program that names the owner.

Secrets live exclusively in macOS Keychain (`core/keychain_secrets.py`) or mode-`600` files in `~/.config/dashboard/secrets` (never in git). Check status without printing values: `python3 core/keychain_secrets.py etat`.

Key environment variables:
- `DASHBOARD_DATA`: overrides the runtime data directory (defaults to `<repo>/data/`, containing `stores/`, `cache/`, `logs/`, `output/`; `core.paths.migrate_legacy_layout()` idempotently migrates legacy flat-root files at startup).
- `DASHBOARD_CONFIG`: overrides the settings folder (defaults to `<repo>/config/`). A new installation starts with a copy of `config/example/`: a page without any account, checked by `tests/test_example_settings.py`. `themes.masques` hides a tab that would otherwise add itself (music, trips, system, tickets, notifications).
- `DASHBOARD_ADDONS`: a folder of modules kept outside the program, loaded like those of `addons/`.
- `DASHBOARD_HOST`: address the server listens on (every interface by default; `127.0.0.1` behind another server).
- `DASHBOARD_GATE_KEY`: when set, every request must carry it in `X-Dashboard-Gate`: the key of the program that asks for the password in front (`dashboard-kit`), since loopback alone does not tell two accounts of one machine apart.
- `DASHBOARD_SETTINGS_URL`: address of the settings of the program that runs this one (`dashboard-kit`): the profile menu leads there, and the page knows it is served live at an address of its own.
- `DASHBOARD_GIVEN`: folder of what another program already read (calendar, mails, bank, watch, weather, news), taken in
  place of the collectors' own sources (`core/given.py`, [`workflows/given.md`](workflows/given.md)).
- `DASHBOARD_TIMEZONE`: the zone of the days and hours shown (defaults to `Europe/Paris`; `core/clock.py`).
- `DASHBOARD_AI_URL`: address of the OpenAI-compatible server of the local model (defaults to `http://127.0.0.1:11234`). The office always watches the model of the machine itself, at that default address.
- `DASHBOARD_MAC_RELAY`: Mac relay mailbox directory (`core/paths.py` `mac_relay_path`: batteries, Home tab, `dashboard-messages.json`).
- `DASHBOARD_RECAP`: output path for the voice-assistant recap JSON.
- `DASHBOARD_MAIL_SORTING`: `mail-sorter` state directory (`mail-state.json`).
- `DASHBOARD_FILE_SORTING`: `file-sorter` state directory (`tidiness-state.json`, `vat-state.json`).
- `DASHBOARD_CAR_BRIDGE`: `psa-car-controller` config/token directory.
- `DASHBOARD_BATTREMOTE_DEX`: compiled `battremote.dex` helper path.
