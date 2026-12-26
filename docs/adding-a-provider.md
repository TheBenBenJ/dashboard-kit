# Adding a provider

A folder in `providers/` (shipped with the dashboard) or in `data/plugins/` (yours only). No screen to touch: the
assistant is drawn from the manifest.

## `provider.json`

```json
{
  "id": "news-example",
  "name": "Mon service",
  "capability": "news",
  "summary": "Ce que ça apporte, en une phrase.",
  "refresh_minutes": 30,
  "guide": {
    "duration": "3 minutes",
    "cost": "Gratuit",
    "needs": "Un compte chez Exemple",
    "limits": ["Ce qu'il faut savoir avant de choisir."],
    "steps": [
      { "text": "Crée une clé.", "link": "https://example.org/keys", "link_label": "Clés" },
      { "text": "Colle-la ci-dessous, puis appuie sur « Tester »." }
    ]
  },
  "fields": [{ "key": "key", "label": "Clé", "type": "secret" }]
}
```

- `refresh_minutes` is the rhythm at the start; the person can change it.
- `rank` (50 by default) orders the choices of a capability: the easiest first.
- `id` is the folder's name. Texts are read by the person: French, short, one gesture per step, with the exact words of
  the service's page. **Read the service's own documentation; never write a path from memory.** `summary` fits in 115
  characters: a phone cuts what is longer.
- Field types: `text`, `url`, `secret`, `number`, `textarea`, `select`, `checks`, `file`, `connection` (another service
  already plugged in; `capability` says which kind). `secret` and `file` values are stored apart and never sent back.
- `options` may `fill` other fields: choosing « Gmail » writes its server. A `select` named `service` or `tool` also
  gives the connection its usual name.
- `brand` says whose service it is: a line of `kit/brands.py`, which gives its name and its logo in the squares of the
  settings. It goes at the root of the manifest, or on each option of `service` or `tool` when they are different brands.
  In a plugin it can be left out: the plugin has its own square.
- `caution`, on an option, is what to know before choosing it: shown under the field, and it takes the one-touch button away.
- `when` shows a field or a step for some choices only: `{ "service": ["gmail"] }`. In a step, `$install` is `native` or
  `docker`. A choice the steps depend on is asked before them, the other fields after.
- `{inbox}` in the text to copy of a step becomes the address other programs send to: add the id of the provider to it.
- `{local}` in an address becomes the name of the machine itself, inside or outside Docker.
- `oauth` (`authorize_url`, `token_url`, `scope`, `params`) adds the « Autoriser » button; the form needs `client_id`, and
  `client_secret` unless the service accepts PKCE alone; `context.access_token()` gives a valid token. `{callback}` in the
  text to copy of a step becomes the address to declare in the application.
- `shown_by`: `program` or `kit`, when only one of the two pages that can show the day has a screen for what it reads.
- `forbids` lists what the terms of the service refuse, and the core applies it: `ai`, no routine reads its data; `disk`,
  its data is never written (notes never are, whatever the service). **Read the terms of the service before writing the provider**, and say it in the first
  `limits`.
- `credit` (`name`, `link`) is the mention shown under the data whose `source` is this `name`. With `"logo": true`, the
  folder holds the official `logo.svg` (for a light page) and `logo-dark.svg`, unmodified.

## `records`, instead of a service

A part of the dashboard that no service gives (what one owns, a car, a file of papers) is a manifest alone, without
`provider.py`: the person writes its records or imports documents, and an AI of their choice reads them
(`providers/wealth-papers`).

```json
"records": [
  {
    "id": "account",
    "name": "Compte ou épargne",
    "many": "Comptes et épargne",
    "about": "L'argent disponible : compte courant, livret, avec son solde.",
    "figure": "value",
    "notes": ["bank", "day"],
    "fields": [
      { "key": "name", "label": "Nom" },
      { "key": "value", "label": "Solde", "type": "money", "required": true },
      { "key": "months", "label": "Durée", "type": "number", "unit": "mois" }
    ]
  }
]
```

- The first field names the record and is required; every other one may stay empty unless it says `required`. `figure` is
  the value said first under its name, `notes` those after it.
- Field types: `text`, `textarea`, `number` (with a `unit`), `money`, `percent`, `day`, `time`, `select`.
- A new paper corrects the record of the same name. When the same name may come back (a blood test each year), `apart`
  lists the fields that make another record of it: `"apart": ["day"]`.
- `about`, `label` and `help` are also what the AI chooses by: say what goes there, and what does not.
- The screen is `kit/page/<part>.py`: it receives the records, and ends with `documents_block`.

A part that keeps its lines in a form of its own (`providers/treatment-list`) has `records` **and** a `provider.py`:

- `edit(context, kept, change)` also takes a record: `change["values"]` holds what the paper says, `change["paper"]` the
  document kept, and what is not said stays as it was;
- `records(kept) -> list[dict]` gives its lines back as records (`id`, `kind`, `values`, `paper`);
- a field `"asked": true` is asked of the AI and never shown: `settle(values) -> dict` makes of it the fields of the form.
  A model copies « 3 mois, à renouveler une fois » well and adds dates badly: the sum is done in Python.

## `provider.py`

```python
from kit.contract import Context, ProviderError
from kit.http import Request, send_json
from kit.shapes import Article, NewsData


def collect(context: Context) -> NewsData:
    """The latest articles."""
    answer = send_json(Request("https://example.org/news", headers={"X-Key": context.text("key")}))
    return NewsData([Article(item["title"], item["url"], "Exemple", item["date"], "") for item in answer["items"]])


def test(context: Context) -> str:
    """What the « Tester » button shows."""
    return f"{len(collect(context).articles)} articles."
```

- An AI provider has `ask(context, question) -> str` instead of `collect`. `SEES` lists the media types it can look at
  (by `tool`, when it has several): `question.papers` then holds the photos and scans the person imports.
- A notification provider has `send(context, message) -> None` instead: `message` has a `title` and a `text`, which it
  shortens to what the service accepts.
- A provider of the home has `act(context, ident, is_on) -> None` besides `collect`: it turns on or off a device `collect`
  has listed, or starts a scene (`kit/home.py`: `home_data` gives each one its id and leaves out those the person ignores).
- `receive(context, kept, sent) -> dict` is optional, for what comes by itself (a phone, a sensor) at `{inbox}<id>`: it
  returns what to keep of `kept` and of the JSON `sent`, without what is too old. `collect` then finds it in
  `context.received`. Such a service has no rhythm: its line tells the last sending that brought something. Read the code
  or the documentation of what sends: the same thing often comes twice, under another key or as a total and its parts, and
  its « test » button may send invented values.
- `edit(context, kept, change) -> dict | None` is optional, for what the person writes in the page itself
  (`providers/treatment-list`, `providers/notes-page`): `change` is one gesture of a screen, sent by `POST` to the
  address of that screen (`kit/page/service.py`). It returns what to keep, or `None` when the gesture is about another list; `collect` finds it in
  `context.received`. Such a service is never read again: it is collected after each gesture.
- `download(context, ident) -> kit.files.Download` is optional, for files whose service has no page to open them: their
  `link` is `own_link(context, ident)`, and the core asks for the content only of a file `collect` has listed. Check again
  that `ident` stays inside what the person chose to show.
- `remote(context, method, path, body) -> bytes` is optional, for a music service whose playback the page can drive. The
  page speaks to it in the words of Spotify's Web API (`/me/player/…`): accept only the paths a remote control needs.
- `available(context) -> Found | None` is optional: it says whether this machine already has the service (a program, a local
  server). It is called for each option of the `service` or `tool` field, must answer within two seconds, starts nothing
  and asks no other machine. `Found.key` identifies the thing found, so that it is not offered twice.
- `search(home) -> list[Lead]` is optional: it says which files of the machine tell where the person already uses the same
  service. Go through `kit/desktop.py`; give what is found, secrets included (the core hides them), and never open a
  password store, a browser or a content.
- Raise `ProviderError` with a French sentence that says what to do; it is shown as is, so no secret in it.
- Standard library only. Go through the shared doors: `kit/http.py`, `kit/mailbox.py`, `kit/ics.py`, `kit/desktop.py`,
  `kit/feeds.py` (RSS and Atom, several at once, with their pictures), `kit/forecast.py` (the town a person types, days
  made from hours), `kit/ofx.py`, `kit/sport.py` (kinds of sessions), `kit/files.py` (`files_data` keeps the newest ones),
  `kit/notes.py` (`from_markdown`, and `notes_data`, which hides the notes that hold a code), `kit/home.py` and `kit/google.py` (`ask`).
- `context.connection` and `context.name` are the id and the name of the connection, for an address or a sentence.
- Fill what the page can show: `section` puts an article in a list (« À la une », « Sport », or a name of yours), `image` is
  the public address of its photo or of a cover, `address` and `link` of a mail give its logo and open it. An address that
  carries a password or a key is never an `image`.
- Several sources of the same capability add up: give each operation, article or track a stable identity.

## Before the pull request

1. A test with a stand-in for the service (`tests/support.py`): the usual answer, the wrong password, an odd answer.
2. Its line in `e2e/test_setup.py` (what a person types in its form) and its answer in `e2e/stand_ins.py`: a test fails
   while a service has none.
3. `python3 tools/provider_guide.py`, which rewrites `docs/providers.fr.md`.
4. The table of `README.md`.
