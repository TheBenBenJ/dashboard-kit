# calendar_colors

Applies the owner's Google Calendar color code (one color per kind of event) to new events and, once per rules version,
to the past six months and the coming year.

## Inputs
- Google Calendar list and event APIs, using the Dashboard OAuth grant and existing calendar.events scope.
- `config/routine-config.json` workout classification rules; `data/stores/google-calendar-colors.json` checkpoint.
- Runs once per server refresh, normally every ten minutes; writable calendars only.

## Steps
1. Save the activation time before the first API call; page through writable calendars.
2. New events: read events updated since each checkpoint, skip those created before activation or already handled.
3. Backfill (until done for the current `RULES_VERSION`): read the window from 183 days ago to 366 days ahead,
   recurring series unexpanded so the series itself is colored.
4. Classify each title (pure, `core/calendar_categories.py`): TV mark or match, health, workout (sport rules), paperwork
   and home, travel, work, outings and family, other. First match wins.
5. Patch only the color, suppressing guest notifications; an event is re-colored only when it has no color or still
   carries the automation's color (recorded per event id). At most 100 backfill patches per pass.

## Outputs
- Event color ids: workout 6 Tangerine, health 4 Flamingo, work 8 Graphite, travel 9 Blueberry, social 10 Basil,
  admin 5 Banana, TV and matches 3 Grape, other 7 Peacock.
- An atomic state in `data/stores/google-calendar-colors.json`: checkpoints, handled ids, the color given to each
  event, refused ids and the backfill version with its finished calendars.
- One journal line per pass: events re-colored, events left for the next pass, count per category.

## Failures
- API errors are logged and recorded as an agenda incident; the next refresh retries without advancing the affected
  checkpoint or marking the backfill done.
- An event Google rejects for good (400, 404) is listed as refused and skipped afterwards.
- Read-only calendars, birthdays, working locations, out-of-office and focus-time events are not modified; a wrong
  category can be corrected by hand and the correction is kept.

## Tests
- `tests/test_calendar_colors.py`: activation, categories, manual changes, retries, backfill window, cap and rules
  version; `tests/test_calendar_categories.py`: the pure rules.
