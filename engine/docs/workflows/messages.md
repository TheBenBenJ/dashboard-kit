# messages

Reminds the owner of the upcoming events agreed in their WhatsApp and Messages conversations, and of the missed calls
nobody returned, in « À traiter », like the mails that ask for a gesture.

## Inputs
- On the Mac only: `~/Library/Messages/chat.db` (iMessage, SMS, RCS synced by iCloud) and WhatsApp for Mac's
  `~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared/ChatStorage.sqlite`, read-only, by the app
  « Dashboard messages » compiled from `collectors/mac/messages-reader.swift`. That app alone holds the Full Disk Access
  and the Contacts access (names of the Messages handles). No WhatsApp API, no linked device: nothing to get banned.
- On the Mac only, by the same app: the call history `~/Library/Application Support/CallHistoryDB/
  CallHistory.storedata` (the iPhone's calls synced by iCloud, table `ZCALLRECORD`; the query uses only the columns
  present). No voicemail: the Mac keeps none in a known folder.
- The optional `messages` section of `config/routine-config.json`: `jours` (3), `par_conversation` (12),
  `conversations` (40).
- On the server, `write_brief.py` reads the relayed `dashboard-messages.json` from `DASHBOARD_MAC_RELAY`
  (`core/paths.py` `mac_relay_path`), and the mails' ticks and mutes (`mails.traites`, `mails.ignores`).

## Steps
1. Mac, every 5 minutes (a launch agent): `python3 collectors/messages.py --relay` compiles the app
   when its source changed (a rebuild asks for the accesses again), starts it with `open`, reads its raw output and
   deletes it.
2. Pure (`build_relay`): messages without words dropped, grouped by conversation (`<source>:<chat>`), the last 12 in
   time order, only the conversations where someone else wrote, the 40 most recent; calls grouped by caller (an
   e-mail, or the number's last 9 digits), keeping the incoming unanswered calls after the last call that reached
   someone or that the owner made (`build_missed_calls`): contacts always, numbers missing from the contacts from their
   second call, never a hidden number or a call flagged as junk (the junk flag is set when the column holds a value
   above zero; a NULL value reads as not junk; with the column absent the junk status is unknown: only the contacts
   are then kept); written as
   `~/Library/Caches/dashboard-messages.json` (mode 600, `core/messages_relay.py` shapes).
3. The relay pushes it through the `mac-exchange` door into `/var/lib/routines/data/mac-relay` (one more allowed name).
4. Server, every 10 minutes (`write_brief_parts/message_pipeline.py`): each conversation is read by the local model
   (`MESSAGE_EVENT_PROMPT`) once per change of its messages (digest cached in `redaction-cache.json` under
   `messages`), 8 readings per pass at most. The model lists every event of the conversation (`evenements`, 5 at most)
   and distinguishes real calendar events (`agenda: true`, with optional `heure`, `fin`, `lieu`) from dated
   tasks/reminders (`agenda: false`, e.g. a payment). It sees the day a message was sent, never its hour, and an hour
   it gives is kept only when a message states it (`core/stated_times.py`), else the event lasts the day.
5. Pure + Google Calendar (`core/message_calendar.py`): an event leaves once it is over (after its
   end, one hour when none is said; after its day without an hour), priority from the event's
   day (today or tomorrow Urgent, within 7 days Cette semaine, later Info), a ticked event (`cle` `<conversation>#<day>`, one per
   event) hidden until a newer message, muted conversations skipped. Upcoming `agenda: true` events with a valid date are created/updated in Google Calendar
   (`agenda.calendrier_ecriture`, state in `data/stores/messages-agenda.json`, no duplicates, deleted events never
   recreated) and marked `dans_agenda: true` so `build_pipeline/inbox.py` does not duplicate them in « Rappels »;
   `agenda: false` reminders stay in « Rappels ». On a Google Calendar failure, an incident is logged and the reminder
   stays visible until the next pass. Merged with the mails' items by urgency. Each caller to call back gives « 2 appels manqués de X », to do « Rappeler X », without the model: Urgent from 2 missed
   calls, else Cette semaine; hidden by « C'est fait » until a newer missed call, muted by name or number.

## Outputs
- `dashboard-messages.json` (English keys, Mac → server contract, never sent to the page).
- Items of the « À traiter » `items` block of `jour.json` (`InboxItem`, the mails' wire keys): `app` WhatsApp or
  Messages, `lien` `https://wa.me/<number>` for a WhatsApp person, `domaine` for the app's logo, and a note line.
  Only the event's summary reaches the page, never the messages. A call's item (`cle` `call:<numéro>:<dernier appel
  manqué>`, `app` Téléphone, FaceTime or WhatsApp) links to `tel:<number>` (the sheet's « Appeler X ») or to WhatsApp.
  The key holds the last missed call's instant: « C'est fait » hides that reminder only, a newer missed call is a new
  key, shown again even on the same day.

## Failures
- Mac asleep: the last relay stays; older than 26 h, an incident in `data/logs/incidents.json`.
- Access refused (`denied`), WhatsApp schema changed (`error: …`), call history without its required columns
  (`error: unknown call history layout`), reader or compile failure (`error` of the relay, last conversations and
  calls kept): one incident each; the other sources go on. WhatsApp not installed (`missing`): silent.
- Full Disk Access missing (`messages` `denied`, as after each rebuild of the app) or a macOS window left without an
  answer (`TimeoutExpired`): macOS asks for WhatsApp's data at every launch, so the unattended relay starts the app
  once every 6 hours only and leaves the last relay as it is. The command typed in a Terminal starts it at once;
  the 5-minute rhythm resumes after the first reading with the access. A reading the app writes after the time
  limit is deleted at the next pass.
- Call history without the junk column (`no junk filter`): the calls are still read, only the contacts are kept, and
  one incident says so; the messages are not affected.
- Local model down: the cached readings stay, new conversations wait (« en attente du modèle » in the note).
- Damaged relay file: an incident, no message item.

## Tests
- `tests/test_stated_times.py` (hours written in a text), `tests/test_messages_relay.py` (relay shapes, `build_relay`, `build_missed_calls`, the Mac entry point with the app
  mocked), `tests/test_message_calendar.py` (Google Calendar event payloads, matching, idempotent create/update/adopt/delete),
  and `tests/test_message_pipeline.py` (rules, cache, event/calendar and call items, incidents, with the model mocked).
