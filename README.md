# dashboard-kit

A personal dashboard that runs on your own machine: agenda, tasks, mails, budget, health, medicines, notes, weather, news and
music on one screen, and routines written by the AI of your choice. Every part of the page lets you pick its
**providers**: nothing is tied to one brand, and adding a service means adding a folder.

<p>
  <img src="docs/images/home.jpg" width="70%" alt="The home page on a computer, with invented data">
  <img src="docs/images/home-phone.jpg" width="19%" alt="The home page on a phone, dark">
</p>

**[Watch the film](docs/demo.mp4)** (80 seconds, in French, with invented data): the installation, the page, the settings.

**Installer (français)** : [docs/install.fr.md](docs/install.fr.md). **Étapes de chaque service** :
[docs/providers.fr.md](docs/providers.fr.md).

```bash
git clone https://github.com/TheBenBenJ/dashboard-kit.git && cd dashboard-kit
./install.sh             # Linux and macOS: Python 3.11 or newer, nothing else
./install.sh --docker    # anywhere Docker runs
./install.sh --with claude   # or codex, opencode, grok: the agent searches the machine and fills the dashboard with you
```

The installer prints an address with a setup code. Open it, choose a password, and the assistant takes you through each
service: which one, what to do on its site step by step, a test, done. The AI programs and local models the machine already
has are found, and plugged in at one touch.

**With an agent**: open this folder in Claude Code, Codex, OpenCode or Grok and say « installe mon Dashboard ». It follows
[docs/agent-setup.md](docs/agent-setup.md): it asks before looking, finds what the machine knows (AI programs, mailboxes,
calendars, feeds, bank exports, music server), plugs in what is complete and leaves the rest ready in the page for you to
type the passwords. Its door is `configure.py`, which never shows a secret nor what the services contain.

The page is a whole program of its own (`engine/`), which the kit fills and runs. `KIT_PROGRAM=none` starts the kit with
its former, smaller page instead: the only one that shows the parts marked ¹.

## What can be plugged in

| Capability | Providers |
|---|---|
| AI | A program of the machine with its own sign-in (Claude Code, Codex, OpenCode, Grok, Copilot, Vibe, Qwen Code, any command) · any OpenAI-compatible address (Ollama, LM Studio, llama.cpp, OpenAI, Mistral, OpenRouter…) · a Claude API key |
| Agenda | iCal link (Google, Outlook…) · CalDAV (iCloud, Nextcloud, Fastmail…) · Google account · public holidays, and French school holidays |
| Mails | Any IMAP mailbox (Gmail, iCloud, Yahoo, Orange, Free, SFR, Bouygues Telecom, La Poste, Infomaniak, OVHcloud…) |
| Bank | Bankin' through the mails it sends · OFX or CSV export of any bank |
| Wealth | The figures typed in the page: loan, placements, property · ¹ Your own documents (statements, loan offer, estimate) or records written by hand: what you own, what you owe, the schedule of each loan |
| Weather | Open-Meteo (with the model of Météo-France or of six others) · MET Norway · OpenWeather |
| News | About 90 feeds of newspapers sorted by section, and any RSS or Atom address · Google News, by section or subject · FreshRSS or Miniflux · Mastodon · Hacker News |
| Music | Spotify · Deezer · Last.fm · ListenBrainz · a server at home (Navidrome, Gonic, Airsonic: anything that speaks Subsonic) |
| Health | Any watch that writes to Health Connect (Android) or Apple Health (iPhone): Xiaomi, Garmin, Apple, Samsung…, sent by the phone itself · Strava · Intervals.icu |
| Treatment | Your prescriptions, imported as a photo or a PDF, or a list written by hand: what is left of each box, when to go to the pharmacy, which prescription to renew. One list per person you look after |
| Medical file | ¹ Your own papers (test results, letters, vaccination record, invitations) or records written by hand: the next consultation with what you want to raise, and one page to show the doctor |
| Car | Home Assistant, which reads many brands, and the due dates typed in the page · ¹ Your car's papers (registration, bills, insurance, inspection) or records written by hand: what is due, monthly cost, logbook |
| Groceries | The order mails of Carrefour Drive, HelloFresh, PrepMyMeal and Uber Eats · ¹ Your regular products and orders (receipts, lists, or mails): the list ticks itself by aisle when a product is due again, and plans a day |
| Files | iCloud Drive (on a Mac), or any folder of the machine, OneDrive included · Google Drive · Nextcloud, kDrive or any WebDAV server · Dropbox |
| Notes | Written in the page, with boxes to tick · Apple's Notes (on a Mac), Obsidian, an export of Google Keep, or any folder of texts · Joplin · Notion · Nextcloud Notes |
| Notifications | ntfy (iPhone, Android) · Telegram · Discord, Slack, Home Assistant or any address that takes a JSON message |

## What can be customized

- **Services**: one square per brand, with its logo: those plugged in, what the machine already has, and all the others with
  a « + ». An account that opens several things (iCloud, Nextcloud) is asked for its password once.
- **Parts made from your documents** ¹: import a PDF, a photo, a sheet or a mail, add a word of context, and the AI you name
  proposes records. You check, correct and accept them: nothing is written before. Or write them by hand, without any AI.
- **Routines**: a name, an instruction in your words, what the AI reads, which AI answers, and where the answer goes. Seven
  templates to start from: the day, tomorrow, mails to answer, the press, the week, the budget, or a blank one.
- **Routines that act**, each installed in one touch: « Ranger mes titres aimés » (playlists), « Trier mes mails » (into
  your folders, from your habits and, if you want, with an AI, one at home included), « Garder les pièces jointes » (into
  a folder or a drive), « Ranger un dossier » (downloads that pile up) and « Mettre mes réservations dans l'agenda »
  (trains, hotels, tables booked by mail, corrected or taken out when a mail says so). Each says which services it depends on, plugs in
  the missing one, and shows what it would do before doing it. A folder of your own can add one:
  [adding a chore](docs/adding-a-chore.md).
- **Synchronisation**: how often each service is read, chosen on its line, the same for all, or the one advised for each.
  Every so often, at chosen hours, on chosen days, between two hours, or only on demand; the routines too, and when
  something new came. Each one keeps its last passes, and everything can be paused at once.
- **Each card**: its « … » menu names what feeds it, plugs in another source, or mutes one without losing its settings.
- **The page**: what the home page shows, the order of the answers of your routines, the screens of the menu, light or dark.
- **The budget**: an amount by category, and for each spending its category, its week, or whether it counts at all.

## Privacy

- Everything stays in one folder of the machine (`data/`), secrets apart, readable by their owner only.
- The page never receives a saved secret, and asks for a password even at home.
- Photos and covers come from the sites that publish them. Brand logos are asked to Google by the name of the site: one
  switch turns them off.
- Each routine gives the AI only what you tick; mails, bank accounts, health, medicines, files and notes are not ticked
  at the start. Of the files, it gets the names, never the content.
- A note that seems to hold a code (password, door, bank card) stays hidden until you touch it, and never goes to an AI.
  What is read from Notes, Obsidian, Joplin, Notion or Nextcloud is not copied to the disk.
- Google Drive and Dropbox give the names of the files, their dates and their folders: the access asked for cannot open one.
- A document you import stays on the machine, and is read by the one AI you name, when you import it.
- A phone sends its measures straight to the dashboard, to an address that holds a key of its own.
- What the terms of a service forbid is applied, not only written: the data of Spotify, Deezer and Strava goes to no AI
  and is never written to the disk.
- A notification leaves the machine: a routine sends one only to the services you tick in it.

## Develop

```bash
python3 tools/demo.py                                  # the page with invented data, port 8899
python3 -m unittest discover -s tests -t .             # offline tests
node --test tests/page.test.mjs
tools/verify.sh                                        # the checks above and the linters, as the CI
python3 -m unittest discover -s e2e -t .               # the same dashboard in a real browser
```

The browser tests plug in every service by its form, against an invented internet. They need Playwright, in a virtual
environment: `pip install playwright && playwright install chromium`. With `pip install imageio-ffmpeg` too,
`python3 -m tools.film FOLDER` makes the film again after a change of the interface.

`web/page/` comes from another dashboard, through an export: change what the kit decides for it in `web/seams/`, never there.

[Architecture](docs/architecture.md) · [Adding a provider](docs/adding-a-provider.md) · [Adding a chore](docs/adding-a-chore.md) · [Decisions](docs/decisions.md)

## Licence

[MIT](LICENSE): use it, change it, share it, as long as the licence text goes with it.

## Made with

[Geist](https://github.com/vercel/geist-font) ([OFL](web/fonts/OFL.txt)) and
[Phosphor Icons](https://github.com/phosphor-icons/core) ([MIT](web/PHOSPHOR-LICENSE.txt)).
