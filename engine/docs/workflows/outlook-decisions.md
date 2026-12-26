# outlook-decisions

Lets the owner delete or keep an Outlook mail to check from its sheet, without opening Outlook. The Outlook pass
(repository `outlook-spam-sorter`) alone holds the mailbox's grant: the page only leaves it a request.

## Inputs

- `POST /outlook-decision` `{"cle": "<folder>:<uid>", "decision": "supprimer" | "garder"}`, from the sheet of a mail
  (`src/js/blocks/05b-todo-sheets.js`); the key is the mail's `key` in the tile (`build/admin/tiles.py`).
- `a-faire-etat.json`, part `outlook`: the sender and the subject the last build bound to that key.
- The folder of the pass's state (`outlook_state_folder`), on the host that runs the pass.

## Steps

1. `build_request` (pure, `core/outlook_decisions.py`) refuses a mail that no longer waits and an unknown choice.
2. `leave_request` writes `decisions/<id>.json` (mode 600): folder, UID, sender, subject, `delete` or `keep`.
3. `wait_for_answer` (`api/write/outlook.py`) starts `outlook-sorting.service`, which only starts
   on request, and reads `decisions/<id>.result.json` every second, 25 seconds at most.
4. The pass reads the mail's sender and subject again, then moves it to Deleted Items (kept 30 days), or deposits it into
   Gmail and archives it. It answers once its list of waiting mails is up to date.

## Outputs

- `{"ok": true, "etat": "fait" | "absent" | "attente"}`: moved, already gone, or left to the hourly pass.
- A rebuild of the page (« Mail Outlook trié »), whose tile no longer counts the mail.

## Failures

- The mail is not the one the sheet showed, or Gmail refuses it: nothing moves, 409, the sheet says why.
- The pass cannot start, or does not answer in time: `attente`; the hourly pass applies the request, and drops it after a
  day.

## Tests

`tests/test_outlook_decisions.py` (request, route), `tests/todo_sheets.cjs` (sheet); the pass's side in `tests.py` of
`outlook-spam-sorter`.
