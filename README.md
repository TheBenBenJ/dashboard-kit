# dashboard-kit

A personal dashboard to run at home: agenda, mails, bank, weather, news, and a summary of the day written by the AI of
your choice. Every service is a **provider** you pick in the page: nothing is tied to one brand, and adding a service
means adding a folder.

**Installer (français)** : [docs/install.fr.md](docs/install.fr.md). **Étapes de chaque service** :
[docs/providers.fr.md](docs/providers.fr.md).

```bash
./install.sh             # Linux and macOS: Python 3.11 or newer, nothing else
./install.sh --docker    # anywhere Docker runs
```

The installer prints an address with a setup code. Open it, choose a password, and the assistant takes you through each
service: which one, what to do on its site step by step, a test, done.

## What can be plugged in

| Capability | Providers |
|---|---|
| AI | A program of the machine with its own sign-in (Claude Code, Codex, any command) · any OpenAI-compatible address (Ollama, LM Studio, llama.cpp, OpenAI, Mistral, OpenRouter…) · a Claude API key |
| Agenda | iCal link (Google, Outlook…) · CalDAV (iCloud, Nextcloud, Fastmail…) · Google account |
| Mails | Any IMAP mailbox (Gmail, iCloud, Orange, Free…) |
| Bank | Bankin' through the mails it sends · CSV export of any bank |
| Weather | Open-Meteo |
| News | Any RSS or Atom feed |

## Privacy

- Everything stays in one folder of the machine (`data/`), secrets apart, readable by their owner only.
- The page never receives a saved secret, and asks for a password even at home.
- The AI reads only what you tick; mails and bank accounts are not ticked at the start.

## Develop

```bash
python3 tools/demo.py                                  # the page with invented data, port 8899
python3 -m unittest discover -s tests -t .             # offline tests
node --test tests/page.test.mjs
ruff check . && ruff format --check . && biome check web tests && shellcheck install.sh
```

[Architecture](docs/architecture.md) · [Adding a provider](docs/adding-a-provider.md) · [Decisions](docs/decisions.md)
