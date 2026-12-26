# home-remote

`GET /home`: the shortcuts of the Mac's « Maison » folder that the « Raccourcis Maison » block of the Télécommande
tab draws as tiles of one shape (scenes and accessories), in the Home app's order.

## Inputs
- The shortcut names: `shortcuts list --folder-name Maison` on the Mac; on the server, through the Mac relay
  (`home_relay_call`, `{"type": "liste"}`), else the last list saved in `data/stores/maison-raccourcis.json`.
- `data/stores/maison-index.json`, written on the Mac by `tools/home_shortcuts.py` from the HomeKit database: what each
  shortcut is (`genre` scene, accessoire or etat), its room, its label as Home shows it, its pictogram. The generator
  covers the lamps, a few named devices and every accessory `maison.ordre` names in its room (`include_in_dashboard`);
  a lock gets « Verrouiller / Déverrouiller X » (LockTargetState, 1 = locked = « on »).
- `config/routine-config.json` `maison`: `dossier`, `exclus`, and `ordre`: the Home app's scene order and,
  per room in the Home app's room order, its accessories as Home names them.
- `data/stores` live states read by `home_state` (`État …` shortcuts, at most every 30 s).
- `data/stores/maison-lus.json`: the accessories of the last reading the Mac answered, written by `home_state` on the
  server. The Mac reads from its own index, which can be older than the server's: only a reading says what is read.

## Steps
1. List the shortcuts (cached 60 s), drop `exclus` and the `État …` readers (`api/home/kit.py`).
2. Sort them by `maison.ordre` (`core/home_order.py`, pure): scenes by their rank, accessories by their room's rank then
   their own; a name the order does not know keeps its Shortcuts order, after the named ones.
3. Send them with the index, the folder name, the last states, the accessories the house reads (`lus`; before any
   reading, those of the index with an `État …` reader, less `sans_lecture_etat`) and the order (`HomeOrder.to_dict`).
4. The page (`src/js/blocks/05-home-control.js`) draws the scenes as large tiles and each room's tiles in the order received,
   rooms in `ordre.pieces` order then the index's; `05a-remote-overview.js` lays out their cards.

## Outputs
- JSON `{raccourcis: [{nom}], dossier, etat, lus, index, ordre: {scenes, pieces}, socle: {bureau, retour}}`, read by
  `renderHomeControlBlock` and by the stand (`stand.md`), which only uses `socle` (`maison.socle` of the configuration).

## Failures
- Relay silent: the saved list; no list at all: an empty block with the line that says how to create the shortcuts.
- No live state (`etat` null, or no answer): what the device remembers stays; an accessory of `lus` with nothing
  remembered, or a scene that only follows such ones, says « Pas de réponse », never a switch at rest that reads as off.
- No index: the shortcuts are plain tiles (« Autres raccourcis »), unordered.
- No or broken `ordre`: the Shortcuts app's order, nothing hidden.
- An accessory or scene of Home without a shortcut (not generated on the Mac yet) does not appear.

## Tests
- `tests/test_home_order.py`, `tests/test_api_home_routes.py` (`TestHomeRouteOrder`), `tests/test_home_shortcuts.py`,
  `tests/test_home_scene_tiles.py`.
