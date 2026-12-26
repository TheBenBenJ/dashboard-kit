"""What one Dashboard has and the others do not: each folder is a module the program loads when it is there."""

from __future__ import annotations

import os

if _outside := os.environ.get("DASHBOARD_ADDONS"):
    __path__.append(_outside)
