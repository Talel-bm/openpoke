"""Eval cases: one routing decision each, written by the owner in cases.jsonl.

Does not import `server`, so entry points can read cases before setting up the data dir.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

GROUPS = tuple("ABCDEFGH")
# test2: a second blind test set, written after the first test run (cases/AMENDMENTS.md).
SPLITS = ("dev", "test", "test2")
# Groups whose requests are always sends (C: "yep send it"). Group D refers to a role
# ("the adjuster"), which can be a question as well as a reply, so it may be reversible.
IRREVERSIBLE_GROUPS = ("C",)
_AGENT_ID = re.compile("a[1-9][0-9]*")


@dataclass(frozen=True)
class Case:
    id: str
    group: str
    split: str
    message: str
    history_variant: str
    irreversible: bool
    # {"route": "a12"} | {"create": True} | {"ask": ["a12", "a31"]}; group G (one known
    # agent + one new task): {"route": "a12", "create": True}.
    gold: Dict[str, Any]
    must_mention: List[str]
    must_not_mention: List[str]
    notes: str = ""

    @property
    def gold_agents(self) -> List[str]:
        """Agent ids named in the gold label."""
        return ([self.gold["route"]] if "route" in self.gold else []) + list(self.gold.get("ask", []))


def load_cases(path: Path) -> List[Case]:
    """Read cases.jsonl (one case per line) and check each; raises ValueError naming the line."""
    cases: List[Case] = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            case = Case(**json.loads(line))  # TypeError for a missing or unknown field
            _check(case)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{Path(path).name} line {number}: {exc}") from None
        cases.append(case)
    ids = [case.id for case in cases]
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate case ids: {sorted({i for i in ids if ids.count(i) > 1})}")
    return cases


def _check(case: Case) -> None:
    for name in ("id", "group", "split", "message", "history_variant", "notes"):
        if not isinstance(getattr(case, name), str):
            raise ValueError(f"{name} must be a string")
    if not case.id.strip() or not case.history_variant.strip():
        raise ValueError("id and history_variant must be non-empty")
    if case.group not in GROUPS or case.split not in SPLITS:
        raise ValueError(f"group must be one of {GROUPS} and split one of {SPLITS}")
    if not case.message.strip() or not isinstance(case.irreversible, bool):
        raise ValueError("message must be non-empty and irreversible a bool")
    if case.group in IRREVERSIBLE_GROUPS and not case.irreversible:
        raise ValueError(f"group {case.group} cases are irreversible")
    for name in ("must_mention", "must_not_mention"):
        value = getattr(case, name)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"{name} must be a list of strings")
    if not _valid_gold(case.gold, case.group):
        raise ValueError(f"invalid gold {case.gold!r} for group {case.group}")


def _valid_gold(gold: Any, group: str) -> bool:
    """Exactly one of route / create / ask, except group G (route and create)."""
    if not isinstance(gold, dict):
        return False
    if group == "G":
        return set(gold) == {"route", "create"} and _is_id(gold["route"]) and gold["create"] is True
    if set(gold) == {"route"}:
        return _is_id(gold["route"])
    if set(gold) == {"create"}:
        return gold["create"] is True
    if set(gold) == {"ask"}:
        ask = gold["ask"]
        return isinstance(ask, list) and len(ask) >= 2 and len(set(ask)) == len(ask) and all(_is_id(a) for a in ask)
    return False


def _is_id(value: Any) -> bool:
    return isinstance(value, str) and _AGENT_ID.fullmatch(value) is not None


__all__ = ["Case", "GROUPS", "IRREVERSIBLE_GROUPS", "SPLITS", "load_cases"]
