# music-heard

The Musique tab when the services are plugged in around this program (dashboard-kit): what was heard, whatever the
service, and Spotify's remote for those who have it. On the server the tab is the one of spotify-sorter, unchanged.

## Inputs
- `music.json` of the folder `DASHBOARD_GIVEN`: `heard` and `player`, what the plugged-in services can do. Never what was
  heard: the terms of Spotify and Deezer forbid writing it on the disk.
- `DASHBOARD_AROUND_URL` (`core/around.py`), the program around this one, on this machine: `/music` gives the lists of its
  memory and the names its services ask for; `/spotify` relays the calls of `core/music.py` with its own token.

## Steps
1. `build/admin/themes.py`: no tab without a service; the remote, then the lists.
2. `GET /music/heard` asks `/music` and `build/music_heard.py` (pure) gives the cards their shape.
3. `src/js/blocks/07e-music-heard.js` draws them two by two, and reads them again when the person comes back.
4. `core/music.py` reaches Spotify with this program's account when it has one, else through `/spotify`.

## Outputs
- The page only. Nothing is written.

## Failures
- The program around does not answer: 502, the card says that the music does not answer for now.

## Tests
- `tests/test_music_heard.py`.
