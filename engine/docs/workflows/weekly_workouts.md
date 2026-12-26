# weekly_workouts

Keeps one Google Calendar event per program session of the current week, follows the owner's moves and deletions in
Google, and leaves no copy behind.

## Inputs
- `data/stores/seances-semaine-plan.json`, written by the build (`build/health/workouts.py`, `sport_program`):
  `semaine`, `plan` (`{weekday: name}`, moves applied) and `faites` (`{name: date}`, sessions Strava saw done on
  another day, from `core.weekly_workouts.sessions_done_elsewhere`).
- The plan's `remplacees` lists programme sessions replaced by a soccer event. Their marked Google copies are
  removed even when their planned day has passed, and the Agenda grid hides them during that week.
- The plan's `enregistrees` lists the `[date, category]` the watch or Strava recorded over the last 8 weeks, so a
  session known to the watch alone keeps its event.
- `data/stores/seances-semaine.json`: per week and session, `jour` (moved to), `uid` (event followed), `retiree`.
- `data/stores/seances-strava.json`: Strava sessions (`depuis`, `releve_le`, `seances`), paired with
  `config/programme-sport.json` session categories (`muscu` / `cardio`), to spot past Dashboard events not matched by
  Strava.
- Google Calendar API, write calendar `agenda.calendrier_ecriture` of `config/routine-config.json`, through
  `core/google_api.py` (OAuth on the server): one listing per pass (the current week, plus up to 8 past weeks when
  Strava coverage is fresh), then one call per write.

## Steps
1. Skip the pass when the plan file is not this week's.
2. List the week's live events; the Dashboard's carry `extendedProperties.private.dashboardSeance = "<week>|<name>"`.
3. For each session not removed: with a followed event, Google wins (moved in the week: `jour`; deleted or moved out:
   `retiree`, unless a Dashboard copy is left, which takes over); without one, adopt the owner's own all-day event of
   that name on the day, else a Dashboard copy (moved to the day), else create it from today on. Every other
   Dashboard copy of the session is deleted.
4. A session in `faites`: the owner's own event of it on that day wins and the Dashboard's is deleted; else the
   Dashboard's moves there (`jour`); that day holding another session, a coming event is deleted (`retiree`).
5. Dashboard events of this week whose session left the plan or was removed are deleted from today on.
6. Past events the Dashboard created or follows (`day < today`, up to `WEEKS_KEPT` weeks back) covered by a Strava fetch made after their day
   ended (`depuis <= day < releve_le`) and matched by neither Strava nor the watch in the same category on that day are deleted
   (dropping `uid` in `seances-semaine.json` without marking `retiree`). The owner's other events, and a followed one they
   renamed since, are never deleted.
7. Pure parts (`sessions_done_elsewhere`, `_effective_days`, `_done_dates`, `_StravaCoverage`) take dates and data only.

8. From the page (`POST /weekly-workout`, `src/js/blocks/03d3-program-planning.js`): `deplacer`, `retirer`, and
   `planifier` (`core/workout_planning.py`), which adds a session of the programme or an activity already done
   (`choix` of the plan) to a free day from today to Sunday. It is stored with `ajoutee`, `cat` and, for a repeat
   (« Full body 2 »), `base`; a missed session is moved, not doubled. `state_lock` keeps a page change and a pass apart.
9. The build adds these sessions to the week (`build/health/planned_sessions.py`).

## Outputs
- Google events of the write calendar (all-day, transparent, no reminder).
- `data/stores/seances-semaine.json`, read back by the build (`apply_moves`) and by `api/write` (moves, removals).
- The Agenda grid keeps its past days frozen, so the build filters it (`build/calendar/workout_filter.py`): a
  programme session removed from its week is never shown, and a past one only when the watch recorded a workout of its
  category that day (Health, Strava, Garmin or strength log).
- The program week of the Forme tab follows the same rule (`_drop_unrecorded_past`), and a session removed or
  replaced is never read back from its calendar copy (`_sessions_out_of_week`). « Tes séances » ignores the copies of
  the program's sessions since `plan_depuis`.
- One stdout line for `refresh.py`: `séances de la semaine : N changement(s)`.

## Failures
- Google unreachable or no consent: an `agenda` incident in `data/logs/incidents.json`, the page keeps its plan; the
  next pass resumes. A move that failed in Google keeps the move on the page and the next pass moves the event.
- When an explicit removal fails, the tracked event ID is retained and deletion is retried on the next pass.
- Automatic cleanup deletes only events the Dashboard marked or follows. An explicit removal also deletes the tracked event,
  including an event previously adopted from the owner's calendar.

## Tests
- `tests/test_weekly_workouts.py`, `tests/test_core_weekly_workouts.py`, `tests/test_unrecorded_workouts.py`,
  `tests/test_workout_planning.py`.
