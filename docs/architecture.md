# Architecture

One process, no package to install: `start.py` serves the page and collects the data in the background.

```
web/            the page (ES modules, no build step)
kit/server.py   HTTP: files, JSON actions, OAuth return
kit/dashboard.py   what the page can ask; kit/auth.py, who may ask it
kit/collector.py   runs the providers · kit/merge.py, several services as one · kit/summary.py, the day for the AI
kit/connections.py the plugged-in services, their settings and secrets · kit/oauth.py, kit/store.py
kit/contract.py    what a provider declares and receives · kit/shapes.py, what it returns · kit/capabilities.py
providers/<id>/    one folder per service · kit/http.py, kit/ics.py, kit/mailbox.py, their shared doors
```

Imports go down this list only. A provider imports `contract`, `shapes` and the shared doors, never the core.

## The three words

- **Capability** (`kit/capabilities.py`): what a screen needs — an agenda, a bank, an AI. A screen never names a service.
- **Provider** (`providers/<id>/`): one way to serve a capability. `provider.json` declares its form, its guide and its
  OAuth endpoints; `provider.py` has `test` and `collect` (`ask` for an AI).
- **Connection**: a provider the person plugged in, with their settings. Two calendars are two connections.

## From a service to the screen

1. Every 20 seconds `Collector.refresh_due` runs the providers whose delay has passed, four at a time.
2. A provider returns a shape (`CalendarData`, `BankData`…), kept in `data/cache/<connection>.json`. On a failure the
   former data stays on screen, and the reason is written on the connection's line in the settings.
3. `GET /api/state` merges the connections of each capability and gives the page everything it draws.

## Data folder

`data/`, or `KIT_DATA`. Folders are `0700`, files `0600`, replaced in one go.

| File | Content |
|---|---|
| `config.json` | preferences and connections, without any secret |
| `secrets/<connection>.json` | passwords, keys, imported files, OAuth tokens |
| `cache/` | last data of each connection, last summary: can be deleted |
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
  commands start their program without tools, files or settings, in an empty folder.
- **A plugin is code that runs with the dashboard's rights**: install only those you have read.
