"""Test setup: isolate all persisted state in a temp data dir.

Modules under server/ resolve their data paths at import time, so
OPENPOKE_DATA_DIR must be set here, before any test imports `server`.
It is overridden unconditionally so tests can never touch server/data/.
"""

from __future__ import annotations

import os
import shutil
import tempfile

_TEST_DATA_DIR = tempfile.mkdtemp(prefix="openpoke-test-data-")
os.environ["OPENPOKE_DATA_DIR"] = _TEST_DATA_DIR


def pytest_sessionfinish(session, exitstatus) -> None:
    shutil.rmtree(_TEST_DATA_DIR, ignore_errors=True)
