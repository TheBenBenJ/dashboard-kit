# section-chat

« Discuter »: the owner talks with Claude about the section on screen: every section outside administration that has figures. Télécommande, Musique, Fichiers, Notes and Déplacements have none, or places only, with the day's figures and a memory card they write themselves.

## Inputs

- `POST /section-chat` `{"rubrique", "action", …}`: `envoyer` (`message`, `modele`), `arreter`, `relancer` (`modele`), `nouvelle`, `rouvrir` (`id`), `fiche` (`fiche`), `valider` (`id` of the answer, `numero` of the proposal, `champs` of its form). `GET /section-chat/<rubrique>` reads the panel's state.
- `data/output/brief-data.json` (the section's blocks; the day's Pacing in the health sections and À traiter), `voiture.json` and `voiture-releve.json` (Voiture), `data/stores/sante-dossier.md` (health sections only), `data/stores/section-memory.json`, `prompts/section-chat.md`.
- The `claude` program of the account running the page server, on the owner's subscription, shared with the coding agents.

## Steps

1. `build/section_chat_context.py` (pure) keeps the section's blocks, drops drawing keys, places, GPS tracks and links, masks IBANs and long references, bounds the size, and adds the latest exchanges and the memory cards: health sections read each other's, money sections too.
2. `api/section_chat/__init__.py` saves the question and an answer marked `en_cours`, then writes it in a thread: one answer at a time for the whole page.
3. `api/section_chat/engine.py` starts `claude -p` with no tool, no MCP server, no settings and no saved session, in an empty folder. The figures go through standard input, never the arguments. The first event must announce zero tool and zero server, or the answer is refused.
4. The panel (`src/js/blocks/13-section-chat.js`) reads the state every second while an answer is written. The text is drawn node by node: no HTML, link or image. `:::chiffres`, `:::barres`, `:::courbe` and `:::suites` blocks become tiles, charts and questions to touch (`13b-section-chat-blocks.js`); a chart with an unreadable point stays out.
5. A `:::proposition` block (`tache`, `rendezvous`, `fiche`, `ticket`) is read by the server (`core/section_chat_actions.py`) and shown as a form (`13c-section-chat-actions.js`). Nothing is written before the owner's button; the fields of the form are checked again, then `api/section_chat/actions.py` adds the task (`modify_tasks`), the Google Calendar event or the draft ticket, and the service adds the dated line to the memory card. Each proposal runs once; what was done is kept with the answer and sent back to the model.

## Outputs

- `data/stores/section-chats.json` (0600): one current conversation per section and the previous ones, dropped 30 days after their last message; not backed up.
- `data/stores/section-memory.json` (0600): the memory cards, written or validated by the owner; in the nightly backup.
- After validation only: a task of `routine-config.json` (then Google Tasks), an event of `agenda.calendrier_ecriture`, a draft ticket of the repository `dashboard` (long references masked: coding agents read it).
- Wire shape `PanelState` (`messages`, `anciennes`, `fiche`), typed `ChatState` in `src/js/core/00-types.js`.

## Failures

- Restart of the server (each deployment): the running answer ends with it and is asked again once at the start; after that, « Réponse interrompue » and « Relancer ».
- Usage limit: the question stays, the panel says when Claude is back. No other provider is asked: the owner agreed to Claude only.
- Claude signed out: « Se reconnecter ». No answer within 5 minutes, or a missing program: « Pas de réponse », « Relancer ».
- A validated action that fails (Google, `ticket` command): « rien n'a été ajouté, réessaie », the form stays as corrected. The event id comes from the answer, so an event whose confirmation was lost is not added twice.
- A damaged store raises instead of being replaced by an empty one. Incidents name the failure, never a text of the conversation.

## Tests

- `tests/test_section_chat.py`, `tests/test_section_chat_context.py`, `tests/test_section_chat_actions.py`, `tests/test_section_chat_screen.py`.
