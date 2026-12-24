# Decisions

Each one with its reason. Change it here when it changes.

1. **A new repository, not a fork of the owner's dashboard.** That one is built around one person's services, data names
   and habits. Here nothing personal may enter: names and data in tests and in the demo are invented.
2. **Capability → provider → connection.** The screens depend on six capabilities, never on a brand. Adding a service
   adds a folder; the assistant, the settings and the documentation come from its manifest.
3. **No package, no build step.** Python's standard library and the browser's modules. A friend installs it with one
   command, nothing breaks at the next update of a dependency, and the code that holds the passwords can be read whole.
   The price: HTTP requests, iCalendar and IMAP are read by our own small modules, which the tests cover. This is also
   why the Claude API is called over plain HTTP rather than with its SDK.
4. **Two ways to install, one program.** `install.sh` where Python exists: lighter, and an AI program already signed in on
   the machine works at once. Docker elsewhere, and for Windows.
5. **An AI subscription is used through the vendor's own program, unmodified, started as a command.** Anthropic does not
   allow another application to offer its sign-in, nor to collect or keep its tokens
   ([legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)); a person may sign in to Claude Code
   themselves and run it. So the dashboard never asks for a token: the person signs in inside the program, and gives the
   command. The same door serves Codex or any other tool. `ANTHROPIC_API_KEY` is removed from the environment of
   Claude: with it, the run would be billed to the key.
6. **The preset commands cut tools, files and settings.** The question holds mail subjects and article titles written by
   strangers: the program may only answer.
7. **Mails and bank are not shared with the AI at the start.** The person ticks them.
8. **A password from the first opening, even at home.** The page shows accounts and can choose a command to run.
9. **Google Agenda: the secret link first, the Google application second.** The link takes two minutes. For every calendar
   at once, the guide uses Google's « Personal mode »: no review by Google, no access that expires after 7 days.
10. **Bankin' through its mails.** No access to the bank and no key to ask for: its daily mail gives the balances and its
    alerts the operations. The mailbox is read only, and nothing is marked as read.
11. **Left out of the first version**: Strava (creating an application there now asks for a paid subscription) and Garmin,
    whose access rules need a closer look; Outlook.com mails (Microsoft refuses passwords over IMAP: it needs an
    application of its own); home automation.
