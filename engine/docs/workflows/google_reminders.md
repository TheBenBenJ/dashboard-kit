# google_reminders

Keeps the home « Rappels » card and a « Rappels » list of Google Tasks in step, both ways. The week's
tasks have their own sync with Google's default list (`core/google_tasks.py`); the separate list keeps either sync
from adopting the other's tasks.

## Inputs
- `data/output/brief-data.json`: `tuiles` of the first brief (the card), and the brief's `items` blocks to find a mail
  line's key (`cle`, else `id`, as `navTodoItemKey` does). Parsed again only when the file changes.
- The page's ticks, read by `api/reminders_sync.py`: shared ticks `perso:<date>:afaire:<key>` (standalone lines; `<key>` is the
  tile's `cle` when its title changes during the day, as a market alert's percentage, else its title),
  `mails.traites` of `config/routine-config.json` (mail lines), `fait` of the tile from `traitements.json` (treatment
  reminders).
- Google Tasks API (token `google_taches_jeton`, as `core/google_tasks.py`): the « Rappels » list (found by title or
  created), then its tasks changed since the last pass (`updatedMin`, deleted and completed ones included).
- `data/stores/rappels-google.json`: `liste` (Google list id), `depuis` (last pass), `liens` by line key
  (`id`, `fait`, `jour`, `applique`).

## Steps
1. No token or no built page: nothing happens.
2. Google's changes first: a linked task completed, reopened or deleted (deleted counts as done) ticks the line on the
   page, and the page's reading of that line is ignored for 15 minutes while the page is rebuilt.
3. Each line of the card: without a task, create it (title, reason as notes, completed if ticked); ticked or unticked
   on the page since the last pass, tick it in Google. A standalone tick holds one day: a line still done in Google is
   ticked again on the next day's page.
4. A line gone from the card deletes its task.
5. A tick brought to the page schedules a rebuild (`Rappels Google`).

6. A line moved to another day on the page (`perso:report:<key>` = the day, shared tick) is only hidden there until
   that day: its Google task stays open. A treatment reminder cannot be moved.

## Outputs
- Google Tasks list « Rappels ».
- Page ticks: shared ticks in `data/stores/coches-partagees.json`, `mails.traites`, `traitements.json`.
- `data/stores/rappels-google.json`.

## Failures
- A Google or store error stops the pass and goes to `data/logs/incidents.json` (category `taches`, « Rappels Google :
  … »), never to the page; the next pass, a minute later, starts again from `depuis`.
- An action refused with 404/410 (task gone meanwhile) drops the link: the task is recreated if the line remains.

## Tests
- `tests/test_google_reminders.py`
- `tests/test_market_reminder_tick.py`
