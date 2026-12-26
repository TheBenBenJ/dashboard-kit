# stand

The « Socle »: a phone left alone on its stand shows one large screen, for the desk or for the car.

## Inputs
- The page's own data (`briefs[0]`): `meteo_du_lieu`, the agenda of « À traiter », `journee.priorites`, `taches_semaine`, `chiffres`. No request for the day card.
- `GET /live/alerts`, `/live/news`, `/live/markets` (`live.md`), `/music/now-playing` and `/music/likes`, `/car`, `/home` (`home-remote.md`).
- `config/stand.json`: `bureau`, the accessories of the « Maison » card; `retour`, the lamps « Je rentre » lights. Names as the Home app writes them.
- The choices of the device (`localStorage` `rk:socle`: face, cards that take turns, alerts, automatic opening). They are never sent.

## Steps
1. `rkBindStand` (`src/js/blocks/14-stand.js`) counts a minute without input on a phone held sideways, then opens the stand, unless a sheet, a menu, a field or an « En direct » part is on screen. « Socle » in the profile menu opens it at once.
2. A face is built when it is shown and leaves the page with all its readings when the other one takes its place. On the desk, a hidden card reads nothing, except the music, whose state says whether it joins the round.
3. Desk (`14a-stand-desk.js`): the chosen cards take turns every 30 s, two minutes after the last touch; once a minute the alerts are read, and the new ones pass over the bar for 9 s each; a break is suggested after 50 minutes.
4. `panels/live.py` gathers the alerts; `core/live_alerts.py` keeps the last quarter of an hour of the notifications that were sent, the market events and the dispatches (six at most). Pure.
5. Car (`14b-stand-car.js`): the next appointment with a place, within 36 h; the range of the last reading of the car; the forecast **of the town of the settings** at the time of the appointment (locating the address would send it to a third party). Nothing moves nor passes there.
6. Behind the day card, `14d-stand-sky.js` paints the sky of the hour: `semaine.meteo.heures` (WMO code of the nearest hour), else the words of the day, lit by the hours of the sun. Layers painted once on a canvas and moved by `08a-stand-sky.css`; removed as soon as another card or the car is shown.
7. What is decided (next appointment, wording, light, sky, round) is pure, in `14c-stand-rules.js`.

## Outputs
- `GET /live/alerts`: `alertes`, a list of `LiveAlert` (`id`, `genre`, `titre`, `detail`, `publie`, `evenement`). `GET /home` adds `socle` (`StandHome`). Nothing is stored on the server.
- Under the finger only: `POST /home` (one shortcut per lamp), `/music/command`, `/music/like`, `/game-mode` (two touches). Plans and Waze receive the place of the appointment when their button is pressed, never before.
- Dark theme after sunset, given back on closing; the screen fades too, in the car at once, on the desk after 22:00. The phone stays lit (Screen Wake Lock) up to four hours after the last touch.

## Failures
- A source of alerts that fails leaves the others; a failed reading waits for the next minute.
- No answer from the house: « Je rentre » does not show, the « Maison » card keeps the computer and the music. A lamp that does not answer: « La maison ne répond pas ».
- A new version of the page reloads it: the stand comes back by itself (`sessionStorage`).

## Tests
- `tests/test_stand.py`, offline.
