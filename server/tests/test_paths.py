"""Tests for the configurable data directory (server/paths.py)."""

from __future__ import annotations

import importlib
import os
from pathlib import Path

import pytest

import server
from server.paths import get_data_dir

# Every module that persists state and the attribute holding its data dir.
_DATA_DIR_MODULES = [
    "server.services.conversation.log",
    "server.services.conversation.summarization.working_memory_log",
    "server.services.execution.log_store",
    "server.services.execution.roster",
    "server.services.gmail.importance_watcher",
    "server.services.timezone_store",
    "server.services.triggers",
]


def test_default_is_upstream_location(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENPOKE_DATA_DIR", raising=False)
    assert get_data_dir() == Path(server.__file__).resolve().parent / "data"


def test_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("OPENPOKE_DATA_DIR", str(tmp_path))
    assert get_data_dir() == tmp_path.resolve()


def test_empty_env_falls_back_to_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENPOKE_DATA_DIR", "")
    assert get_data_dir() == Path(server.__file__).resolve().parent / "data"


@pytest.mark.parametrize("module_name", _DATA_DIR_MODULES)
def test_modules_use_configured_data_dir(module_name: str) -> None:
    module = importlib.import_module(module_name)
    expected = Path(os.environ["OPENPOKE_DATA_DIR"]).resolve()
    assert module._DATA_DIR == expected
