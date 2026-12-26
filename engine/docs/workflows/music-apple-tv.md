# music-apple-tv

Playing on the Apple TV from the Spotify remote (`core/music_apple_tv.py`, `07d-music-devices.js`). Spotify Connect
only lists the Apple TV while its app is open, and a device that has just appeared refuses its first commands.

## Inputs

- `POST /music/command` `{action: "apple_tv"}`, then `{action: "apple_tv_lire", avant, contexte | uri | uris}`. Two
  requests, because a phone gives up on an answer after a minute.
- Spotify `GET /me/player/devices` and `GET /me/player`, with the token of `core/music.py`.
- `/usr/local/bin/atv-spotify` (pyatv, the single sudo right of the account).

## Steps

1. `apple_tv`: note the devices Spotify knows, then open its app on the Apple TV, unless it already plays there.
2. `apple_tv_lire`: wait up to 20 seconds for the Apple TV. It is recognised by its name (tvOS announces the room,
   « Séjour »); after a few tries, a television absent from `avant` is accepted, in case it was renamed.
3. Start the titles or the playlist there or, without any, move there what plays or is paused.
4. Check that it plays on that device; if not, start again, three times at most.
5. The page keeps « Apple TV » as the chosen device while its app is closed: the next start goes through step 1 again.

## Outputs

- `{"ok": true, "appareil": id}` once the music really plays there. Nothing is stored on the server; the page remembers
  the choice (`rk-mq-appareil`).

## Failures

- Apple TV unreachable, not listed in time, or silent after three starts: the remote says which, in one line.
- Spotify asks for a pause (429): `SpotifyPaused` stops at once, insisting would lengthen it.
- The list of devices is unreadable before the opening: logged, the opening goes on.

## Tests

`tests/test_music_apple_tv.py` (server) and `tests/test_music_devices_js.py` (page, in node).
