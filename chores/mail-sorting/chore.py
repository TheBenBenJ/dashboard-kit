"""Files the mails of the inbox: where the person already puts those of the same sender, else where an AI says.

The folders of the mailbox are the only rules: a mail the person moves by hand is a correction, without anything to
write here. What is kept is the mark of the mails already decided, so that none is moved twice.
"""

from collections import defaultdict

from kit.choosing import choose
from kit.chores import Change, Job
from kit.contract import ProviderError
from kit.shapes import Letter
from kit.wording import counted

DAYS = 30
SENDERS_ASKED = 100  # in one pass: the rest waits for the next one
SUBJECTS_TOLD = 3
MARKS_KEPT = 5000
MAX_FOLDERS = 40
WILD = set('*%"\\')
RULE = """Tu ranges les mails de quelqu'un. Pour chaque expéditeur, choisis le dossier où vont ses mails, d'après
son nom, son adresse et les objets de ses derniers mails.
Une personne qui lui écrit, ou un mail qui attend une réponse ou une action de sa part, ne va dans aucun dossier."""


def _folders(job: Job) -> dict[str, str]:
    """The folders of the person and what each is for."""
    lines = (line.partition(":") for line in job.text("folders").splitlines())
    found = {name.strip().strip("/"): about.strip() for name, _, about in lines if name.strip()}
    if not found:
        raise ProviderError("écris au moins un dossier")
    if len(found) > MAX_FOLDERS:
        raise ProviderError(f"garde {MAX_FOLDERS} dossiers au plus")
    for name in found:
        if WILD & set(name) or not name.isprintable() or name.upper() == "INBOX":
            raise ProviderError(f"« {name} » ne peut pas être le nom d'un dossier")
    return found


def _asked(job: Job, folders: dict[str, str], senders: dict[str, list[Letter]]) -> dict[str, str]:
    """The folder an AI gives to each address, empty when it leaves its mails alone."""
    if "ai" not in job.services or not senders:
        return {}
    told = [
        f"{letters[-1].sender} <{address}> : " + " | ".join(letter.subject for letter in letters[-SUBJECTS_TOLD:])
        for address, letters in senders.items()
    ]
    return dict(zip(senders, choose(job.services["ai"].ask, RULE, folders, told), strict=True))


def _waiting(job: Job) -> list[Letter]:
    """The mails that may leave the inbox. One already filed that is there again was put back by the person."""
    decided = set(job.memory.get("filed", []))
    if job.succeeded:  # its folders are the same: what the AI left alone is not asked again
        decided |= set(job.memory.get("left", []))
    letters, every = job.services["mail"].ask("inbox", job.number("days", DAYS)), job.text("when") == "all"
    chosen = (item for item in letters if item.address and (item.is_read or every) and not item.is_starred)
    return [item for item in chosen if item.mark not in decided]


def plan(job: Job) -> list[Change]:
    """The mails that would go to each folder, the fullest first."""
    folders, letters = _folders(job), _waiting(job)
    if not letters:
        return []
    known = job.services["mail"].ask("filed_senders", list(folders))
    unknown: defaultdict[str, list[Letter]] = defaultdict(list)
    for letter in letters:
        if letter.address.lower() not in known:
            unknown[letter.address.lower()].append(letter)
    asked = _asked(job, folders, dict(list(unknown.items())[-SENDERS_ASKED:]))
    left = [letter.mark for address, folder in asked.items() if not folder for letter in unknown[address]]
    job.memory["left"] = [*(job.memory.get("left", []) if job.succeeded else []), *left][-MARKS_KEPT:]
    return _changes(letters, {**asked, **known})


def _changes(letters: list[Letter], places: dict[str, str]) -> list[Change]:
    filed: defaultdict[str, list[Letter]] = defaultdict(list)
    for letter in letters:
        folder = places.get(letter.address.lower())
        if folder:
            filed[folder].append(letter)
    return [
        Change(
            folder,
            counted(len(some), "mail rangé", "mails rangés"),
            tuple(f"{letter.sender} : {letter.subject}" for letter in reversed(some)),
            {"ids": [letter.id for letter in some], "marks": [letter.mark for letter in some]},
        )
        for folder, some in sorted(filed.items(), key=lambda item: -len(item[1]))
    ]


def apply(job: Job, change: Change) -> None:
    """Move the mails of one folder."""
    job.services["mail"].ask("file_mails", change.target, change.details["ids"])
    job.memory["filed"] = [*job.memory.get("filed", []), *change.details["marks"]][-MARKS_KEPT:]
