# dated-tasks

One-off tasks with a day, the shopping reminder and its list among them, planned and moved from the page or from
Google Tasks.

## Inputs
- `taches_semaine.items` of `config/routine-config.json`: `cle`, `libelle`, `jusqua_fait`, `echeance` (the day),
  `a_partir_du` (its Monday), `liste` (products, at most 80).
- `POST /tasks` (`api/write/__init__.py`): `ajouter` with `echeance` and `liste`, `deplacer` `{cle, vers}` (`vers`
  null: no day), `supprimer`.
- Google's default task list, through `core/google_tasks.py`.
- `data/stores/taches-google.json`: each link keeps `echeance`, the date Google last had.

## Steps
1. « Planifier » on « Ta liste Carrefour » opens a sheet with the ticked products and a day, and adds the task.
2. The build shows the task on its day (`_add_week_task_markers`, `build/calendar/week.py`) and, in its week, in
   « Tâches ». A weekly task has no day.
3. Dragging it to a day (`src/js/blocks/02g-reminder-days.js`) shows the change at once, then sends `deplacer`.
4. The sync compares both dates with the link's: the side that changed wins. The list is written once, in the notes.

## Outputs
- `config/routine-config.json`, the Google task (`due`, `notes`), and the ticks of the products
  (`perso:liste:<cle>:<product>`, shared between devices).

## Failures
- A refused change puts the page back and says why. Google unreachable: an incident, then the next pass sends the date.

## Tests
- `tests/test_api_write_routes.py`, `tests/test_google_tasks.py`, `tests/test_dated_tasks.py`, `tests/test_day_drag_js.py`.
