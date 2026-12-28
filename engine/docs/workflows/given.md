# given

What another program has already read, taken in place of this one's own sources. Run inside dashboard-kit, the person
chooses each service there (any calendar, mailbox, bank, watch or newspaper): one door, `core/given.py`, whatever the
service. On the server nothing is given and every collector reads its own source.

## Inputs
- The folder named by `DASHBOARD_GIVEN`, one JSON object per kind of data; a missing file means « not given », an empty
  list means « given, and empty ». Moments are ISO 8601 with their zone, days are `YYYY-MM-DD`.
  - `calendar.json`: `events` (`title`, `start`, `end`, `all_day`, `place`, `calendar`; the end of a whole day is excluded).
  - `mail.json`: `mails` (`sender`, `address`, `subject`, `received`, `link`).
  - `bank.json`: `accounts` (`bank`, `name`, `balance`, `kind`: current, savings or debt), `balances_day`,
    `transactions` (`id`, `day`, `label`, `amount`, `account`, `category`).
  - `health.json`: `days` (`day`, `steps`, `distance_km`, `active_kcal`, `resting_bpm`, `hrv_ms`, `sleep_minutes`,
    `weight_kg`) and `workouts` (`id`, `name`, `kind`, `start`, `minutes`, `km`, `bpm`, `kcal`, `source`).
  - `weather.json`: `place`, `days` and `hours`, with WMO codes; a service may tell neither the chance of rain nor the
    sunrise. `credits` (`name`, `link`): the services that ask to be named beside the forecast.
  - `ai.json`: `models` (`id`, `name`, optional `domain` of the brand's site), the AIs one can talk with, and `writer`,
    the one that may read the mails and the figures by itself ("" for none). They are asked at `DASHBOARD_AI_URL`, in
    the chat format of `core/local_ai.py`.
  - `treatment.json`: `medicines` (the lines of the list), `pharmacy`, `phone`, `refill_days`, `renewal_days`, and
    `lists` (`id`, `name`), those the page may write in. A change is sent to `DASHBOARD_AROUND_URL` + `/treatment`.
  - `files.json`: `sources`, one per drive (`name`, `files`: `id`, `name`, `folder`, `modified`, `size`, `link`,
    `product`, `starred`); never a content, `link` opens it.
  - `notes.json`: `lists` (`id`, `name`), those the page may write in. The notes themselves may hold a password and are
    never written: they are asked at `DASHBOARD_AROUND_URL` + `/notes`.
  - `home.json`: only that a home is driven there. Its devices (`id`, `name`, `kind`: light, plug, switch, fan, tv or
    lock, `room`, `is_on`, null without an answer) and its scenes (`id`, `name`) are asked at `DASHBOARD_AROUND_URL`.
  - `routines.json`: `answers` (`name`, `text`), what the routines the person wrote there said last, in their order.
  - `news.json`: `articles` (`title`, `summary`, `url`, `published`, `image`, `source`, `section`).
  - `groceries.json`: `mails` (`sender`, `subject`, `received`, `id`, `text`, `link`), the order mails of the shops alone,
    whole, whatever the mailbox: this program reads the orders in them with its own rules.
  - `car.json`: one car, as last read (`name`, `battery` and `fuel` in %, `electric_range`, `fuel_range` and `mileage`
    in km, `plugged`, `charging`, `charge_minutes`, `locked`, `climate`, `temperature`, `battery_health`, `battery_12v`,
    `lat`, `lon`, `read_at`); what its service does not say is left out.

  - `records.json`: what the person imported or wrote as records (« fiches »), one list per part: `wealth`, `car`,
    `groceries`, `medical`. Each has an `id`, a `kind` and its `values`, days as `YYYY-MM-DD`. `settings`,
    by part, holds what was answered beside them (`born`, `every`).

## Steps
1. `refresh.py`: a store is due as soon as what fills it was given again (`STORE_GIVEN`).
2. `collectors/given/<domain>.py` translates, without reading any file or clock (pure).
3. The collector that owns the store writes it, with the same rules as for its own source: `agenda.py` (calendars left
   out, journey times, grid), `gmail.py` (rules of the mails, history of the operations), `strava.py` (sessions and
   histories), `health.py` (measures), `web.py` (weather, articles).
4. `write_brief_parts/news_pipeline.py` keeps the sections the person chose instead of France and Monde.
5. `write_brief_parts/mail_pipeline.py`: what is given is the unread mails, so one that no rule knows is listed as a
   mail to read when no model can judge it, instead of waiting for the model.
6. `build/budget/suggestions.py`, at the start of `build_site.py`: the budget settings marked `propose` (the starting
   ones of `config/example/`) are worked out from the operations: first day followed, monthly amount of each envelope,
   debits that come back every month. A value the person sets loses the mark and stays.

7. `core/chat_models.py`: « Discuter » offers these AIs in place of Claude (`api/section_chat/served.py`), and is not
   shown without one; `core/local_ai.py` writes with the `writer`, or not at all.
8. `core/given_treatment.py`: the list takes the place of `traitements.json` for `build/health/treatments.py`, and
   `api/write/health.py` sends what the page changes back to it (`tell_around`), before the page is built again.

9. `build/given_files.py`: one block per drive in the Fichiers tab, in place of the folder of the settings.
10. `core/given_notes.py`: `GET /notes`, `GET /notes/<id>` and `POST /notes` pass on what the program around answers.
11. « Actualiser » (`POST /refresh`) also asks `DASHBOARD_AROUND_URL` + `/refresh` to read the services again
    (`core/around.py`); what they answer comes as files, like every other time.
12. `build/given_routines.py`: each answer is a card at the top of Accueil and in « Toutes les lectures » (`reponses`).
13. `refresh.py`: a source this program signs in to by itself has no step until somebody gave it that access
    (`can_sign_in`); alone, the step fails, so that a lost access shows.
14. `api/screens.py`: the settings of the program around list the screens of the menu (`GET /screens`) and leave one out
    (`POST /screens`, `themes.masques` of the settings). A screen nobody filled yet is listed apart (`vide`), and
    `/#regler-<id>` opens the settings of a screen (`GET/POST /context`), the same sheet as its ⋯ menu.
15. `build/wealth/settings.py`: the loan and the wealth are built from the few figures typed in these sheets; what is left
    out is worked out (a colour per loan, the total borrowed, the savings accounts of the bank) or not shown.
    `build/wealth/benchmark.py`: the year of birth gives the net wealth of the households of that age (INSEE).
    `build/activity.py`: without a Sheet, the year of a freelance comes from the months typed there; the net income and
    the quarterly declarations follow the rates given. Missions with its keywords emptied is not looked for.
    `core/training_program.py`: without `config/programme-sport.json`, the sessions typed in Forme (`sport.seances`) are
    the programme; `core/exercise_names.py` finds the pictures and the muscles of a usual exercise by its French name.
16. `core/given_home.py`: the devices take the shape of the Mac's shortcuts, so that Télécommande drives them. `GET /home`
    asks `/home`, as last read; `GET /home/state` asks `/home/now`; `POST /home` sends `{id, on}` to `/home`.
17. `collectors/groceries.py`: `GivenMailbox` answers like the Gmail one (`OrdersMailbox`), so that one reader serves both.
    `build/groceries/`: what nobody ever ordered there (Drive, box) is not shown, and the meals of a box are ticked in the
    settings of Courses (`api/settings_week.py`, type `semaine`).
18. `core/followed_car.py`: a car `config/owner.json` does not describe is named in the settings of Voiture, which also
    tell the words of its fixed charges. `api/home/car.py` answers without a bridge (`connexion`: `a_la_main`, or
    `service` with the reading of `car.json`, kept in `voiture-releve.json` like the bridge's), and its due dates are
    added from the page (`POST /car/logbook`, `prevoir` and `oublier`).
19. `core/clubs.py`: a club `config/owner.json` does not describe is chosen in the settings of Sport (`foot.club`, an ESPN
    identifier) among those of Ligue 1 and Ligue 2. `core/owner.py` then answers with it, `collectors/football.py` reads
    the calendar of its league (`ligue` in `foot-l1.json` when it is not Ligue 1), and `collectors/lineups.py` drops what
    it kept for the former club.
20. `core/given_records.py`: one door for the records, which no store ever copies: they are read at each build, and at each
    `GET /car`. Without them, nothing changes.
    - `build/wealth/records.py`: the savings, investments, home and goods written take the place of the settings'; a holding
      that is not listed is added to the portfolio. A loan corrects the line of its name or of its amount, joins the home
      loan when it began with it, and is otherwise a debt of its own; one of the amount `emprunt-voiture.json` follows is
      not counted twice.
    - `core/car_records.py`: the logbook with the services, due dates and vehicle of the papers (`fiche`: changed where they
      were written), and the monthly costs the budget does not have.
    - `build/groceries/records.py`: a receipt of Carrefour is an order of the Drive, unless a mail told it; the others only
      say what is bought and when. The usual products come first in the list, with the rhythm written.
    - `build/health/medical_records.py`: one section per kind in « Dossier pour le médecin ».
    - `build/due_reminders.py`: a reminder of Accueil for a due date of the car (60 days, or 1500 km by the car's mileage)
      and for the booster of a vaccine (60 days); a later injection or service written ends it.

## Outputs
- The same stores as without it: `agenda.json`, `agenda-calendrier.json`, `mails-direct.json`, `banque-soldes.json`,
  `banque-mouvements.json`, `banque-historique.json`, `seances-strava.json`, `courses-historique.json`,
  `muscu-historique.json`, `sante.json`, `web-data.json` (`flux.choisis` for the articles),
  `courses-carrefour.json`, `courses-suivi.json`.
- `config/routine-config.json`: the budget values marked `propose`, and the screens left out of the menu.

## Failures
- A damaged file stops its collector alone: the store keeps its last reading, the incident is logged by the pass.
- A service that stops answering is the business of the program that reads it: its last data stay in the folder.

## Tests
- `tests/test_given.py`, `tests/test_given_ai.py`, `tests/test_budget_suggestions.py`, `tests/test_given_treatment.py`,
  `tests/test_given_files.py`, `tests/test_given_notes.py`, `tests/test_given_weather.py`, `tests/test_given_routines.py`,
  `tests/test_screens.py`, `tests/test_money_settings.py`, `tests/test_rows_field.py`,
  `tests/test_given_home.py`, `tests/test_activity.py`, `tests/test_groceries_given.py`, `tests/test_training_program.py`,
  `tests/test_given_records.py`, `tests/test_due_reminders.py`.
