# Decisions

Each one with its reason. Change it here when it changes.

1. **A new repository, not a fork of the owner's dashboard.** That one is built around one person's services, data names
   and habits. Here nothing personal may enter: names and data in tests and in the demo are invented. The page itself is
   shared (decision 24).
2. **Capability → provider → connection.** The screens depend on a few capabilities, never on a brand. Adding a service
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
6. **The preset commands cut tools and files.** The question holds mail subjects and article titles written by strangers:
   the program may only answer. A preset is trusted once the program was run against a stand-in for its service that
   records the tools announced, never on the name of an option: Grok's `--tools ""` cuts nothing, Codex's read-only
   sandbox still reads the files, and Antigravity's `--mode plan` has no effect with `--disable-slash-commands`: it read a
   file and ran a command. Codex keeps `apply_patch`, which its sandbox refuses. A program whose tools cannot be cut, or
   that was not run this way (Antigravity, Copilot, Vibe, Qwen Code), carries a `caution` and is never plugged in at one
   touch.
7. **Mails and bank are not shared with the AI at the start.** A routine reads only what is ticked in it. The first
   routine reads the agenda, the weather and the news; the templates that read mails or accounts are chosen by the person.
8. **A password from the first opening, even at home.** The page shows accounts and can choose a command to run.
9. **Google Agenda: the secret link first, the Google application second.** The link takes two minutes. For every calendar
   at once, the guide uses Google's « Personal mode »: no review by Google, no access that expires after 7 days.
10. **Bankin' through its mails.** No access to the bank and no key to ask for: its daily mail gives the balances and its
    alerts the operations. To show the mails and the bank, the mailbox is read only, and nothing is
    marked as read.
11. **Left out of the first version**: Outlook.com mails (Microsoft refuses passwords over IMAP: it needs an application of
    its own); home automation. Strava and the watches came later (32).
12. **Everything that passes has a rhythm of its own, with one form.** Reading a service and asking the AI use the same
    `Schedule`. Five minutes at least; five new tries in a row at most, so that a wrong password does not lock an account.
13. **A chosen AI that is unplugged is not replaced by another.** The routine fails and says so: its data may be private,
    and going from a local model to a cloud one is the person's decision. « Par défaut » is the first AI plugged in.
14. **« Quand il y a du nouveau » looks at what was read, not at a push from the service.** No service has to reach the
    machine at home, which stays closed to the outside.
15. **Notifications: ntfy first, then a web address.** ntfy needs neither an account nor a key, and its server can be the
    person's own. Discord, Slack and home automation share one provider, since each is an address that takes a message.
16. **What the machine already has is offered, never plugged in by itself.** Using a subscription is the person's decision,
    and a program that is installed may not be signed in: the usual test says so. The model of a local server is written
    down when it is plugged in, because the first of its list changes with each download.
17. **In Docker, the AI programs are installed in the container.** It does not see those of the machine, and sharing the
    person's own sign-in folder with it would be handing over a credential. Only those that run on the Node.js of the
    image are offered: Claude, Codex and OpenCode.
18. **The terms of a service are applied by the core.** Spotify
    ([terms](https://developer.spotify.com/terms), read on 24 December 2026) and Deezer
    ([terms](https://developers.deezer.com/termsofuse), idem) forbid giving their data to an AI and keeping a copy:
    `forbids` keeps it out of the routines and off the disk, so nobody breaks a rule by ticking a box. Last.fm,
    ListenBrainz and a server at home have no such rule: they are the way to let the AI read what was played, and
    Spotify and Deezer can both feed Last.fm.
19. **Covers are shown whole, from the address the service gives.** Nothing is copied, cropped or drawn over: the terms of
    Spotify and Deezer ask for it. A server at home has none, since its pictures need the password. It also keeps its
    plays by album: an album then stands where the others give a track.
20. **Left out of music**: Apple Music, TIDAL, Qobuz and YouTube Music, whose access was not checked; SoundCloud, which
    gives no history.
21. **An agent installs through `configure.py`, not through the files.** It sends what it reads to its model: so the
    command never shows a secret nor a content, takes no secret in clear, and names what is hidden without its value. The
    rules of `.claude/settings.json` that forbid reading `data/` and the usual password stores are a second barrier, not
    the first: another agent does not read them.
22. **The search is code, the agent completes it.** The settings files of Thunderbird, GNOME and Newsboat were checked in
    the source of these programs; a private calendar link goes from the file to the dashboard without the agent seeing it,
    and a small local model finds the same thing as a big one. The agent adds what code cannot know: the questions, the
    choice between services, the routines.
23. **What only the person can give is prepared, not asked in the conversation.** A password typed to an agent is in its
    history and at its provider's. « À compléter » opens the form with all the rest filled in, next to its steps.
24. **The page is the owner's, never written again.** A second page made for the kit looked like another product and would
    have doubled every later change. The price: French keys in the data the page reads, a contract of that page
    (`kit/page/`). It was first an exported copy; decision 52 replaced the copy.
25. **Every part of the page has several sources, and says which one feeds it.** The « … » menu of a card opens its
    sources: plug one in, mute one without losing its settings, read it again. A weather needs one source at a time;
    everything else adds up, each article and each track once.
26. **Pictures come straight from the sites that publish them.** The browser asks the newspaper for its photo and the music
    service for its cover, so those sites see the address of the house, as when they are visited. Brand logos are asked
    to Google by the name of the site, which tells it the banks and the shops: the assistant says so at its first step,
    and one switch turns them off.
27. **Newspapers are a list that was read, not guessed.** Each feed of `news-rss` was opened and its title compared with its
    name. Left out: those whose site refuses a program (Sud Ouest, Les Échos, L'Usine nouvelle, Le Télégramme,
    Paris-Normandie). Any other address can be typed.
28. **Left out after a look**: Outlook.com mails, because declaring an application now needs a Microsoft organisation;
    Firefly III, whose documentation could not be read by a program, though its bank exports can be imported; a direct
    connection to banks, which needs a contract or a paid service.
29. **One advised rhythm by service, and one place to change it.** A provider says how often its service deserves to be
    read (`refresh_minutes`); nothing is asked while plugging in, but everything can be chosen: in the form, on the line
    of the service, for all at once. Back to « Conseillée » forgets the choice rather than copying the number, so that a
    better advice in a later version is followed.
30. **The browser tests are apart from the offline ones.** Playwright weighs hundreds of megabytes, while the dashboard needs
    nothing but Python: `tests/` stays runnable anywhere, `e2e/` runs in the CI and where Playwright is installed.
31. **The film is a script, not a recording.** `tools/film/` drives the real pages with invented data, so it is made again in
    two minutes when the interface changes. One scene at a time, its browser closed after it: filmed together, they take
    more memory than a small server has.
32. **The watches arrive through the phone.** Xiaomi has no public access to its data, and Garmin gives its own to companies
    only; the programs that sign in with the password of the person broke in 2026. Both write to Health Connect or Apple
    Health, as almost every watch does, and an application of the phone sends it from there: one door for all, with no
    password. The dashboard cannot ask a phone, so it has an address that receives (`kit/inbox.py`), whose key opens
    nothing else. Strava stays a choice, for who pays its subscription; its terms forbid the AI and the disk.
33. **Health is shown, never judged.** What was measured, averages, and no goal, score or advice: a dashboard does not know
    why somebody rests. The AI is told the same in every routine (`kit/question.py`).
34. **The medicines are a list the person writes, and it only counts.** What is left, the day to go to the pharmacy, the end
    of a prescription: never a dose, a reminder to take or a word on a missed one, which belong to a doctor or a
    pharmacist. No service gives this list, so the page has a form (`edit` of a provider), and each count starts again from
    the last box looked at. Its screen is out of the menu until a list is plugged in, and no routine reads it unless ticked.
35. **Files are found here and opened where they live.** The screen holds the names of the last 2000 files changed: enough to
    search without waiting. Google Drive and Dropbox are asked for the names only, and their own page opens the file. A
    folder or a WebDAV server has no page, so the dashboard gives the content itself: only of a listed file, and what is
    neither a picture, a PDF nor a text is saved, since a web page would run with the rights of this one.
    **iCloud Drive is the folder of a Mac**: Apple opens it to no other program, and the tools that sign in ask for the
    password of the Apple account, which this dashboard never does. OneDrive goes through its folder too: Microsoft now
    asks for an Azure account to declare an application.
36. **Notes are read where they are, and one that holds a code says nothing by itself.** A rule of the core
    (`kit/notes.py`) looks for passwords, door codes, cards, IBAN and keys: such a note is emptied before it goes to the page
    with the others, is given whole when the person touches it, and no routine ever receives it. Hiding one for nothing costs a
    touch. For the same reason nothing read from a service of notes is copied to the disk: `copied` is false for the
    capability, so that a new provider cannot forget it. The notes written in the page are kept, as they exist nowhere else.
    **Apple's Notes are read on a Mac only**, by its own application: iCloud opens them to no other program. **Google Keep
    comes by its export**: its interface is for the administrators of companies. The tools that go around both ask for the
    password of the account, which this dashboard never does.
37. **The page brings its whole program.** It was first exported alone, and the kit wrote again what feeds it: each screen was
    made twice, and never came out the same. The kit can now run the program the page comes from, exported without its
    owner (`engine/`): one code, two installations, whose only difference is their data and their settings. It has
    processes of its own (`kit/engine.py`), because its names and its pace are not the kit's, and a failure in it must not
    close the settings. It was first brought by an export and never edited here; it is now edited here directly, with its
    own checks (`engine/tools/verify.sh`), while what belongs to one installation alone lives in modules (decision 51).
    The proof is a comparison: a dashboard moved in with `configure.py bring` gives the same page data as before.
38. **A home is driven through its own hub, never device by device.** Home Assistant and Homebridge already know the lamps,
    the rooms and the scenes; speaking to each brand would mean one provider and one account per brand, and a second place
    to pair everything. Apple's Home opens to no program but the shortcuts of a Mac. A switch only reaches what the service
    listed, and what a silent service said last is not shown as the state of a lamp, nor of a lock.
39. **A car is read through Home Assistant, never through its maker.** Each brand has its own account, its own rhythm and
    interfaces that close without warning; Home Assistant follows them for many brands at once. Its readings have no
    common name, so they are recognised by their kind, their unit and a few words of French and English, and what is not
    found is left out. The car is never woken up nor driven from here. An AI is told its levels, never where it is.
40. **The services are shown as squares, by brand.** A person thinks « I have an iCloud account », not « I need a CalDAV
    provider »: the settings show the logos, those plugged in first, then what the machine has, then all the others with
    a « + ». One card for each thing the dashboard shows remains one touch away. The same access is asked once: iCloud's
    password opens the mails and the agenda, Nextcloud's the files, the agenda and the notes. It is lent inside a brand
    only, between the providers its line names. The logos come from the same place as those of the page, and a brand
    without a sharp one names another of its own sites.
41. **A routine that acts declares what it depends on, and its trial cannot write.** « Sort my music » needs a service that
    can create playlists, not Spotify: it names abilities, and the core finds who has them, asks the site of the service
    for the access that is missing, and refuses one whose terms do not allow it. A chore says what it would do before it
    does it; the core refuses any writing until then, so a trial is safe with a chore nobody has read. What it did is
    written in its journal, without the titles or names a service forbids to copy.
42. **Spotify's titles are sorted without their genre.** It no longer gives genres, forbids an AI from reading its data, and
    forbids handing them to another service, where a genre could be looked up. Its liked titles are sorted by decade, year
    or artist; a music server at home, which knows its genres and forbids nothing, can sort by genre too.
43. **The mailbox holds the rules of its own sorting.** A sender goes where the person last put one of its mails: moving a
    mail by hand is the correction, in any mail program, and there is no list of rules to keep up to date. An AI is asked
    for new senders only, with their name and subjects, and may only name one of the person's folders. By default a mail
    moves once it was read, never twice, and nothing is deleted: a server that cannot move a mail safely is left alone.
44. **What a routine files can always be undone by hand.** It moves or copies, and never deletes, renames nor replaces: a
    name already taken gets a number. It keeps a mark of what it filed: what the person puts back, throws away or files
    elsewhere is their decision, and is left as it is. Google Drive opens to it only the folders it made itself: the
    access that would open the others also reads every document.
45. **A booking is read from what the mail says to programs, and by an AI only as a last resort.** Carriers and hotels often
    write their bookings in the mail itself (schema.org): exact, free, and no one else reads them. Other mails go to an AI
    only if the person chose one, and only when their subject speaks of a booking; a day the mail does not name is refused.
    The routine changes only the events it wrote, under a name of its own: one the person deletes never comes back, and
    what the calendar already holds is not written twice.
46. **What no service gives comes from the person's documents.** Banks, lenders and insurers have no access a person may
    use, but they all send papers. A document and a word of context are read by the AI the person names for it, which
    proposes records; the person checks each one, with the words that prove it, and nothing is written before. By hand
    works as well, without any AI. The words of a PDF are read by the kit itself: what a machine at home can read never
    has to leave it as a picture, and there is still no package to install.
47. **The dashboard counts, it does not advise.** « Patrimoine » adds up what the records say on the day they say it, works
    out a loan from its offer, and places the total among households of the same age with the public figures of INSEE. It
    recommends no placement, and shows no price it was not given.
48. **The medical file arranges, it does not interpret.** A result is shown as the laboratory wrote it, with its reference
    next to it and the value before: no colour, no arrow, no word says whether it is good. The person writes what they want
    to raise, and one page holds what a doctor asks first. A dose is copied from the prescription, checked by the person,
    and the dashboard only counts boxes and days.
49. **An order is read in the mail of the shop, by who shows it.** No shop of food opens an interface to its customers, and
    each writes a confirmation. The kit only knows who writes and which subjects speak of an order; the program already
    reads what they say, so the mails are given to it whole instead of being understood twice. An AI is told the shop, the
    subject and the day, never the rest: a receipt holds an address and a means of payment.
50. **A record completes a screen, it never makes a second one.** The program of the page has its own screens for a loan, a
    car or a wealth, with a few figures typed in their settings. The records of the kit are given to it and take the place
    of the same figures there: what a document says is imported once and shown where one already looks. They stay written
    in the kit alone, so that each thing has one place to be corrected.
51. **What one installation has alone is a module, not a fork.** The screens that watch a server, or a source only one person
    may read, do not belong in a program everybody installs, and a copy of the program changed on the side would conflict
    at each version. The program finds modules in a folder and asks them for screens, addresses, tasks, scripts and
    styles; it names none, and runs without any.
52. **The program is the only place of a component.** Decision 24 kept an exported copy of the page for the settings, and a
    correction made in the program never reached them: thirty style and script files had already drifted. The
    server now reads the program's own files and keeps what the settings use. What differs is a decision with a name, that a
    seam replaces, never a component written a second time. The price: the settings need `engine/`, their script is a little
    longer than the export was, and a change of the program is seen in both at once, which is the purpose.
