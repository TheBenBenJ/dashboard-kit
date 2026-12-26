# Dated follow-ups in the home « Rappels »

## Inputs

- `data/stores/follow-ups.json` (`{"follow_ups": [{"date", "text", "todo"}]}`), written by hand and by mail-sorter's bookings routine.
- `data/stores/problems-seen.json`: the ticks (`acks[id].done`).

## Steps

1. The build keeps the entries dated today or before (`core/follow_ups.py`) and adds one « Rappels » tile each.
2. A tick sends `POST /treatments` `{"rappel": "follow-up:…", "fait"}`; the Google Tasks sync uses the same function.
3. `api/write/health.py` records it in `problems-seen.json` and the page is rebuilt.

## Outputs

- Home tiles; a ticked one stays for the rest of its day, then leaves. The admin « Problèmes » list never shows them.

## Failures

- A damaged file: no tile, the failure is logged in the refresh journal. An unknown id is refused (400).
