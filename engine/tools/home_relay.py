#!/usr/bin/env python3
"""Mac: run a request of the Home relay, for the Home tab served by a Linux server (mac/home-relay.sh of the home-server
repository).

JSON request on stdin, JSON answer on stdout, using functions of server.py: list of the Home folder, "State" reads,
launch of a shortcut from the allow-list, which is checked here, on the Mac.
"""

from __future__ import annotations

import json
import sys
import sys as _sys
from pathlib import Path as _Path

if str(_Path(__file__).resolve().parent.parent) not in _sys.path:
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from api import home  # importing starts nothing: the server only runs from server.py __main__

DEFAULT_DELAY_SECONDS = 10  # between a shortcut and its follow-up (same bounds as api/write/__init__.py)
MIN_DELAY_SECONDS = 1.0
MAX_DELAY_SECONDS = 60.0

d = json.load(sys.stdin)
r = {"id": d.get("id")}
if d.get("type") == "liste":
    r["noms"] = home.home_shortcuts(refresh=True)
elif d.get("type") == "etats":
    r["etat"] = home.home_state()
elif d.get("type") == "lancer":
    r["resultat"] = home.run_home_shortcut(
        str(d.get("nom", "")),
        str(d.get("puis") or ""),
        min(max(float(d.get("delai") or DEFAULT_DELAY_SECONDS), MIN_DELAY_SECONDS), MAX_DELAY_SECONDS),
    )
else:
    r["erreur"] = "demande inconnue"
sys.stdout.write(json.dumps(r, ensure_ascii=False))
