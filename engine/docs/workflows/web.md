# web

Collects the public web data of the page without any account: market quotes, news and sport feeds, weather, TV guide.

## Inputs
- `config/routine-config.json`: `finances`, `flux`, `meteo` (latitude, longitude, city), `tv`.
- Yahoo Finance (7 or 60 days by 15 minutes, 1 year of daily closes, 5 years of weekly closes), RSS feeds,
  Open-Meteo (7 days, no key), xmltvfr.fr through `collectors/tv_schedule.py`. Plain HTTP, no authentication.
- `data/stores/web-data.json` (last forecast, last histories of each quote) and `data/stores/programme-tv.json`, as fallbacks.

## Steps
1. Quotes, two requests per symbol (1 year, 15-minute prices) and the 5 years once a day; a failure of the year skips the symbol.
   Pure repairs in `core/market_series.py`: a split announced but not applied to the prices is applied (one without
   a usable ratio is ignored), a day listed without a close takes its last intraday price, else the close saved by an
   earlier collection (never one from before a split), else is dropped. The 15-minute read covers 7 days, 60 days
   when a missing close is older than that; 7 days of it are stored.
2. Feeds, one request per URL, optionally dropping imageless items (`images_uniquement`), deduplicated by link and sorted newest first.
   `DEFAULT_FEEDS` holds the feeds read even when the server's own configuration does not name them (`mma`).
   The build then chooses the articles of the wall of Sport with the pure rules of `core/sport_articles.py`: standing pages of
   a club and TV times dropped, followed club first, three days at most, one tile per subject.
3. Weather: `FORECAST_DAYS` days for the home week strip; only the first `HOURLY_FORECAST_DAYS` keep their hours.
   An hour carries whole degrees (`t`, written) and tenths (`t_exact`, drawn by the curve of the home card).
4. TV guide: the live programmes of the followed channels, then every match starting from 22:00 to 08:00 on the ESPN
   scoreboards (`collectors/sports/tv_schedule/night.py`, `NIGHT_LEAGUES`), with the followed channel when the guide
   names it. Tennis and combat sports come from the guide only. The build regroups the days into evenings
   (`core/tv_evenings.py`, pure) for the « Télé » part of Sport.
   A match is one row with all its channels, although the guide writes it in several ways:
   - two channels spell a club differently (« Leeds », « Leeds United »): `matchups.py` compares the names word by
     word, within 15 minutes;
   - a channel only says « Football : Premier League », often from the afternoon of the match on: `naming.py` takes the
     teams from the official scoreboard, when a single match starts at that hour or when the description names both
     teams. Otherwise (multiplex, text that quotes famous clubs at random) the competition stays as the title.
   Over the daily limit (`max_par_jour`), the talk shows leave first: the guide never puts the sport in front of their
   title (« NBA Extra »), and always does for a match without its teams (« Basket-ball : NBA »).

## Outputs
- `data/stores/web-data.json`: `cours` (`Quote`, with its `historique`: `QuoteHistory`, read by
  `build/budget/market_periods.py` for the time scales of Finances: the 5
  years are carried to the last daily close, a line too short for a scale reads « Depuis AAAA » on its card and
  leaves that scale's bars), `flux`,
  `meteo` (`WeatherForecast`, `WeatherDay`, `WeatherHour`), `tv`, `erreurs`.
- `build/budget/portfolio.py` (`revalue_portfolio`) values the portfolio with these quotes: the amounts of
  `finances.lignes` are a statement read on `finances.portefeuille_date`, moved by the price (and exchange rate) change
  since that day. `portfolio_worth` gives the same total to Patrimoine (`build/wealth`), at every refresh. Payments made after the statement only count once a new one is typed in the configuration.
- The forecast reaches the page through `build/calendar` (`semaine.meteo` and `semaine.jours[].meteo`, drawn by
  `src/js/core/03-nav.js` and `02a-weather-glyphs.js`; `meteo_du_lieu`) and the agenda block (`meteo`); `write_brief.py`
  reads it for the summary line.

## Failures
- Each source fails alone: its message goes into `erreurs`, never on the page.
- A 15-minute or 5-year history that fails keeps the saved one (`historique …` in `erreurs`).
- Weather keeps the last successful forecast, the TV guide its last saved file; a day without forecast shows its number
  and its events only.
- A night league that fails is journaled (`tv`) and left out; the guide and the other leagues stay.

## Tests
- `tests/test_tv_night_matches.py`, `tests/test_tv_tab.py`, `tests/test_collector_tv_schedule.py`,
  `tests/test_tv_same_match.py` (one row per match).
- `tests/test_sport_articles.py` (the choice of the articles), `tests/test_build_site.py` (the blocks they become).
- `tests/test_collector_web.py`, `tests/test_market_series.py`, `tests/test_market_periods.py`.
