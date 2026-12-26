# Development fixtures

`stores/` holds one made-up file per production store (`LEGACY_STORE_FILES` of `core/paths.py` and every
`store_path("…")` named in the code), in the exact format
the collectors write. They are the data of a worktree without production data (the server) and of
`tests/test_brief_data_baseline.py`. Everything is invented: no real name, amount, address or mail.

Every file is written on the **anchor day, Tuesday 2026-11-24, 08:30 (Paris)**. `tools/dev_data.py` installs them into
`data/stores/` and moves every ISO date (`2026-11-24`, `2026-11-24T07:45`, with or without offset), every ISO date
key and every epoch timestamp by the same number of days, so the page looks like today's. Write new dates relative to
the anchor day; a date inside a sentence or in French (« 24 novembre ») is not moved.

## Changing the data

```sh
python3 tools/dev_data.py --force --build        # (re)install every store dated today, build the page
$EDITOR data/stores/garmin.json                   # edit the installed copy, dated today
python3 build_site.py                             # or tools/capture.py … to see it
python3 tools/dev_data.py --status                # the stores changed since the install
python3 tools/dev_data.py --save garmin.json      # write it back here, dates moved back to the anchor day
python3 tools/dev_data.py --only garmin.json      # or drop the edit: reinstall that store only
```

`--status` also lists the stores the page writes itself while building, as in production (the week's workout
plan, the battery memory, the Outlook state…): save those only when the change is wanted.

Editing `fixtures/stores/` directly works too: then `--only <store>` (or `--force`) to install it. Commit a fixture
with the change that needs it, then run `tests/test_brief_data_baseline.py`. A new store gets its fixture in the same
change (`tests/test_dev_data.py` refuses a store without one, and a fixture of no store).

## Which file feeds which screen

| Screen | Stores |
| --- | --- |
| Whole page (header, Accueil, À traiter, Actu, Foot texts) | `jour.json` (what `write_brief.py` writes), `web-data.json` (quotes, feeds, weather, TV guide), `savoir.json` |
| Google Calendar color routine (no screen) | `google-calendar-colors.json` |
| Accueil reminders and agenda | `agenda.json`, `agenda-calendrier.json`, `taches-google.json`, `voiture.json`, `voiture-releve.json` (fuel), `traitements.json`, `follow-ups.json`, `courses-carrefour.json` |
| À traiter | `mails-direct.json`, `mails-extraits.json`, `a-faire-etat.json`, `banque-mouvements.json` |
| Budget, Finances, Patrimoine | `banque-soldes.json`, `banque-historique.json`, `depenses-categories.json`, `depenses-masquees.json`, `depenses-reports.json`, `remboursements-pointage.json`, `enseignes-logos.json`, `enseignes-a-trouver.json`, `emprunt-voiture.json` |
| Freelance | `freelance.json`, `freelance-dernier.json`, `freelance-sheet.json`, `missions.json` |
| Santé, Pacing, Forme | `garmin.json`, `garmin-historique.json`, `sante.json`, `sante-historique.json`, `sante-dossier.md`, `pacing-journal.json`, `traitements.json`, `seances-*.json`, `muscu-historique.json`, `exercices.json` |
| « Discuter » panel | `section-chats.json`, `section-memory.json` |
| Courses | `courses-carrefour.json`, `courses-historique.json`, `courses-suivi.json` |
| Foot, Sport | `foot-l1.json`, `compos.json`, `paris.json`, `paris-lecture.json`, `logos-equipes.json`, `sport-agenda.json`, `programme-tv.json`, `tv-souhaits.json` |
| Maison, Télécommande | `maison-index.json`, `maison-raccourcis.json`, `maison-lus.json`, `batteries.json`, `cartes.json` |
| Notes | `notes-etat.json`, `coches-partagees.json` ; the notes themselves come from the keychain, so a capture reads the invented ones of `tools/capture_demo_media.py` (Musique too) |
| Voiture, Fichiers, Télécommande | `voiture.json`, `maison-index.json`, `maison-raccourcis.json` ; the live car reading, the listed files and the accessory states are the invented ones of `tools/capture_demo_tools.py` |
| Notifications (admin) | `problems.json`, `problems-seen.json` |
| Trips (disabled, `TRIPS_ENABLED`) | `deplacements.json`, `deplacements-historique.json`, `deplacements-releve.json` |

The admin screens that read the server itself (System, tickets, notifications groups) use the capture options
`--demo-tickets` and `--demo-notifications` of `tools/capture.py`.
