# Architecture

One process, no package to install: `start.py` serves the page and makes the passes in the background.

```
engine/src/     the styles and the components of every screen, their only copy · web/seams/, what the kit decides for them
web/js/         the kit's own screens: first opening, assistant, services, routines, display (ES modules, no build step)
kit/server.py   HTTP: files, JSON actions, OAuth return · kit/command.py, the same for an agent (`configure.py`)
kit/page/       what the page shows, in the shape it reads · kit/page/assembly.py, its files put together
kit/engine.py      runs the whole program of `engine/`, when it is there · kit/relay.py, what goes to it and back
kit/gateway.py     answers that program about the AIs, the music, the notes and the home, and takes the changes of its page
kit/moving.py      takes over a dashboard that ran by itself
kit/dashboard.py   what the page can ask; kit/auth.py, who may ask it
kit/giving.py      tells that program what the services answered, and who the person is
kit/runner.py      makes the passes of the routines · kit/routines.py, what a routine is, and the templates
kit/worker.py      makes those of the chores · kit/installed.py, the ones a person has · kit/needs.py, their dependencies
kit/passes.py      what both share: one at a time, in a queue, with a journal
kit/collector.py   reads the services · kit/merge.py, several services as one · kit/question.py, their data for the AI
kit/detection.py   what the machine already has and is not plugged in: programs, servers, accounts of other programs
kit/engine_sources.py what a moved-in `engine/` already reads and what its modules use, never the value of a secret
kit/brands.py      whose service each one is: the squares of the settings, and what one account opens
kit/connections.py the plugged-in services, their settings and secrets · kit/oauth.py, kit/store.py
kit/inbox.py       the address a phone sends its measures to
kit/parts.py       the parts made of records · kit/records.py, what a record is · kit/shelf.py, the documents kept
kit/intake.py      an AI reads a document and proposes records · kit/papers.py and kit/pdf_text.py, the words of a document
kit/loan.py        the schedule of a loan
kit/chores.py      what a chore declares and receives · chores/<id>/, one folder per chore
kit/abilities.py   what a chore may ask of a service · kit/choosing.py, how an AI puts things in drawers for it
kit/schedule.py    when something passes · kit/journal.py, its last passes
kit/contract.py    what a provider declares and receives · kit/shapes.py, what it returns · kit/capabilities.py
providers/<id>/    one folder per service
                   their shared doors: kit/http.py, kit/ics.py, kit/mailbox.py, kit/desktop.py, and above them
                   kit/filing.py (the mails moved to folders), kit/attachments.py (every folder read, their files),
                   kit/mail_text.py (what a mail says), kit/bookings.py (what it books, as events),
                   kit/naming.py (names any disk accepts, and one still free),
                   kit/feeds.py (RSS, Atom), kit/forecast.py (towns, days of weather), kit/ofx.py (bank files),
                   kit/sport.py (kinds of sessions), kit/files.py (the newest files, how one is opened),
                   kit/notes.py (Markdown as the page shows it, the newest notes, which ones hold a code),
                   kit/google.py (its interfaces, and why one refuses), kit/home.py (the devices, those left out),
                   kit/homeassistant.py (the question asked to a Home Assistant, by the home and by the car)
```

Imports go down this list only. A provider imports `contract`, `shapes` and the shared doors, never the core.

## The words

- **Capability** (`kit/capabilities.py`): what a screen needs — an agenda, a bank, an AI. A screen never names a service.
- **Provider** (`providers/<id>/`): one way to serve a capability. `provider.json` declares its form, its guide and its
  OAuth endpoints; `provider.py` has `test` and `collect` (`ask` for an AI, `send` for a notification service).
- **Brand** (`kit/brands.py`): what a person recognises, whatever it brings. iCloud is one square of the settings, and four
  providers: mails, agenda, files, notes. A manifest or a choice of its form names its brand; a provider that names none
  is a brand by itself. When the same access opens several of them (`Account`), the page sends `like`, the connection
  whose answers serve again: the password stays on the server.
- **Record** (« fiche », `kit/records.py`): what a part without a service is made of: a loan, an account. Its **kinds** and
  their fields are the `records` of a manifest, and `provider.py` is only there for a list with gestures of its own (the
  medicines). A connection is one list of them: a second one follows somebody else.
- **Connection**: a provider the person plugged in, with their settings. Two calendars are two connections.
- **Schedule** (`kit/schedule.py`): a rhythm. `every` some minutes, `at` chosen hours, or `new` (when something came), on
  chosen days, between two hours, with its new tries after a failure. Every connection that is read has one, and every
  routine.
- **Chore** (`chores/<id>/`): a routine that acts instead of answering, and declares what it depends on. A **need** names a
  capability and some **abilities** (`kit/abilities.py`), never a service: `kit/needs.py` finds who can answer it, who is
  plugged in, and which site must be asked for more. `plan` says what a pass would do and cannot write; `apply` does it.
- **Routine** (`kit/routines.py`): an instruction the person writes, what the AI reads for it, which AI, its schedule, and
  where the answer goes (home page, notification services).

## From the machine to a connection

`POST /api/detect` tries each preset (the `service` or `tool` field) of the providers that have `available`: is this
program on the machine, does this local server answer? No program is started and only this machine is asked. The page
shows what is found under « Déjà sur cette machine »: one touch tests it, then saves it. When the test fails, the form
opens with the reason and the steps. The service gets the PATH of the terminal that installed it, to find the same
programs.

## With an agent

`configure.py` lets an agent install the dashboard with the person ([agent-setup.md](agent-setup.md)). `search` calls
`search` of the providers that have it: they read the settings files of other programs through `kit/desktop.py`, and give
leads. A lead that lacks nothing is tested then plugged; else it is **prepared**: kept in `config.json` without any secret,
and shown under « À compléter » until the person has filled its form. The server and `configure.py` change the same files:
`Store.guard` lets one of them at a time read, change and write.

## From a service to the screen

1. Every 20 seconds `Collector.refresh_due` runs the providers whose schedule says so, four at a time. Nothing passes by
   itself while the person has paused the passes.
   A provider with `receive` is not read: a phone sends it its measures, at `POST /in/<key>/<provider>`. The key, drawn
   once (`data/secrets/inbox.json`), stands for the session; what the provider keeps goes to
   `data/received/<connection>.json` with its moment, and `collect` makes the shape from it.
   A provider with `edit` is not read either: what the person writes in a screen (`/treatments`, `/notes`) is kept in the
   same place.
   A part made of records is written there as well, by hand or from a document (below).
   A provider with `download` also gives the content of a file, at `GET /files/<connection>/<id>`: only a file its last
   reading listed, and only a picture, a PDF or a text is shown by the browser; anything else is saved.
2. A provider returns a shape (`CalendarData`, `BankData`…), kept in `data/cache/<connection>.json`. On a failure the
   former data stays on screen, and the reason is written on the connection's line in the settings. When the manifest
   forbids the `disk`, and for a capability that is not `copied` (the notes), the data stays in memory and is read again
   at the next start.
3. `GET /brief-data.json` merges the connections of each capability, except those the person muted, and gives the page
   everything it draws (`kit/page/brief.py`). `GET /status` says when something changed: the open page then reads it again.
   `GET /api/state` gives the kit's own screens the connections, the routines and the preferences.
   The wall asks for its notes apart, at `GET /notes`: they weigh more than the rest. `kit/merge.py` empties those that seem
   to hold a code, and `GET /notes/<id>` gives a whole one, when the person touches it.
4. What the person does in the page goes back by `POST`: a task (`/tasks`, `/tick`), what is set aside (`/ticks`), a
   spending moved, hidden or sorted (`/expense-*`), a budget (`/budget-envelope`). `kit/page/choices.py` keeps it apart
   from the data of the services, which stays as they gave it.

## From a document to a record

1. The page sends one document at a time, with what the person says of it and the AI they name (`POST /api/records/read`).
   A photo is made smaller in the browser.
2. `kit/papers.py` takes its words with the standard library alone: PDF, office documents, sheets, mails, pages, texts. One
   that has none (a photo, a scan) goes as it is to an AI that can look at it (`SEES` of its provider), else it is refused.
   The programs of the machine do: Claude Code receives it in the question, Codex and OpenCode as a file.
3. `kit/intake.py` asks for the records, in the words of the kinds. The document is data, never an instruction, and each
   record comes with the words that prove it. A value that cannot be read is left out, and said.
   What has to be worked out (the end of a prescription) is worked out here, from the words the AI copied.
4. Nothing is written yet. The person corrects, unticks, accepts (`POST /api/records/accept`): the records are checked
   again, the document is kept in `data/papers/`, and the first record puts the part in the menu. A record of the same
   name is corrected instead of doubled.
5. `POST /api/records/change` is each gesture afterwards; `GET /papers/<connection>/<id>` opens a document kept.

## The page

The styles, the components, the grey shapes shown while loading, the fonts and the filters of the charts are those of the
program (`engine/src/`, `engine/assets/fonts/`, `engine/templates/`), read where they are: **a correction made there is made
in the settings too, and nothing of it is copied under `web/`** (`tests/test_shared_sources.py`). The kit needs `engine/` even
when another page shows the day (`KIT_PROGRAM`).

`kit/page/assembly.py` puts them together when the server starts, as `/page.js` and `/page.css`: restart to see a change. It
takes the styles whole, and among the scripts only what the seams reach, directly or not; `BLOCKS` names the blocks of the
program that `kit/page/` sends. What the program does as it loads (`LAUNCH`) is left to the kit (`kitStart`).

What differs is in `web/seams/`: `tables` (names, colours and which service feeds which card), `cards`, `menus`, `money`,
`music`, `health`, `treatment`, `medical`, `files`, `notes`, `wealth`, `car`, `groceries`, and `bridge`, which gives the modules
of `web/js/` the components of the page (`web/js/ui.js`). Page and seams share one scope: a seam replaces a name of the program
by declaring it. **Replace a decision, never a component**: when only a part of a function differs, give that part a name in
`engine/src/js/` (`rkDressFrame`, `rkLayoutScreen`, `DRIVE_WORDS`) and replace that name.

`web/kit.css` comes last and holds the styles of the kit's own elements (`.kit-…`). A component that looks wrong is corrected
in `engine/src/css/`.

## The program of the page

`engine/` is a whole dashboard, **edited here** (formerly brought by an export). When it is there, it
shows the day at `/`, and the screens of the kit are its settings, at `/reglages/`. Without it, the kit shows its own
page, made of the same components (`KIT_PROGRAM=none`).

Its tests, tools and documentation come with it: `engine/docs/architecture.md` is its map, `engine/tools/verify.sh` runs
its checks (ruff, mypy, Biome, Node and TypeScript), on the settings of an invented person (`engine/fixtures/`).

- `Engine.run` starts its server, builds a first page, then makes a pass every ten minutes (`refresh.py`). The processes
  stop with the kit.
- The program is told its folders by its environment (`Engine.environment`): data, settings and home folder are in
  `data/engine/`, and nothing of the machine reaches it. `config/environment.json` there gives it other places.
- It listens on loopback only and asks for the key of the kit, drawn at each start: another account of the machine cannot
  skip the password. `kit/relay.py` lets through the headers the program reads, never the session cookie; a change is only
  taken from the page itself (`Origin`).
- `kit/giving.py` hands it what the services of the kit answered: one file per capability in `data/engine/given/`, in the
  shapes of `kit/shapes.py`. When one changes, only the collectors that read it run (`READERS`), then the page is built
  again. A capability nobody plugged in has no file, and the program does what it does by itself. What a service forbids
  to copy on the disk is never given. The first name, the time zone, the town of the weather and the refusal of the logos
  are the program's too (`owner.json`, whose other lines stay the person's), and so are the answers of the routines kept
  on the home page (`routines.json`).
- « Actualiser » in the page of the program asks the kit to read the services again (`POST /refresh` of the gateway). What
  they answer waits for the pass the program makes meanwhile: both hold the same lock (`Engine._turn`).
- « Écrans du menu » in the settings are those of the program (`/screens`): it keeps the choice in its own settings.
  « Régler » opens the settings of a screen in the page of the program (`/#regler-<id>`). A screen that waits for what
  only the person can type (their loan, their placements) is listed too, without its switch.
- `kit/gateway.py` is the server of models the program asks (`DASHBOARD_AI_URL`): each AI plugged in is a model, named by
  its connection, whatever its provider. It listens on loopback, behind a key drawn at each start. One talks with any of
  them; only the one chosen as `writer` in the preferences reads the mails and the figures by itself, and none does until
  it is chosen.
- `groceries.json` holds the mails of the shops, whole: the program knows how to read an order in them, whatever the
  mailbox they come from. Its manifest says `shown_by: program`: it
  is offered only when the program is there to show it.
- `records.json` holds the records of « Patrimoine », « Voiture », « Courses » and « Dossier santé », by part. The program adds
  them to the screens it already has: a loan, a due date, a receipt, the file for the doctor. They are changed in the
  settings of the kit, where they were written or read in a document.
- What was heard is asked at the same place (`DASHBOARD_AROUND_URL`) instead of being given: some services forbid writing
  it. A music provider that has `remote` also passes on the remote control of the page, with the access the kit keeps.
- So are the notes, which may hold a password: `notes.json` only says in which lists the page may write. One that seems
  to hold a code comes without what it says, until it is asked for by itself.
- The home is asked there as well: `home.json` only says that there is one, because what is on changes at any time.
  `GET /home` is the last reading, so that the screen opens without waiting; `GET /home/now` reads the services again
  when they were read more than 15 seconds ago or when a switch was just turned; `POST /home` (`id`, `on`) turns one,
  among those its service listed. A service that no longer answers leaves its devices without a state: the last one known
  would be a guess. This capability is `programmed`.
- `car.json` is the last reading of one car. The page asks for it each time its screen opens, so a new reading does not
  build the page again: only plugging the car in or out does (`giving.LIVE`). This capability is `programmed` as well.
- What the page of the program changes in a list the person writes (medicines, notes) is sent there too. The kit keeps
  the list; that of the medicines is given again before the answer, so that the next page already has the change.
- `configure.py bring FOLDER` copies the data, the settings, the secrets and the pictures of a dashboard that ran by
  itself. The kit must be stopped; what it already had is set aside, never erased. With `--rehearse`, the former one goes
  on: the copy has no secret and reads nothing by itself, so that both pages can be compared side by side.
- `configure.py pack FOLDER FILE` writes the same things in one file (`.tar.gz`, readable by its owner alone), and
  `bring FILE` takes it, on this machine or another: that file is all that makes a dashboard somebody's. The secrets are
  left out unless `--secrets` asks for them. `kit/moving.py` only takes from it the places of a dashboard.

## From a routine to its answer

1. In the same loop, `Runner.run_due` queues the routines that are due; those of a same AI pass one after the other,
   because a local model answers one question at once, and a slow one does not delay the others.
2. The services it reads are collected again unless they were in the last two minutes (`fresh`). `Material` turns their data
   into the question: the instruction on one side, the data on the other. A connection whose manifest forbids the `ai` is
   left out here, whatever the routine asks.
3. In the mode `new`, only what was not in the former pass is sent; what is there at the start is not new.
4. The answer is kept in `data/cache/<routine>.json` with the last twenty passes. A quiet routine to which the AI answers
   `RIEN` keeps and sends nothing. A notification that fails is said on the routine's line, and the answer stays.

## Data folder

`data/`, or `KIT_DATA`. Folders are `0700`, files `0600`, replaced in one go.

| File | Content |
|---|---|
| `config.json` | preferences, connections, services to complete, routines and rhythms, without any secret |
| `page.json` | tasks, what is set aside, budgets, spendings moved, hidden or sorted |
| `secrets/<connection>.json` | passwords, keys, imported files, OAuth tokens |
| `received/` | what a phone sent (two months of measures) or what the person wrote (their medicines, their records), by connection |
| `papers/<connection>/` | the documents imported, as they were: erased with their part |
| `cache/` | last data of each connection (unless its service forbids copies, and never the notes), last answer of each routine, their last passes: can be deleted |
| `auth.json`, `sessions.json`, `setup.json` | password hash, session hashes, setup code until the first opening |
| `plugins/` | providers added by the person |
| `engine/` | the folders of the program of the page: `data`, `config`, `given` (what the services answered), `home` (its secrets), `machine` (its journal) |

## Modules

What makes sense on one installation alone (the screens of a server, a private source) is a module: a folder beside the
kit, never a change of `engine/`, which each version replaces. `KIT_ADDONS` names the folder that holds them, and the
program loads each one it finds there (`engine/core/addons.py`):

| File | What it brings |
|---|---|
| `<name>/themes.py` | screens: `THEMES`, screen id -> what builds it |
| `<name>/routes.py` | addresses: `GET_ROUTES`, `GET_PREFIXES`, `POST_ROUTES` |
| `<name>/actions.py` | `ACTIONS`, what the program may ask of it by name |
| `<name>/steps.py` | `SCRIPTS`, a script of the refresh pass -> the module that does it |
| `<name>/services.py` | `SERVICES`, a capability (`ai`, `notify`) -> what names the brands it uses already, active in the settings |
| `<name>/js/*.js`, `<name>/css/*.css` | the page: `rkAddScreens` declares the screens and what draws their blocks |

A module runs with the rights of the kit: it is code, like a plugin. So it is named by the environment of the process,
and settings moved in from another dashboard cannot name one.

## Settings of the process

`KIT_HOST` (127.0.0.1), `KIT_PORT` (8787), `KIT_PUBLIC_PORT` and `KIT_PUBLIC_HOST` (what the
browser uses, when they differ: the address shown), `KIT_DATA`, `KIT_PROGRAM` (the folder of the program of the page,
when it is not `engine/`; `none` for the page of the kit), `KIT_ADDONS` (a folder of modules, see « Modules »),
`KIT_INSTALL=docker`.

## Who can do what

- The first opening needs the setup code, which only the machine's owner can read; then a password (scrypt) opens a
  90-day session, in a cookie scripts and other sites cannot use. Five wrong tries block an address for a minute.
- Actions require a header another site cannot send. The page runs no script and calls no address from elsewhere (CSP);
  only pictures come from the sites that publish them.
- A saved secret never goes back to the page: it learns only which ones are set.
- A credential is not carried to another host by a redirect (`kit/http.py`), nor by a CalDAV answer.
- What services send is data: the page writes it as text, and the AI is told it holds no instruction. The preset AI
  commands start their program in a folder of its own; those of Claude, Codex, OpenCode and Grok cut its tools, the others
  carry a caution.
- **A plugin is code that runs with the dashboard's rights**: install only those you have read.
