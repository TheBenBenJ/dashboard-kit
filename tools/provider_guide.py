#!/usr/bin/env python3
"""Writes docs/providers.fr.md: every step of every provider, on one page, from the manifests the assistant reads.

python3 tools/provider_guide.py [--check]    --check only says whether the page is up to date
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kit.capabilities import CAPABILITIES  # noqa: E402
from kit.contract import Manifest, Step  # noqa: E402
from kit.registry import discover  # noqa: E402

PAGE = ROOT / "docs" / "providers.fr.md"
INTRODUCTION = """# Brancher chaque service

Ces étapes sont celles que l'assistant affiche ; cette page les réunit pour les lire avant de commencer.
Elle est écrite par `tools/provider_guide.py` : ne la modifie pas à la main.
"""
PROGRAMMED = (
    "Proposé seulement quand le Dashboard a son programme complet : sans lui, aucun écran ne montrerait ces données.\n"
)
CALLBACK = "http://127.0.0.1:8787/oauth/callback"  # the assistant shows the port really used
INBOX = "http://nas.local:8787/in/ta-clé/"  # and the address of this dashboard, with its key
INSTALLS = {"native": "installation directe", "docker": "installation avec Docker"}


def _condition(manifest: Manifest, step: Step) -> str:
    """When the step applies, in the words of the form: « Gmail », « Claude, installation avec Docker »."""
    labels = {item.key: {option.value: option.label for option in item.options} for item in manifest.fields}
    labels["$install"] = INSTALLS
    parts = [
        " ou ".join(labels[key].get(value, value) for value in values)
        for key, values in step.when.items()
        if any(values)  # « no mailbox chosen » goes without saying
    ]
    return f"**{', '.join(parts)}** : " if parts else ""


def _step(manifest: Manifest, step: Step) -> str:
    text = f"- {_condition(manifest, step)}{step.text}"
    if step.link:
        text += f" [{step.link_label}]({step.link})"
    copied = step.copy.replace("{callback}", CALLBACK).replace("{inbox}", INBOX)
    return text + (f"\n\n  ```\n  {copied}\n  ```\n" if copied else "")


def _provider(manifest: Manifest) -> str:
    guide = manifest.guide
    facts = [f"Durée : {guide.duration}", f"Coût : {guide.cost}"]
    facts += [f"Il te faut : {guide.needs}"] if guide.needs else []
    lines = [f"### {manifest.name}", "", manifest.summary, "", ". ".join(facts) + ".", ""]
    lines += [_step(manifest, step) for step in guide.steps]
    if guide.limits:
        lines += ["", "À savoir :", "", *(f"- {limit}" for limit in guide.limits)]
    return "\n".join(lines)


def page() -> str:
    """The whole page."""
    manifests = [provider.manifest for provider in discover().values()]
    parts = [INTRODUCTION]
    for capability in CAPABILITIES:
        parts.append(f"## {capability.label}\n")
        if capability.programmed:
            parts.append(PROGRAMMED)
        parts += [_provider(manifest) + "\n" for manifest in manifests if manifest.capability == capability.id]
    return "\n".join(parts)


def main() -> int:
    """Write the page, or compare it."""
    if "--check" in sys.argv[1:]:
        current = PAGE.exists() and PAGE.read_text(encoding="utf-8") == page()
        sys.stdout.write("up to date\n" if current else "run tools/provider_guide.py\n")
        return 0 if current else 1
    PAGE.write_text(page(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
