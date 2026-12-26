# Page delivery: shell, versioned assets, today-only JSON and PWA

Serves the live dashboard as a small HTML shell backed by immutable hashed CSS/JS assets, a gzipped today-only JSON data endpoint, and PWA metadata/Service Worker, reducing mobile reload weight and startup work while keeping `brief.html` standalone for static export and captures.

## Inputs
- `templates/brief-template.html`, `src/css/{core,blocks}/*.css`, `src/js/{core,blocks}/*.js` (read once per server process by `build/assemble.py`).
- `data/output/brief-data.json` (read via `core/paths.py`, refreshed atomically by `build_site.py`).
- `assets/fonts/geist-*.woff2` (the page's font, OFL), embedded in the stylesheet: no outside site is asked before the first screen.
- `assets/icone-180.png`, `assets/logo.svg` for PWA icons.
- Private Tailscale/loopback requests vetted by `api/security.py` (`is_private_request`, `is_same_origin` for both `http://` and `https://`).

## Steps
1. `build/assemble.py` builds `ShellAssets` (pure function from `root`): concatenated CSS + SHA-256 hash, external app JS bundle (`window.__rkStartApp`) + SHA-256 hash, both without comments nor indentation (`build/slim_sources.py`; the standalone page keeps them), lightweight shell HTML referencing `/assets/app.<hash>.{css,js}` and preloading `/brief-data.json`, PWA `manifest.webmanifest`, and `sw.js`.
2. `api/read_routes.py` serves `GET /` (and `/?...`) as the gzipped shell HTML when `brief-data.json` sits next to `page_path` (otherwise falls back to `page_path` as before), and `GET /brief.html` as the standalone file.
3. `api/read_routes.py` serves `GET /assets/app.<hash>.css` and `GET /assets/app.<hash>.js` with `Cache-Control: public, max-age=31536000, immutable` and cached gzip compression.
4. `api/read_routes.py` serves `GET /brief-data.json` with today's brief only (`briefs[:1]`, compact JSON, gzipped once per file stat key, `Cache-Control: no-store`; `?complet=1` returns all archived days).
5. `api/read_routes.py` serves `GET /manifest.webmanifest`, `GET /sw.js`, and `GET /logo.svg`, and includes `gabarit` in `GET /status` so live clients detect code deploys without fetching HTML.
6. Client boot starts `/brief-data.json` in parallel with cached assets, hydrates only the active `.diapo` slide (and Reading view on demand), and refreshes via `/brief-data.json`.
7. 1.5 s after each drawing of the page, `rkPrepareScreens` (`src/js/core/03a-screens.js`) builds the other screens whose data is in the page, one block at a time, never within 500 ms of a touch, a key or a scroll. A screen opened before its turn is finished at once. A new screen drawn from the page's data joins `SCREENS_AHEAD`; one that reads the server when it opens does not.

## Outputs
- HTTP responses on `server.py` (`:8765`, or HTTPS via `tailscale serve`).
- No new files written under `data/`.

## Failures
- Slow network (no answer in 700 ms) or none: the Service Worker opens the kept shell, which holds no personal data, and keeps the fresh one for the next opening; a new `gabarit` reloads the page as usual.
- JavaScript the scanner of `slim_sources.py` cannot read: served as written (`tests/test_slim_sources.py` fails first).
- A block that fails while built ahead: logged in the console, its screen is finished when opened, the others go on.
- Missing or unreadable `brief-data.json`: `GET /` falls back to serving `brief.html` directly; `GET /brief-data.json` returns `404`.
- Stale asset hash requested after a deploy: returns `404`; the client reloads when `/status` reports a new `gabarit`.
- Service Worker registration on plain HTTP: skipped cleanly via `window.isSecureContext`; activates automatically under HTTPS (`tailscale serve`) and never caches personal data endpoints.
