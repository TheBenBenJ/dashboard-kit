"""The owner a page test needs: the source of `src/js/core/00a-owner.js` with the invented person of the fixtures.

A test that runs one file of the page in node puts `OWNER_JS` before it, or evaluates it in its own context (given by
`OWNER_ENV`), as the page puts its data before its code.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.owner import read_owner  # noqa: E402

_OWNER = read_owner(ROOT / "fixtures" / "config" / "owner.json").to_page()
_SOURCE = (ROOT / "src" / "js" / "core" / "00a-owner.js").read_text(encoding="utf-8")
OWNER_JS = f"globalThis.__rkOwner = {json.dumps(_OWNER, ensure_ascii=False)};\n{_SOURCE}\n"
OWNER_ENV = {**os.environ, "OWNER_JS": OWNER_JS}  # for a script that evaluates it in a context of its own
