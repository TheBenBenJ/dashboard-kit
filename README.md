# dashboard-kit

A personal dashboard to run at home: agenda, mails, bank, weather, news, music, and routines written by the AI of your choice.
Every service is a **provider** you pick in the page: nothing is tied to one brand, and adding a service
means adding a folder.

**Installer (français)** : [docs/install.fr.md](docs/install.fr.md). **Étapes de chaque service** :
[docs/providers.fr.md](docs/providers.fr.md).

```bash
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

## What can be plugged in

| Capability | Providers |
|---|---|
| AI | A program of the machine with its own sign-in (Claude Code, Codex, OpenCode, Grok, Copilot, Vibe, Qwen Code, any command) · any OpenAI-compatible address (Ollama, LM Studio, llama.cpp, OpenAI, Mistral, OpenRouter…) · a Claude API key |
| Agenda | iCal link (Google, Outlook…) · CalDAV (iCloud, Nextcloud, Fastmail…) · Google account |
| Mails | Any IMAP mailbox (Gmail, iCloud, Orange, Free…) |
| Bank | Bankin' through the mails it sends · CSV export of any bank |
| Weather | Open-Meteo |
| News | Any RSS or Atom feed |
| Music | Spotify · Deezer · Last.fm · ListenBrainz · a server at home (Navidrome, Gonic, Airsonic: anything that speaks Subsonic) |
| Notifications | ntfy (iPhone, Android) · Discord, Slack, Home Assistant or any address that takes a JSON message |

## What can be customized

- **Routines**: a name, an instruction in your words, what the AI reads, which AI answers, and where the answer goes. Seven
  templates to start from: the day, tomorrow, mails to answer, the press, the week, the budget, or a blank one.
- **Rhythms**, of each routine and of each service: at chosen hours, every so often, or when something new came; on chosen
  days, between two hours; or only on demand. Each one keeps its last passes, and everything can be paused at once.
- **The page**: which cards the home page shows and in which order, their length, the tabs, light or dark.

## Privacy

- Everything stays in one folder of the machine (`data/`), secrets apart, readable by their owner only.
- The page never receives a saved secret, and asks for a password even at home.
- Each routine gives the AI only what you tick; mails and bank accounts are not ticked at the start.
- What the terms of a service forbid is applied, not only written: the data of Spotify and Deezer goes to no AI and is
  never written to the disk.
- A notification leaves the machine: a routine sends one only to the services you tick in it.

## Develop

```bash
python3 tools/demo.py                                  # the page with invented data, port 8899
python3 -m unittest discover -s tests -t .             # offline tests
node --test tests/page.test.mjs
ruff check . && ruff format --check . && biome check web tests && shellcheck install.sh
```

[Architecture](docs/architecture.md) · [Adding a provider](docs/adding-a-provider.md) · [Decisions](docs/decisions.md)
