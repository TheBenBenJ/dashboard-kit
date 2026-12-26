# live

The « En direct » parts of Actu and Investissement: what comes out is added to the page while somebody watches it.

## Inputs
- The RSS feeds of `config/live-feeds.json` (threads `actu` and `economie`), public, without account.
- Yahoo Finance `v8/finance/spark`, public: every symbol of `finances.lignes` and `finances.indices` in one request, five-minute prices of the last session. Paris prices may be late by about 15 minutes; cryptos are not.
- `data/stores/web-data.json`: the history of each line, which says what the holdings of the last statement are worth now (`revalue_portfolio`).
- Rate: a newsroom is asked at most once a minute, Yahoo at most every 15 s, whatever the number of devices, and never when no live part is on screen.

## Steps
1. The page (`src/js/core/04h-live.js`, `02h-live-news.js`, `02h1-live-markets.js`) polls `GET /live/news?fil=…` every 20 s and `GET /live/markets` every 15 s, only while the view is visible, one reading at a time.
2. `panels/live.py` reads the sources through `core/shared_reading.py` (one shared reading, kept for its age).
3. Pure: `core/rss.py` parses a feed; `core/live_news.py` merges the newsrooms, drops what is older than a day and keeps one copy of a story told twice; `core/live_markets.py` draws the portfolio's curve since midnight and works the events out of the curves (a level crossed for the first time today, the opening and the closing of an index).
4. The page adds the new rows at the top, marks them for a few seconds and rewrites the figures in place. On the phone's stand it also keeps the screen lit (Screen Wake Lock); the « Socle » borrows both views (`stand.md`).

5. « Portefeuille » (Investissement) and « Bilan » (Patrimoine) follow the same route at the same pace (`02h2-live-worth.js`): total, gain, lines and net worth are rewritten in place. `placements` counts every held line, one without a live price at its last collected one.

## Outputs
- `GET /live/news`: `LiveNews` (`lu_a`, `depeches`). `GET /live/markets`: `LiveMarkets` (`valeur`, `jour`, `courbe`, `lignes`, `reperes`, `evenements`…). Private server only; nothing is stored.
- `build/live_part.py` adds the two parts and the empty `en_direct` block to both tabs, and removes them from the published pages.

## Failures
- A source that fails keeps its last contents for 15 minutes and is written once in `incidents.json` (category `direct`); the other newsrooms still fill the thread. When nothing is left the route answers `erreur`, and after three failed readings (one when nothing was read yet) the badge says « Lecture interrompue »; what was shown stays.
- A request that never ends (a phone waking up, a network that changes) is dropped after 10 seconds and sent again: a view never waits for a lost request. After a failure the next reading comes within 4 seconds.

## Tests
- `tests/test_live.py`, offline.
