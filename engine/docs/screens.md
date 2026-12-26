# What each screen shows

Behaviour of the screens that the code does not make obvious. How they are drawn (components, backdrops, colours): [`design-system/DESIGN_SYSTEM.md`](../design-system/DESIGN_SYSTEM.md).

| Screen | Behaviour | Code |
|---|---|---|
| Header, navigation | The header holds the logo, the update time, the temperature and the profile; the section tabs are its second line. On phones a bottom bar opens the four section groups, then the reading view (« Lecture »); the desktop has its own view switch. The gap below the header is the same on every page (14 px on phones, 20 px on desktop) and `theme-color` matches the notch (`#0a0e1f` dark, `#eef2fb` light). | `src/js/core/03-nav.js`, `src/css/blocks/92-tab-bar.css` |
| Any section, phone held sideways | The first card fills the screen (`(orientation: landscape) and (max-height: 500px)`); the rest of the section is below it, the header and the parts just above. Opening a section or laying the phone down lands on that card; holding it upright again goes back to the line that was read. | `src/js/core/04g-stage.js`, `src/css/blocks/94a-stage.css` |
| Stand (« Socle »), any section | A phone lying down and left alone for a minute, or « Socle » in the profile menu of any landscape window: one card on the whole screen. Bureau: Journée, Bourse, Actu, Musique, Maison, the chosen ones taking turns every 30 s, alerts passing over the bar. Voiture: the remote, the next trip (Plans, Waze), the range, « Je rentre ». A swipe goes from one to the other; dark after sunset (`docs/workflows/stand.md`). | `src/js/blocks/14-stand.js`, `14a-stand-desk.js`, `14b-stand-car.js`, `14c-stand-rules.js`, `src/css/blocks/08-stand.css` |
| Argent | Opens on Budget, also when returning from another category. The period sits beside the title of the budget analysis and its controls are inside the card. | `src/js/blocks/01c-budget.js`, `01q-money-halos.js` |
| Traitement | Today's light, the latest dated recovery score and the time without a crash; only the score is inside the ring, and its caption flags an earlier date. The light gives its main reason above seven neutral bars (height and opacity follow the level, a dash marks a missing measurement); details are in the sheet. Steps say yesterday's count explicitly, or « Non relevé ». The recovery chart ends at the latest measured night and breaks at missing readings. Stage counts show the elapsed days once the target is met. Medicine details stay in sheets. | `src/js/blocks/03a1-pacing-overview.js`, `build/pacing/` |
| Santé | Laid out by moment: reading, night, day, weeks. | `src/js/blocks/03g-health-overview.js` |
| Forme | A full-width training reading (it gives the running weather), a strip of figures, the last activity (two arrows swap its map and its figures) beside the run reading, then the week and the follow-up. The programme shows its days as a list, two rows on phones, and the chosen session as ordered steps; a lived day opens on what was done (`activites`). Strength exercises sit beside the muscle diagram; a run marks the heart strongly and the legs lightly. | `src/js/blocks/03d-body-workouts.js`, `03d1-program-day-recap.js`, `03d2-program-anatomy.js` |
| Courses | Two parts, orders and meals. In the Drive card, open the pickup for its receipt, the budget for its breakdown, the calendar or the average basket for the history. | `src/js/blocks/01f1-groceries-overview.js`, `01f-groceries-drive.js` |
| Sport | Bet details scroll sideways to keep the rows compact; on phones the verdict and channel row does too. | `src/js/blocks/01d-bank-tables-bets.js` |
| Actu | The first story beside the reading of the day, then France and Monde. « En direct » adds the dispatches of four newsrooms as they come out (`GET /live/news`, `docs/workflows/live.md`). | `src/js/blocks/02d-news-overview.js`, `02h-live-news.js` |
| Investissement | The portfolio, its lines, the monthly payments and the landmarks. « En direct »: its worth and curve since midnight, the price of each line, the levels crossed today and the business dispatches (`GET /live/markets`). | `src/js/blocks/01k-investments.js`, `02h1-live-markets.js` |
| Voiture | The car over the map of where it is parked, its command tiles (the same top as Télécommande > Voiture), then one card per subject; a stale reading says so. | `src/js/blocks/04a-car-overview.js` |
| Sorties (trips) | The tab and its Gmail collection are off (`TRIPS_ENABLED`); the stored history is kept. | `core/trips_store.py` |

## Bundled brand artwork

- WhatsApp: the green vector of [Simple Icons](https://simpleicons.org/) 16.41.0 (project licence CC0), instead of the low-resolution favicon; the mark stays subject to its owner's terms.
- Apple Health and Apple Messages: app icons from Apple's App Store artwork.
