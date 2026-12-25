# Adding a chore

A chore is a routine that **acts**: it files the liked titles, sorts the mails, moves the papers. (A routine the AI writes
only reads and answers; the person makes those in the page, without any code.) A chore is one folder, `chores/<id>/`, or
`data/plugins/<id>/` for one of your own: it runs with the rights of the dashboard, so read it before dropping it there.

```
chores/music-playlists/
  chore.json    what it depends on, what it changes, what to ask the person
  chore.py      plan(job) says what it would do; apply(job, change) does one of these things
```

## `chore.json`

```json
{
  "id": "music-playlists",
  "name": "Ranger mes titres aimés",
  "summary": "Range les titres que tu aimes dans des playlists.",
  "needs": [
    {
      "key": "music",
      "label": "Un service de musique",
      "capability": "music",
      "does": ["liked", "make_playlist", "fill_playlist"]
    }
  ],
  "effects": ["Crée des playlists privées dans ton compte.", "Ne supprime rien."],
  "schedule": { "mode": "at", "hours": ["06:00"] },
  "fields": []
}
```

- `needs` are its dependencies. Each names a capability and the **abilities** it uses (`kit/abilities.py`). The page finds
  by itself which services can answer, which of them are plugged in, and offers to plug one in; a chore never names a
  service. `"optional": true` for one it can do without.
- A need on `ai` closes the chore to every service whose terms refuse an AI (`forbids`): the core applies it.
- `effects` says what it changes, then what it never does. It is read before installing: be exact.
- `fields` are those of a provider ([adding a provider](adding-a-provider.md)), without secrets, files nor connections.
- `schedule` is the one advised: `at` some hours, or `every` some minutes.

## `chore.py`

```python
def plan(job: Job) -> list[Change]:
    ask = job.services["music"].ask
    songs = ask("liked")
    return [
        Change("Mes titres", counted(len(songs), "titre", "titres"), details={"songs": [song.id for song in songs]})
    ]


def apply(job: Job, change: Change) -> None:
    ask = job.services["music"].ask
    ask("fill_playlist", ask("make_playlist", change.target, ""), change.details["songs"])
```

- **« Essayer » is `plan` alone.** Everything a pass would do must be in what it returns. During `plan`, an ability that
  writes is refused by the core: a trial cannot change anything, even by mistake.
- One `Change` for each place it fills: `target` is a name of its own, `label` counts, `items` names what moves. The
  journal keeps them, without `items` when the service forbids a copy (`disk`). `details` never leaves the pass.
- `job.succeeded` is the last pass that went to its end. After a failure half way, or once its settings changed, it is
  `None` again: `plan` then looks at everything, and must see what is already done.
- `job.memory` is a dictionary of its own, given back at the next pass: the marks of what is already decided, not a copy
  of what it read. It stays empty when a service forbids a copy.
- To have an AI put things in drawers, `kit/choosing.py`: it asks by groups, checks the answer, and only gives back a
  drawer that was offered. An AI that hesitates leaves the thing where it is.
- To make an event of what a text says, `kit/bookings.py`: `read_moment` and `as_event` accept a day without its hour.
- Do not remove what the person put there, and do not put back what they took out.
- `ProviderError` with a sentence the person can act on, in French; anything else is logged, and said to be unexpected.

## An ability

One function of `provider.py`, listed in `kit/abilities.py` with the capability it belongs to, a label that completes « il
ne sait pas… », and `writes` when it changes something. A provider that has the function has the ability. When the site of
the service asks for one more access, it is in `oauth.grants` of `provider.json`:

```json
"grants": { "make_playlist": "playlist-modify-private" }
```

It is asked only when a chore needs it, and asked again with the others when the access is renewed. `oauth.prepare` is the
sentence that says what to do on the site first, when there is something.

An ability that writes a file or moves one never takes the place of another: `kit/naming.py` finds a name that is free.

## Check

A test with a service that lives in memory (`tests/test_chores.py`): a trial changes nothing, a second pass adds nothing,
a failure half way is repaired. Then `tools/verify.sh`.
