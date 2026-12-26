# lineups

Gives the match card of the followed club its elevens, probable then official, and the club squad until one can be drawn.

## Inputs
- ESPN public API: next fixture (every 6 h), both rosters, official sheet outside Ligue 1. LFP sheet for Ligue 1.
- Rue des joueurs: the match page, searched in the club's, home, Ligue 1 and football indexes (`RDJ_PAGES`).
- staderennais.com: the squad article, from 36 h before kickoff, on the first two news pages.
- Stade Rennais Online and Ouest-France RSS feeds; the local model reads the eleven announced by an article.
- `config/compos-manuel.json`: an eleven typed by hand, used while its `match_id` is the next match.

## Steps
1. `collectors/lineups.py` (a `refresh.py` step) keeps the state of the next match; a new match resets it.
2. From 36 h before kickoff: rosters (each team on its own), Rue des joueurs, club squad, press.
3. A squad article belongs to the match by the date under its list or, when the club left it out, by the opponent in its
   title and its publication on the match day or the day before.
4. From 100 min before kickoff: the official sheet, which replaces everything else.
5. `build/health/match_lineup.py` (pure) drops an eleven that cannot be drawn: not eleven players, a system without ten
   outfield places, more than one open place, or an eleven the known squad contradicts.
6. `apply_lineups` (`build/health/sports_betting.py`) puts the result on the match card.

## Outputs
- `data/stores/compos.json`: `match`, `effectifs`, `rdj`, `groupe` (`joueurs`, and `lignes` when the article separates
  the four lines), `probable`, `officielle`, `precedent`, `erreurs`. Also read by `write_brief_parts/`.
- Wire key `compos` of the `match` block: `domicile` / `exterieur` with `joueurs` and `systeme`, or `groupe`
  (`[{libelle, joueurs}]`, `SquadLine`) for the club without an eleven.
- The page draws the pitch only with an eleven, half of it when a single one is known, else the squad by position.

## Failures
- A source down or changed: its message goes to `erreurs` and to the step's log line; the others carry on.
- No eleven and no squad: no lineups card, even with a pre-match reading or links; the match poster fills its frame.

## Tests
- `tests/test_collector_lineups.py`, `tests/test_lineups_official_sheet.py`, `tests/test_match_lineup.py`.
