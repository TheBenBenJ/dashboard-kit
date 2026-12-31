# Decisions of the Dashboard repository

Why the code is the way it is, when the code itself cannot say. Layers: [`architecture.md`](architecture.md).

## 1. One vocabulary, French to English

- **Context.** The owner asked for all code in English and for the same words in every file. The readability passes rename hundreds of identifiers; without a table each file would translate a term its own way.
- **Decision.** The table below is the reference. Reuse a term from it; when a new French term appears, add it here in the same commit, never translate it differently in another file. The table covers identifiers, comments and docstrings; displayed texts stay in French.
- **Not renamed, on purpose.**
  - **Wire keys**: the JSON keys that `build/` writes and `src/js` reads (`titre`, `blocs`, `libelle`, `valeur`, `sous`, `points`, `viz`, `erreur`…). They are a contract between Python and JavaScript; a rename is one commit that changes both sides and their tests. Python produces them from English attributes (`to_dict()`), JavaScript reads them through English locals (`const title = block.titre`).
  - **Component options of the design system** (`clic`, `bleu`, `confirmer`…) until the design-system components themselves are migrated (rkButton and rkListRow: done, see "Component options in English").
  - **CSS class names** (including `tk-*` until paired stylesheet migration), which are renamed only together with their stylesheet.
  - **Displayed texts** and `routine-changelog.md`.

| French | English | | French | English |
|---|---|---|---|---|
| cadre | frame | | onglet | tab |
| bandeau | strip | | fiche | sheet |
| ligne, rangée | row | | lecture | reading |
| carte | card | | anneau | ring |
| tuile | tile | | barre | bar |
| titre | title | | courbe | curve |
| sous-titre, sous | subtitle | | tableau | table |
| blocs, bloc | blocks, block | | liste | list |
| case, cases | cell, cells | | plateau | board |
| semaine | week | | pied | footer |
| jour, jours | day, days | | tête, en-tête, entête | header |
| heure | time | | libellé | label |
| clair | clear | | relatif | relative |
| séance, séances | session, sessions | | voile | overlay |
| santé | health | | aperçu | preview |
| libre | free | | peindre | paint |
| pris | taken | | dessiner | draw |
| nom, noms | name, names | | fichier | file |
| état | state | | pièce jointe | attachment |
| relevé | reading (a measurement) | | brouillon | draft |
| bilan | summary | | clé | key |
| lire, écrire | read, write | | valeur | value |
| actualiser | refresh | | charger, envoyer | load, upload |
| manquant | missing | | ouvrir, fermer | open, close |

### Domain & JS/Python Vocabulary Extensions

| French | English | Context / Code Anchor |
|---|---|---|
| `emprunt` | `loan, mortgage` | `build/wealth/__init__.py` (`build_loan_theme`), `build/wealth/mortgage.py`, `templates/emprunt.html` |
| `patrimoine` | `wealth, net worth` | `build/wealth/__init__.py` (`build_wealth_theme`), `build/wealth/overview.py` |
| `prélèvement` | `recurring debit` | `core/budget_models.py` (`RecurringDebitItem`) |
| `dépense` | `expense, spent` | `core/budget_models.py`, `build/budget/tracking/__init__.py` |
| `montant` | `amount` | `core/budget_models.py`, `core/groceries_models.py` |
| `solde` | `balance` | `build_pipeline/bank.py` (`attach_bank_balances`), `build/budget/balances.py` |
| `mouvement` | `movement` | `core/budget_models.py` (`BankMovementItem`) |
| `enveloppe` | `envelope` | `core/budget_models.py` (`EnvelopesBlock`) |
| `dépassement`, `trop` | `overrun` | `core/budget_models.py` (`BudgetOverrunItem`) |
| `échéance` | `deadline` | `core/models.py` (`DeadlinesBlock`) |
| `jalon` | `milestone` | `core/models.py` (`MilestonesBlock`) |
| `enseigne`, `marchand` | `merchant` | `build/budget/bank.py` |
| `courses` | `groceries, shopping` | `build/groceries/__init__.py`, `core/groceries_models.py` |
| `panier` | `basket, cart` | Drive / groceries |
| `rayon` | `aisle` | `core/groceries_models.py`, `build/groceries/aisles.py` (`aisle_of`) |
| `racheter` | `rebuy` | `core/groceries_models.py` (`DriveRebuySummary`) |
| `créneau` | `slot` | `core/groceries_models.py` (`MealSlot`, `slot`), `build/calendar/__init__.py` |
| `entraînement` | `training, workout` | `build/health/workouts.py` |
| `muscu` | `strength` | `build/health/strength.py` |
| `récupération`, `récup` | `recovery` | `build/health/recovery.py`, `03b-modals-treatments-recovery.js` |
| `sortie` | `run, outing` | `build/health/post_run.py`, `03e-running.js` |
| `allure` | `pace` | `core/health_models.py` (`PaceProgressionBlock`) |
| `indice` | `index` | `build/health/recovery.py`, `03f-records-strength.js` |
| `plafond` | `ceiling` | `core/pacing_models.py` (`ceiling`) |
| `seuil` | `threshold` | `core/pacing_models.py` (`threshold`) |
| `palier` | `stage` | `core/pacing_models.py` (`PacingStageBlock`) |
| `repère`, `marqueur` | `marker` | `core/health_models.py`, `core/pacing_models.py`, `core/models.py` |
| `fenêtre` | `window` | `core/pacing_models.py` (`PacingWindowSummary`) |
| `malaise`, `mpe` | `crash, PEM` | `core/pacing_models.py` (`last_pem`), `build/health/recovery.py` |
| `ordonnance` | `prescription` | `build/health/treatments.py` |
| `traitement` | `treatment` | `build/health/treatments.py` |
| `stock` | `stock, supply` | treatments / groceries |
| `voiture` | `car` | `build/wealth/car_loan.py`, `04-car.js` |
| `entretien` | `maintenance` | `04a-car-overview.js` (`carBuildLogbookCard`) |
| `maison` | `home` | `05-home-control.js` |
| `pièce` | `room` (home), `part` (car) | `05-home-control.js`, `04-car.js` |
| `trajet` | `trip, route` | `core/trips_store.py`, `08-trips.js` |
| `lieu` | `location` (where a step runs) | `10-system.js` (`SYS_LOCATION_LOGOS`) |
| `déplacement` | `trip, travel` | `collectors/trips.py`, `08-trips.js` |
| `équipe` | `team` | `build/health/sports_logos.py`, `collectors/lineups.py` |
| `classement` | `standings, ranking` | `core/budget_models.py`, `build/health/sports_agenda.py` |
| `cote` | `odds` | `addons/betting/odds.py`, `build/health/sports_betting.py` |
| `pari`, `paris` | `bet, bets` | `build/health/sports_betting.py`, `01d-bank-tables-bets.js` |
| `compo`, `composition` | `lineup` | `collectors/lineups.py` |
| `chaîne`, `émission` | `channel`, `broadcast` | `collectors/tv_schedule.py`, `01b-tv-papers.js` |
| `pic`, `picto` | `icon` | `10-system.js` (`SYS_ROUTINE_ICONS`, `SYS_ACTIVITY_ICONS`) |
| `écart` | `gap, diff` | `02-components.js` (`rkGapText`), `02-home-sports.js` |
| `fourchette`, `plage` | `range` | `build/wealth/__init__.py`, `build/wealth/overview.py`, `01g-program-match-magazine.js` (`renderRangesBlock`) |
| `cible` | `target` | `core/pacing_models.py`, `01c-budget.js` |
| `bande` | `band` | `04-ranketta.js` (`rkBuildDuelBand`), `00-charts.js` |
| `corps` | `body` | `03a`, `03b`, `07`, `10` |
| `grille` | `grid` | `build/calendar/__init__.py` (`agenda_grid`), `build/calendar/grid.py`, `01a`, `03e` |
| `bulle` | `tooltip, bubble` | `01e`, `01f`, `03c` |
| `pas` | `step` (axis/axis step), `steps` (walking) | `00-charts.js`, `03a`, `core/pacing_models.py` (`steps`) |
| `haut`, `bas` | `top`/`high`, `bottom`/`low` | `03f`, `09-diagrams.js`, `01f` |
| `début`, `fin` | `start`, `end` | `core/health_models.py`, `00-dom-utils.js`, `03c` |
| `avant`, `suivant`, `précédent`, `dernier` | `before`, `next`, `previous`, `last` | `01c`, `03a`, `07-music.js` |
| `chiffres` | `metrics, figures` | `build/calendar/today.py` (`today_figures`), `04-car.js`, `10-system.js` |
| `clore` | `close, dismiss` | `03b-modals-treatments-recovery.js` (`overlay.__close`, ex `__clore`) |
| `résumé` (d'une fiche) | `summary` | `rkOpenSheetModal` option (ex `resume`) |
| `classe` (CSS) | `className` | `rkOpenSheetModal` option (ex `classe`) |
| `icône` | `icon` | `rkOpenSheetModal` option (ex `icone`) |
| `touche` | `onKeyDown` (key handler), `__onKey` | `rkOpenSheetModal` option (ex `touche`), overlay expando (ex `__esc`) |
| `poser`, `rendre`, `afficher`, `masquer` | `bind`/`place`, `render`, `show`, `hide` | `01c`, `06-notes.js`, `10-system.js`, `12-notifications.js` |
| `poser` (un interrupteur) | `setOn` | `05-viz.js` (`rkMiniSwitch`) |
| `montre`, `cache` (une bulle) | `show`, `hide` | `00-charts.js` (`attachTooltip`) |
| `maj` (mise à jour) | `update` | `05-viz.js` (`rkMiniSegments`), `03-nav.js` (`RK_AWAIT_UPDATE`) |
| `sonder` | `probe` | `03-nav.js` (`window.rkProbe`) |
| `dans` (un nœud déjà placé) | `into` | `05-viz.js` (`rkMiniSegments`) |
| `sans légende` | `hideLegend` | `05-viz.js` (`rkMiniRange`) |
| `loupe`, `croix`, `curseurs`, `chev`, `panneau`, `points` (pictos) | `magnifier`, `cross`, `sliders`, `chevron`, `panel`, `dots` | `04-ranketta.js` (`RK_GLYPHS`) |
| `trier`, `ranger` | `sort`, `categorize` | `build/budget/bank.py`, `collectors/keep.py` |
| `dossier` | `folder` (files), `dossier` (pacing) | `core/models.py`, `build/health/treatments.py` |
| `répartition` | `breakdown` | `core/models.py` (`BreakdownBlock`) |
| `suivi` | `tracking` | `build/budget/tracking/__init__.py` |
| `année`, `mois` | `year`, `month` | `01a`, `01c`, `03f` |
| `effectif` | `roster` | `collectors/lineups.py` |
| `onze` | `eleven` (starting lineup) | `collectors/sports/lineups/press.py` (`press_eleven`) |
| `groupe` | `squad` | `collectors/sports/lineups/press.py` (`club_squad`) |
| `feuille de match` | `match sheet` | `collectors/sports/lineups/official.py` (`match_sheet`) |
| `trousseau` | `keychain` | `collectors/keep.py` |
| `nœud` | `node` | `collectors/keep.py` |
| `flux` | `feed` (RSS) | `collectors/web.py` (`fetch_feed`) |
| `cours` | `quote` (market price) | `collectors/web.py` (`fetch_quote`) |
| `météo` | `weather` | `collectors/web.py` (`fetch_weather`) |
| `délai` | `timeout_s` (seconds) | `collectors/*` fetch helpers |
| `sensible` | `sensitive` | `collectors/keep.py` (`sensitive_rule`) |
| `envoyer` (HTTP answer), `corps` | `reply`, `body` | `server.py` (`DashboardHandler.reply`), `api/*` |
| `privé` | `is_private` | `server.py`, `api/security.py` |
| `gestion` (request handler) | `handler` | `server.py` (`DashboardHandler`) |
| `jeton` | `token` | `tools/garmin_login.py` (`TOKENS_DIR`) |
| `lire` (flag: read live) | `read_live` | `api/home/kit.py` (`home_state`, re-exported by `api/home/__init__.py`) |
| `frais` (flag: bypass cache) | `refresh` | `api/home/kit.py` (`home_shortcuts`, re-exported by `api/home/__init__.py`) |
| `passage` | `pass` (one refresh run) | `refresh.py` |
| `vite` (sondage), `lancé` | `fastPollUntil`, `lastLaunchAt` | `10-system.js` (`SYS_STATE`) |
| `allure facile`, `cœur facile` | `easy pace`, `easy heart rate` | `build/health/easy_hr.py` |
| `morceaux` (d'une séance) | `pieces` | `build/health/shared.py` (`merge_session_pieces`) |
| `compos` | `lineups` | `build/health/sports_betting.py` |
| `soirée` (MMA) | `event` | `build/health/sports_agenda.py` |
| `exposant` | `exponent` | `build/health/running.py` (`TEN_KM_EXPONENT`) |
| `coupée` | `cut short` | `build/health/running.py` |
| `paris` (sportifs) | `betting` | `build/health/sports_betting.py` |
| `teinte` | `tint` | `build/health/treatments.py` |
| `gris` (nuit sans valeur) | `grey` | `03c-cardio-dossier.js` (`CARDIO_GREY_NIGHT_TEXTS`) |
| `rien` (texte d'un jour vide), `suite` (après le jour) | `emptyText`, `afterDay` | `01a-items-agenda.js` (`AgendaOptions`) |
| `lire` (batteries read live) | `read_batteries` | `server.py` (`read_batteries`, ex `batteries_lire`), `collectors/batteries.py` |
| `titulaires` | `starters` | `collectors/sports/lineups/model.py` (`STARTING_ELEVEN`) |
| `sortie` (résultat d'une fonction) | `output`, `result` | `collectors/lineups.py` (`result`) |
| `attente` (liste en attente) | `pending` | `collectors/sports/lineups/text.py` (`parse_absence_list`) |
| `erreurs` (liste du passage) | `errors` | `collectors/lineups.py` (`main`) |
| `incident` | `incident` (a recovered source failure in `incidents.json`) | `collectors/shared/incident_log.py` |
| `repli` | `fallback` | `collectors/*` |
| `lecture` (du jour) | `reading` | `write_brief_parts/generated_text.py` (`write_reading`), `write_brief_parts/fallbacks.py` |
| `tri` (des mails) | `triage` | `write_brief_parts/mail_pipeline.py` (`_model_triage`), `write_brief_parts/prompts.py` |
| `geste` | `gesture` | `write_brief_parts/shapes.py` (`MailTriage`) |
| `relance` | `reminder` | `write_brief_parts/mail_pipeline.py`, `build_pipeline/inbox.py` |
| `colis` | `parcel` | `write_brief_parts/mail_rules.py` |
| `repli` | `fallback` | `write_brief_parts/generated_text.py` (`daily_text`) |
| `verrou` | `lock` | `write_brief.py` (`acquire_lock`) |
| `rédaction` | `writing` | `write_brief.py` |
| `écartés` | `discarded` | `write_brief_parts/mail_pipeline.py` (`inbox_items`) |
| `série` (de relances) | `series` | `write_brief_parts/mail_pipeline.py` (`_group_mail_series`) |
| `relevé` | `read, snapshot` | `build_pipeline/inbox.py` (`direct_mail_note`) |
| `feu` (du jour) | `light` (traffic light) | `build/pacing/view.py` (`_light_kpi`), `build/pacing/__init__.py` (`_LIGHT_ADVICE`) |
| `chargée` (journée) | `heavy` (day) | `build/pacing/trends.py` (`_opens_window`) |
| `nuit calculée`, `repères de la nuit` | `calculated night`, `night markers` | `build/pacing/night.py` (`CALCULATED_NIGHT_STATES`), `build/pacing/__init__.py` (`classify_night`) |
| `bases` (de la nuit) | `baselines` | `build/pacing/night.py` (`night_baselines`) |
| `coucher` | `bedtime` | `build/pacing/night.py` (`bedtime_body_battery`) |
| `réveil` | `wake-up` | `build/pacing/labels.py` (`until_wake_label`) |
| `reclassement` | `category override` | `build/budget/bank.py` (`category_overrides`) |
| `prélevé en` (mois) | `debited in` | `build/budget/tracking/state.py` (`is_debited_in`, re-exported by `build/budget/tracking/__init__.py`) |
| `mensuel depuis` | `monthly recurrence since` | `build/budget/bank.py` (`monthly_recurrence_since`) |
| `couleurs` (budget, données) | `colors` | `build/budget/bank.py` (`BUDGET_COLORS`, `DATA_COLORS`, re-exported by `build/budget/finances.py` for `build/health/*`) |
| `pays`, `villes` (traduits) | `countries`, `cities` (`*_EN_TO_FR`) | `build/health/sports_logos.py` |
| `rituel` | `ritual` | `build/calendar/today.py` (`TodayRitual`) |
| `tâches de la semaine` | `week tasks` | `build/calendar/__init__.py` (`week_tasks`; the JSON key `taches_semaine` stays) |
| `série` (d'un graphique) | `dataSeries` (JS locals), `series` (Python attribute; the wire keys `series` and `serie` stay) | `00-charts.js`, `01e-analysis-charts.js`, `build/health/program_models.py` (`LatestRunBlock.series`) |
| `ton`, `tons` | `tone`, `tones` (the wire key `ton` and the `data-ton` attribute stay) | `core/models.py` (`AnalysisPoint.tone`), `build/health/sport_models.py` (`BetsHeader.tone`), `01d-bank-tables-bets.js` (`BET_TONES`), `03c-cardio-dossier.js` (`CARDIO_TONES`) |
| `sonder` | `probe` | `03-nav.js` (`navLiveProbe`, `PROBE_POLL_MS`), `api/home/kit.py` (`is_accessory_online(probe)`, `TCP_PROBE_TIMEOUT_SECONDS`; the config key `sondes_reseau` stays) |
| `soi` (version en attente qui suit une modification de la page) | `self` (the waiting state `'self'`) | `03-nav.js` (`navLiveProbe`, `RK_LAST_SELF_EDIT_MS`) |
| `immobilier` | `real estate` | `build/wealth/__init__.py` (`real_estate`, `real_estate_net`; the config key `immobilier` stays) |
| `exo`, `exos` | `exercise`, `exercises` (the wire key `exos` stays) | `build/health/strength.py`, `03e-running.js`, `03f-records-strength.js` |
| `court` (libellé) | `short` (label flag) | `build/pacing/labels.py` (`relative_day_label`, `until_wake_label`; the wire key `court` of a medicine stays) |
| `banque` (section du jour) | `bank section` | `write_brief_parts/bank_section.py` (`build_bank_section`, `BankSection`), `build_pipeline/bank.py` (`bank_section`; the `jour.json` key `banque` stays) |
| `rotation muscu`, `rotation course` | `strength rotation`, `run rotation` | `build/health/workout_cards.py` (`strength_rotation`, `run_rotation`; the config keys `rotation.muscu` and `rotation.course` stay) |
| `départ` (d'une récurrence) | `first_date` (first occurrence of a recurring event) | `collectors/agenda.py` (`_daily`, `_weekly`) |

### Splitting a module that tests patch (Python, wave 2)

A module split keeps the original file as a facade, so every import and every `mock.patch` of the old path keeps working. A patch must target the module whose code looks the name up, and that decides what stays in the facade.

- **`build/`.** The facade keeps every function that reads a store, the configuration or the clock (the names the tests patch there), the state holder and the orchestrators that assemble the tab; the moved modules read no store file: they receive the data as parameters and read at most the shared `CONFIG` and `DAY_DATA` dicts of `build/context.py`. The facade imports the moved names back and lists in `__all__` those it only passes on to other modules or to the tests (`build/budget/tracking/__init__.py`: `is_debited_in` for `build/budget/finances.py`); a name the facade calls itself needs no entry (`build/wealth/__init__.py` has no `__all__`). A moved module that logs keeps the facade's logger name (`logging.getLogger("build.calendar")` in `week.py` and `today.py`), so the log lines do not change. A test that calls a moved function directly, without patching around it, imports it from its new module (the resting heart rate and weight sections in `tests/test_build_shapes_final.py`).

| Facade (what it keeps) | Moved modules |
|---|---|
| `build/calendar/__init__.py`: readers of stores and configuration (`CONFIG`, `DAY_DATA`, `WEB_DATA`, `store_path`, `mma_agenda_evenings`) | `grid.py`, `week.py`, `today.py` |
| `build/pacing/__init__.py`: store and clock readers (`store_path`, `paris_now`, `pacing_cfg`, `cached_pacing_state`, `read_pacing_journal`, the Garmin and treatment readers), the state holder, `classify_night` (it reads `paris_now`), the orchestrators | `rules.py`, `labels.py`, `night.py`, `trends.py`, `view.py` |
| `build/wealth/__init__.py`: readers of configuration, day and stores (`CONFIG`, `DAY_DATA`, `store_path`, `date_fr`) | `formatting.py`, `car_loan.py`, `mortgage.py`, `overview.py` |
| `build/groceries/__init__.py`: store readers (`store_path`), the tab assembly | `aisles.py`, `boxes.py`, `drive.py`, `meals.py` |
| `build/budget/tracking/__init__.py`: store readers and writers (`ROOT`, `recognized_merchants`), the tab assembly | `state.py`, `week.py`, `views.py` |
| `build/health/theme_health.py`: store readers and the other health builders the tests patch there | `health_window.py`, `health_daily.py`, `health_training.py`, `health_extras.py` |

- **`api/`, `panels/`, `tools/`, `collectors/`.** `api/home/__init__.py` re-exports `home_car`, `home_batteries`, `home_kit`, `home_tv_wishes` (cross-module calls go through the owner module, e.g. `home_car.car_state()`); `panels/system/__init__.py` keeps the orchestrator (`_collect`, `state`, `start`) and imports the leaf readers by name from `system_shared/units/runs/activity/resources`; `tools/capture.py` re-exports `capture_demo`. The lineups and football collectors put their outside-world calls (HTTP, clock, files, local model) in a seam module, `collectors/sports/lineups/seams.py` and `collectors/sports/football/seams.py`, which the tests patch.

### Pacing state without a global

- **Context.** `build/pacing/__init__.py` kept the day's computed state in a module global (`PACING`) set as a side effect of `etat_pacing()` and read by the health builders.
- **Decision.** `compute_pacing_state(today)` is the computation (no side effect); `refresh_pacing_state()` computes it for today and registers it in a small holder; `cached_pacing_state()` reads it; `reset_pacing_state()` empties it between two builds. No `global` statement remains. Today still comes from `datetime.date.today()` (not `core/clock.py`): the characterization tests patch `datetime.date`, and moving to `paris_today()` would change the result on a host that is not set to Europe/Paris.
- **Unreadable stores.** `build/store_incidents.py` queues an incident (source, step, cause) when a data store exists but cannot be parsed; a missing store keeps its silent fallback.

### One folder per domain in `build/`

- **Context.** The owner asked for one folder per domain instead of long flat directories of prefixed files (`calendar_*.py`, `pacing_*.py`, `wealth_*.py`…).
- **Decision.** A bounded context of more than one module is a package of `build/`: `calendar/`, `pacing/`, `groceries/`, `wealth/`, `budget/` (with `budget/tracking/`) and `admin/`, next to `health/`. A facade becomes its package's `__init__.py` with the same content, so its import path, its re-exports and the names the tests patch there (`build.calendar.store_path`) do not change; its parts lose the prefix of the context (`calendar/grid.py`, `pacing/night.py`). A package whose modules are siblings rather than the parts of one facade keeps an empty `__init__.py` (`budget/`, `admin/`): importing one of its modules imports only what that module imports, as when the modules were flat (the tests that stub `build.context` before importing `admin/tiles.py` rely on it). The files moved with `git mv`, their content unchanged except imports and docstrings.
- **Kept at the root, on purpose.** The plumbing every package imports (`context.py`, `formatters.py`, `wire_fields.py`, `store_incidents.py`), the page output shared by `build_site.py`, `build_pipeline/`, `budget/bank.py` and `tools/capture.py` (`assemble.py`, `publishing.py`), the single-module contexts (`files.py`, `freelance.py`, `mail_reading.py`) and the compatibility facade `health_fitness.py`. Moving them would rename about a hundred imports and the `sys.modules["build.context"]` stubs of the tests without grouping anything, and `assemble.py` logs under `__name__`, which a move would change in the log lines.
- **Names.** Importing a submodule sets it as an attribute of its package, that is a global of the facade: no submodule is named like a builtin or a global of its facade (the formatting helpers of the loans are `wealth/formatting.py`, not `format.py`). `build.calendar` keeps its name although the standard library has a `calendar`: every import of the repository is absolute.
- **Entry points.** No script started by path moved; `tests/test_entry_points.py` checks the paths that `refresh.py` and the scripts of a server start.

### One package per domain in `collectors/`

- **Context.** The owner asked for one folder per domain instead of long flat folders of prefixed files (`betting_*`, `football_*`, `lineups_*`, `tv_schedule_*` in `collectors/`).
- **Decision.** The entry scripts stay flat in `collectors/` with their name and command line: `refresh.py` starts every step of its `PLAN` by path, and the scripts of a server start `collectors/batteries.py` the same way (`tests/test_entry_points.py` checks every such path). Their parts move into one package per collector, without the prefix: `collectors/sports/football/` (`seams`, `model`, `logos`, `bleus_f1`, `mma`), `collectors/sports/lineups/` (`seams`, `model`, `official`, `press`, `text`), `collectors/sports/tv_schedule/` (`model`, `parsing`, `calendars`, `filters`, `grid`); the helper every collector shares is `collectors/shared/incident_log.py`. A module cannot sit next to a package of the same name, so the packages live under `collectors/sports/` and `collectors/football.py` (like `lineups.py`, `tv_schedule.py`) stays the place to import from.
- **Names.** A collector started by path has `collectors/` first on `sys.path`, so no file or package of that folder is named like a standard-library module (`tests/test_collectors_start.py` checks both); inside a package the names stay clear of the standard library too. The outside-world seams the tests patch keep a single module per collector, `seams.py`.

### Component options in English

- **Context.** rkButton and rkListRow, the two most used components, took the design system's French option names, and rkListRow six positional parameters (`rkListRow(pic, titre, sous, droite, ouvrir, options)`).
- **Decision.** `rkListRow({ picture, title, subtitle, trailing, onOpen, logo, tone, subject, tint, className, body })` and `rkButton(label, { primary, href, target, type, ariaLabel, disabled, round, mini, icon, confirm, onClick })`. Option names: `ton` → `tone`, `sujet` → `subject`, `teinte` → `tint`, `cls` → `className`, `corps` → `body`; `bleu` and `plein` → `primary`, `lien` → `href`, `cible` → `target`, `label` → `ariaLabel`, `desactive` → `disabled`, `rond` → `round`, `icone` → `icon`, `confirmer` → `confirm`, `clic` → `onClick`. The CSS classes (`.rk-btn.bleu`, `.rond`) and data attributes (`data-ton`, `data-sujet`) they write do not change.

### HTTP routes in English

- **Context.** The routes were the last French names of the code. The page, a page left open on the phone and other programs all call them, so a one-sided rename is a silent 404.
- **Decision.** The server and the page only know the English names. `api/route_aliases.py` renames the old ones once per request, before the access checks, and logs each caller once a day (`legacy route … called by …` in the journal of the server). `tests/test_route_aliases.py` pins the table, the routes the page calls and those the other repositories call.
- **Not renamed.** The screen ids (`#systeme`, `#maison`: the `theme.id` wire key, also stored by the browser), the query parameters and JSON keys (wire keys), the message types of the Mac relay (`liste`, `etats`, `lancer`: a file protocol, not HTTP), the folders under `data/cache/`, and `/emprunt`, which is only a redirect kept for old bookmarks.
- **Next.** The other repositories move to the English names, then `api/route_aliases.py` is removed once the journal has stayed silent for several days.

| Old route | Route |
| --- | --- |
| `/etat` | `/status` |
| `/actualiser` | `/refresh` |
| `/actualisations` | `/refresh-runs` |
| `/coche` | `/tick` |
| `/coches` | `/ticks` |
| `/taches` | `/tasks` |
| `/contexte` | `/context` |
| `/maison` | `/home` |
| `/maison/etat` | `/home/state` |
| `/mode-jeu` | `/game-mode` |
| `/voiture` | `/car` |
| `/voiture/carnet` | `/car/logbook` |
| `/deplacements` | `/trips` |
| `/deplacements/jour` | `/trips/day` |
| `/deplacements/import` | `/trips/import` |
| `/systeme` | `/system` |
| `/systeme/activite` | `/system/activity` |
| `/systeme/activite/jour` | `/system/activity/day` |
| `/systeme/activite/groupe` | `/system/activity/group` |
| `/systeme/lancer` | `/system/run` |
| `/systeme/agent-cloud` | `/system/cloud-agent` |
| `/systeme/reconnexion` | `/system/sign-in` |
| `/problemes` | `/problems` |
| `/notifications/groupe` | `/notifications/group` |
| `/musique` | `/music` |
| `/musique/lecture` | `/music/now-playing` |
| `/musique/likes` | `/music/likes` |
| `/musique/commande` | `/music/command` |
| `/musique/ajouter` | `/music/add` |
| `/musique/liker` | `/music/like` |
| `/musique/ecarter` | `/music/dismiss` |
| `/musique/genre` | `/music/genre` |
| `/tv-souhait` | `/tv-wish` |
| `/tv-souhaits` | `/tv-wishes` |
| `/seance-semaine` | `/weekly-workout` |
| `/traitements` | `/treatments` |
| `/budget-enveloppe` | `/budget-envelope` |
| `/depense-report` | `/expense-deferral` |
| `/depense-masque` | `/expense-visibility` |
| `/depense-categorie` | `/expense-category` |
| `/depense-remboursement` | `/expense-refund` |
| `/systeme/reconnexion/` | `/system/sign-in/` |
| `/papiers/` | `/documents/` |
| `/exercices/` | `/exercises/` |
| `/logos-entreprises/` | `/company-logos/` |
| `/cartes/` | `/map-tiles/` |
| `/bureau/` | `/office/` |

### « Discuter »: a model with no tool, run by the page server

- It runs under the account of the page server, never under one of a coding agent, which can put code in production and must not read this data.
- The owner agreed to send their health and money data to Claude, and to Claude only: no fallback to another provider at the usage limit. No local model in this first step.
- No tool and no web search: what it reads (figures, cards, later mails) could carry an instruction, and private data next to a tool that reaches outside is a leak waiting to happen. It proposes, the owner does.
- Not `claude --resume`: it keeps the conversation outside `data/`. Each question carries the latest exchanges instead.
- The memory card is one free text, pasted as is, in the nightly backup; conversations are not backed up and leave 30 days after their last message.
- Actions: the model writes a proposal, the server runs the form the owner validated. The model keeps zero tool, so a mail title or a page can at worst fill a form somebody reads. Task, appointment, memory card line and draft ticket only; money, messages, treatments and workouts stay out.

### The program names nobody

One program serves everybody: a Dashboard is made somebody's only by their data and their settings. Two programs, one for
its first owner and one for the others, would drift apart.

What stood in the way was in the code: a car contract with its phone numbers, banks, a city, a calendar address, a
football club, machine names. They moved to `config/owner.json` and `config/car-contract.json`. Their own files, because
`routine-config.json` is never replaced by a deployment. The defaults are neutral, so that a missing key never shows
somebody else's name. The rules of the chat about effort do not depend on them: an unreadable file must not lift them.

### The admin screens are a module

An installation can follow the public program and add what cannot be shared, its admin screens first. The program
therefore knows no module: it asks `core/addons.py` for screens, routes and actions (`create_ticket`,
`start_unit`, `recent_notifications`), and does without when nobody answers. Not a fork: GitHub makes the fork of a
public repository public, and code changed on both sides conflicts at each update. What the home page and the module
both write (`problems-seen.json`) stays in the program, `core/problem_answers.py`: two locks would lose an answer.
The scripts and styles follow the same rule: a module declares its screens to the page (`rkAddScreens`), whose scripts
read none of its names (`tests/test_addons.py`). They keep the rank of their file name among the blocks, because the
order of the styles decides which one wins. A script of the refresh pass can come from a module as well (`steps.py`):
the evening bets are one, since the public program leaves them out. What a module uses beside the program, such as the
notifications of its server, it says in `services.py`, or the settings of the kit would offer to plug in a service that
already works. The build writes it in a file, because the kit never loads the code of the program.
