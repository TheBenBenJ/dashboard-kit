"""What one Dashboard has and the others do not: each folder is a module the program loads when it is there.

`core/addons.py` says what a module can bring. The program never imports one by its name. `DASHBOARD_ADDONS` names a
folder of modules kept outside the program; it is joined here, so that `python -m addons.<name>.<file>` finds them too.
"""

from __future__ import annotations

import os

if _outside := os.environ.get("DASHBOARD_ADDONS"):
    __path__.append(_outside)
