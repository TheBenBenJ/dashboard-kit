# Architecture

One process, no package to install: `start.py` serves the page and makes the passes in the background.

```
web/            the page (ES modules, no build step)
kit/server.py   HTTP: files, JSON actions, OAuth return · kit/command.py, the same for an agent (`configure.py`)
kit/dashboard.py   what the page can ask; kit/auth.py, who may ask it
kit/runner.py      makes the passes of the routines · kit/routines.py, what a routine is, and the templates
kit/collector.py   reads the services · kit/merge.py, several services as one · kit/question.py, their data for the AI
kit/detection.py   what the machine already has and is not plugged in: programs, servers, accounts of other programs
kit/connections.py the plugged-in services, their settings and secrets · kit/oauth.py, kit/store.py
kit/schedule.py    when something passes · kit/journal.py, its last passes
kit/contract.py    what a provider declares and receives · kit/shapes.py, what it returns · kit/capabilities.py
providers/<id>/    one folder per service · kit/http.py, kit/ics.py, kit/mailbox.py, kit/desktop.py, their shared doors
```

Imports go down this list only. A provider imports `contract`, `shapes` and the shared doors, never the core.

## The words

- **Capability** (`kit/capabilities.py`): what a screen needs — an agenda, a bank, an AI. A screen never names a service.
- **Provider** (`providers/<id>/`): one way to serve a capability. `provider.json` declares its form, its guide and its
  OAuth endpoints; `provider.py` has `test` and `collect` (`ask` for an AI, `send` for a notification service).
- **Connection**: a provider the person plugged in, with their settings. Two calendars are two connections.
- **Schedule** (`kit/schedule.py`): a rhythm. `every` some minutes, `at` chosen hours, or `new` (when something came), on
  chosen days, between two hours, with its new tries after a failure. Every connection that has data has one, and every
  routine.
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
2. A provider returns a shape (`CalendarData`, `BankData`…), kept in `data/cache/<connection>.json`. On a failure the
   former data stays on screen, and the reason is written on the connection's line in the settings. When the manifest
   forbids the `disk`, the data stays in memory and is read again at the next start.
3. `GET /api/state` merges the connections of each capability and gives the page everything it draws.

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
| `secrets/<connection>.json` | passwords, keys, imported files, OAuth tokens |
| `cache/` | last data of each connection (unless its service forbids copies), last answer of each routine, their last passes: can be deleted |
| `auth.json`, `sessions.json`, `setup.json` | password hash, session hashes, setup code until the first opening |
| `plugins/` | providers added by the person |

## Settings of the process

`KIT_HOST` (127.0.0.1), `KIT_PORT` (8787), `KIT_PUBLIC_PORT` (the port the browser uses, when it differs), `KIT_DATA`,
`KIT_INSTALL=docker`.

## Who can do what

- The first opening needs the setup code, which only the machine's owner can read; then a password (scrypt) opens a
  90-day session, in a cookie scripts and other sites cannot use. Five wrong tries block an address for a minute.
- Actions require a header another site cannot send. The page loads nothing from elsewhere (CSP).
- A saved secret never goes back to the page: it learns only which ones are set.
- A credential is not carried to another host by a redirect (`kit/http.py`), nor by a CalDAV answer.
- What services send is data: the page writes it as text, and the AI is told it holds no instruction. The preset AI
  commands start their program in a folder of its own; those of Claude, Codex, OpenCode and Grok cut its tools, the others
  carry a caution.
- **A plugin is code that runs with the dashboard's rights**: install only those you have read.
