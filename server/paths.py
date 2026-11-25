"""Filesystem locations for persisted server state."""

from __future__ import annotations

import os
from pathlib import Path

_DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"


def get_data_dir() -> Path:
    """Return the data directory, honouring OPENPOKE_DATA_DIR when set.

    Read from the process environment only (not .env). Modules call this at
    import time, so the variable must be set before `server` is imported.
    """
    override = os.getenv("OPENPOKE_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return _DEFAULT_DATA_DIR
