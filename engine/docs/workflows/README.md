# Workflow schemas

Every new data flow of the Dashboard has a schema here **before** it is merged: a collector (`collectors/<name>.py`), a
step of `refresh.py`'s `PLAN`, a route of `api/`, a routine or any new store under `data/`. The file is
`docs/workflows/<name>.md`, where `<name>` is the file name without its extension (`collectors/strava.py` →
`docs/workflows/strava.md`). `tests/test_workflow_schemas.py` refuses a new collector or `PLAN` step without it. The flows
of before this rule are listed in that test and are documented one at a time, when someone next touches them: each
schema written removes its line from the list.

A schema is short (ten to thirty lines). It answers four questions, under these exact headings (the test checks them):

- `## Inputs`: where the data comes from (API, file, mailbox, other step), with its authentication and its rate limits;
  the stores or files it reads under `data/` (paths through `core/paths.py`).
- `## Steps`: what the flow does, in order, as a numbered list or a small diagram (Mermaid is fine); which part is pure
  (testable with `python3 -I`) and which part does I/O.
- `## Outputs`: what it writes (store, wire block sent to the page with its French keys and the dataclass that produces
  them, notification) and who reads it.
- `## Failures`: what happens when the source is down, slow or damaged: the fallback, what is logged in
  `data/logs/incidents.json` (never on the page), what a person sees.

Add `## Tests` when the flow has a characterization test that freezes its output.

## Template

```markdown
# <name>

One sentence: why this flow exists and who it serves.

## Inputs
- ...

## Steps
1. ...
2. ...

## Outputs
- ...

## Failures
- ...
```

## Rule of the repository

A feature that adds or changes a flow follows the order: ticket with acceptance criteria → this schema → unit tests of the
pure logic → code in the right layer (`core/` → `collectors/` or `build/` → `api/`) → `tools/verify.sh` green → push.
