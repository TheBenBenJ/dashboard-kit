# music-likes

`GET /music/likes`: the latest liked tracks, so that the Spotify remote always has a track ready to play.

## Inputs

- Spotify `GET /me/tracks?limit=50`, with the token of `core/music.py`. Rate limit: an app that bursts is paused for
  hours, so the answer is kept 120 seconds in the server's memory whatever the number of open pages.
- The snapshot of `spotify-sorter` (`snapshot.json`, read again every hour, cover in `pochette`) and its `state.json`
  (`blocked_until`, the pause Spotify asked for).

## Steps

1. An answer younger than 120 seconds is served again.
2. Outside a pause, `_live_likes` reads Spotify; during a pause or after an error, `_snapshot_likes` reads the snapshot.
3. The page (`07c-music-likes.js`) shows the newest like when nothing plays and the next eight as covers;
   `musicShownTrack` and `musicPlayAction` are pure. It asks again every two minutes while visible.
4. Pressing one sends `POST /music/command` `{action: "lire", uris: [...]}`: that track, then the ones liked before it.

## Outputs

- `{"titres": [{uri, titre, artistes, image, duree}]}`, newest first, written by `LikedTrack.to_dict` (typedef
  `MusicLikedTrack`). Nothing is stored.

## Failures

- Spotify down, refused or paused: the snapshot answers (at most one hour old, no track length) and the server log says
  why; nothing on the page.
- No snapshot either: the remote says « Rien en lecture », as before.
- No device open when a track is started: the remote says to open Spotify on one.

## Tests

`tests/test_music.py` (server) and `tests/test_music_likes_js.py` (page, in node).
