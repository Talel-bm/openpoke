"""Tests for deterministic agent cards and their refresh/backfill."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Iterator

import pytest

from server.agents.execution_agent import batch_manager as batch_manager_module
from server.agents.execution_agent.batch_manager import ExecutionBatchManager
from server.agents.execution_agent.runtime import ExecutionResult
from server.services.execution import cards
from server.services.execution import log_store as log_store_module
from server.services.execution import roster as roster_module
from server.services.execution.log_store import ExecutionAgentLogStore
from server.services.execution.roster import AgentRoster, get_agent_roster

_IDENTITIES = ["Maya Okafor", "maya@okaforbrokerage.ca"]


@pytest.fixture(autouse=True)
def _fixed_clock_and_identities(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(roster_module, "_now", lambda: "2026-11-25 09:00:00")
    monkeypatch.setattr(roster_module, "_user_identities", lambda: list(_IDENTITIES))


def _timed_log_store(directory: Path, monkeypatch: pytest.MonkeyPatch, times: list) -> ExecutionAgentLogStore:
    clock: Iterator[str] = iter(times)
    monkeypatch.setattr(log_store_module, "now_in_user_timezone", lambda _fmt: next(clock))
    return ExecutionAgentLogStore(directory)


def _record(**overrides: object) -> dict:
    record = roster_module._new_record("a12", "Renewal - Alice Chen (Chen's Bistro)", "2026-11-01 10:00:00")
    record.update(overrides)
    return record


# --- rendering ---------------------------------------------------------------


def test_render_card_golden() -> None:
    record = _record(
        last_active_at="2026-11-20 16:45:10",
        summary='Draft the renewal quote for Alice Chen | last result: Draft "Renewal quote" created.',
        people=["Alice Chen"],
        emails=["alice@chensbistro.ca"],
        open={
            "drafts": [{"draft_id": "r-1", "to": "alice@chensbistro.ca", "subject": "Renewal quote", "created_at": "x"}],
            "triggers": [{"trigger_id": 7, "summary": "Chase signed form", "next": "2026-11-27T09:00:00-05:00"}],
        },
    )

    assert cards.render_card(record) == (
        '<agent id="a12" name="Renewal - Alice Chen (Chen&#x27;s Bistro)" last_active="2026-11-20">'
        'Draft the renewal quote for Alice Chen | last result: Draft "Renewal quote" created. '
        "People: Alice Chen. Emails: alice@chensbistro.ca. "
        'Open: draft to alice@chensbistro.ca "Renewal quote"; '
        'reminder 7 "Chase signed form" next 2026-11-27T09:00:00-05:00'
        "</agent>"
    )


def test_render_card_without_history_or_items() -> None:
    record = roster_module._new_record("a3", "Dentist <checkup> & cleaning", "2026-11-01 10:00:00")

    assert cards.render_card(record) == (
        '<agent id="a3" name="Dentist &lt;checkup&gt; &amp; cleaning" last_active="2026-11-01">No requests yet</agent>'
    )


def test_render_card_keeps_open_items_on_one_short_line() -> None:
    record = _record(
        open={
            "drafts": [{"draft_id": "r-1", "to": "bob@tran.ca", "subject": "Line one\nline two " + "x " * 60}],
            "triggers": [{"trigger_id": 9, "summary": None, "next": None}],
        }
    )

    rendered = cards.render_card(record)

    assert "\n" not in rendered
    assert 'draft to bob@tran.ca "Line one line two x' in rendered
    assert '..."; reminder 9</agent>' in rendered


def _draft(draft_id: str, subject: str, created_at: str) -> dict:
    return {"draft_id": draft_id, "to": "x@y.ca", "subject": subject, "created_at": created_at}


def test_render_open_items_orders_drafts_newest_first_then_reminders_soonest_first() -> None:
    old_draft, new_draft = _draft("d1", "Old", "2026-11-01 09:00:00"), _draft("d2", "New", "2026-11-20 09:00:00")
    records = [
        _record(open={
            "drafts": [old_draft],
            "triggers": [{"trigger_id": 7, "summary": "Pay rent", "next": "2026-12-01"}],
        }),
        _record(id="a31", open={
            "drafts": [new_draft],
            "triggers": [{"trigger_id": 8, "summary": None, "next": None}, {"trigger_id": 9, "next": "2026-11-28"}],
        }),
    ]

    assert cards.render_open_items(records, 12).split("\n") == [
        'a31: draft to x@y.ca "New" created 2026-11-20',
        'a12: draft to x@y.ca "Old" created 2026-11-01',
        "a31: reminder 9 next 2026-11-28",
        'a12: reminder 7 "Pay rent" next 2026-12-01',
        "a31: reminder 8",  # no next time: last
    ]


def test_render_open_items_ties_keep_roster_order_and_undated_drafts_go_last() -> None:
    same = "2026-11-20 09:00:00"
    records = [
        _record(open={"drafts": [_draft("d1", "Undated", ""), _draft("d2", "First", same)], "triggers": []}),
        _record(id="a31", status="archived", open={"drafts": [_draft("d3", "Second", same)], "triggers": []}),
    ]

    assert cards.render_open_items(records, 12).split("\n") == [
        'a12: draft to x@y.ca "First" created 2026-11-20',
        'a31: draft to x@y.ca "Second" created 2026-11-20',  # archived agents' drafts are still open
        'a12: draft to x@y.ca "Undated" created ?',
    ]


@pytest.mark.parametrize(
    "limit, shown, footer",
    [(3, 3, "1 more open item not shown"), (2, 2, "2 more open items not shown"), (0, 0, "4 more open items not shown"),
     (-1, 0, "4 more open items not shown")],
)
def test_render_open_items_caps_the_lines_and_counts_the_rest(limit: int, shown: int, footer: str) -> None:
    drafts = [_draft(f"d{n}", f"Draft {n}", f"2026-11-0{n} 09:00:00") for n in range(1, 5)]
    lines = cards.render_open_items([_record(open={"drafts": drafts, "triggers": []})], limit).split("\n")

    assert len(lines) == shown + 1 and lines[-1] == footer
    assert shown == 0 or lines[0].startswith('a12: draft to x@y.ca "Draft 4"')


def test_render_open_items_skips_or_tolerates_hand_edited_values() -> None:
    drafts = ["not a draft", {"to": 5, "subject": 7, "created_at": 123}]
    record = _record(open={"drafts": drafts, "triggers": [None, {"trigger_id": 1, "next": 5}]})

    expected = ['a12: draft to 5 "7" created 123', "a12: reminder 1 next 5"]
    assert cards.render_open_items([record], 12).split("\n") == expected


def test_render_open_items_none_and_escaping() -> None:
    assert cards.render_open_items([_record(), _record(id="a13")], 12) == "None"
    record = _record(open={"drafts": [_draft("d1", "<b>Quote</b> & terms", "2026-11-01")], "triggers": []})
    expected = 'a12: draft to x@y.ca "&lt;b&gt;Quote&lt;/b&gt; &amp; terms" created 2026-11-01'
    assert cards.render_open_items([record], 12) == expected


# --- summary -----------------------------------------------------------------


def test_summary_parts() -> None:
    assert cards.build_summary([], ["orphan response"]) == ""
    assert cards.build_summary(["Book the dentist"], []) == "Book the dentist"
    assert cards.build_summary(["Book the dentist"], ["Booked for Tuesday"]) == (
        "Book the dentist | last result: Booked for Tuesday"
    )
    assert cards.build_summary(["Book the dentist", "Move it", "Cancel it"], ["Moved", "Cancelled"]) == (
        "Book the dentist | latest: Cancel it | last result: Cancelled"
    )


def test_trim_cuts_at_a_word_boundary_and_flattens_whitespace() -> None:
    text = "Renewal\n\nquote " + " ".join(f"word{i}" for i in range(60))

    trimmed = cards.trim(text)

    assert len(trimmed) <= 160
    assert trimmed.startswith("Renewal quote word0")
    assert trimmed.endswith("...")
    assert trimmed[:-3].split()[-1].startswith("word")  # no half word before the ellipsis
    assert cards.trim("  short   text ") == "short text"


# --- people and emails -------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Draft the renewal quote for Alice Chen at Chen's Bistro", ["Alice Chen"]),
        ("Reply to Raj about the appetite question", ["Raj"]),
        ("Book a cleaning with Dr Patel for Monday morning", ["Dr Patel"]),
        ("Set a reminder for May 3 to call the landlord", []),
        ("Email to the landlord about the lease", []),
        ("Forward the COI from Lakeshore Mutual to Priya Shah", ["Lakeshore Mutual", "Priya Shah"]),  # best effort
        ("Send the Q3 report to Alice's team", ["Alice"]),
        ("To Alice Chen: the quote is attached", ["Alice Chen"]),
        ("Add it to the TO DO list", []),
    ],
)
def test_extract_people(text: str, expected: list) -> None:
    assert cards.extract_people(text) == expected


def test_names_do_not_run_across_line_breaks() -> None:
    assert cards.extract_people("Copy to Alice Chen\nSend it tonight") == ["Alice Chen"]


def test_extract_emails_lowercases() -> None:
    assert cards.extract_emails("Send it to Alice@ChensBistro.ca and raj.k@lakeshore-mutual.com.") == [
        "alice@chensbistro.ca",
        "raj.k@lakeshore-mutual.com",
    ]


def test_merge_unique_dedupes_and_excludes_identities() -> None:
    merged = cards.merge_unique(["Alice Chen"], ["alice chen", "Maya Okafor", " Raj ", "MAYA@okaforbrokerage.ca"], _IDENTITIES)

    assert merged == ["Alice Chen", "Raj"]


def test_card_fields_keep_people_already_recorded() -> None:
    # The ownership hook adds names from tool results; a log rebuild must not drop them.
    entries = [("agent_request", "2026-11-02 08:00:00", "Email alice@chensbistro.ca the quote for Alice Chen")]
    record = _record(people=["Bob Tran"], emails=["bob@tran.ca"])

    fields = cards.card_fields(entries, record, _IDENTITIES)

    assert fields["people"] == ["Bob Tran", "Alice Chen"]
    assert fields["emails"] == ["bob@tran.ca", "alice@chensbistro.ca"]
    assert (fields["request_count"], fields["last_active_at"]) == (1, "2026-11-02 08:00:00")


# --- refresh and backfill ----------------------------------------------------


def test_v1_migration_backfills_cards_from_logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    logs = _timed_log_store(
        tmp_path / "logs", monkeypatch, ["2026-10-01 08:00:00", "2026-10-01 08:02:00", "2026-10-03 12:00:00"]
    )
    logs.record_request("Renewal - Alice Chen", "Draft the renewal quote for Alice Chen, copy to Maya Okafor")
    logs.record_agent_response("Renewal - Alice Chen", "Draft created for alice@chensbistro.ca")
    logs.record_request("Renewal - Alice Chen", "Send it to alice@chensbistro.ca")
    path = tmp_path / "roster.json"
    path.write_text(json.dumps(["Renewal - Alice Chen"], indent=2))

    record = AgentRoster(path, log_store=logs).get_records()[0]

    assert record["summary"] == (
        "Draft the renewal quote for Alice Chen, copy to Maya Okafor | latest: Send it to alice@chensbistro.ca"
        " | last result: Draft created for alice@chensbistro.ca"
    )
    assert record["people"] == ["Alice Chen"]  # the user is never one of an agent's people
    assert record["emails"] == ["alice@chensbistro.ca"]
    assert (record["created_at"], record["last_active_at"], record["request_count"]) == (
        "2026-10-01 08:00:00",
        "2026-10-03 12:00:00",
        2,
    )
    assert json.loads(path.read_text())["agents"][0]["summary"] == record["summary"]


def test_refresh_card_rebuilds_from_the_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    logs = _timed_log_store(tmp_path / "logs", monkeypatch, ["2026-11-20 09:00:00", "2026-11-20 09:01:00"])
    roster = AgentRoster(tmp_path / "roster.json", log_store=logs)
    roster.add_agent("Dentist")
    logs.record_request("Dentist", "Book a cleaning with Dr Patel")
    logs.record_agent_response("Dentist", "Booked for Tuesday 3pm")

    assert roster.refresh_card("Dentist") is True

    record = roster.get_records()[0]
    assert record["summary"] == "Book a cleaning with Dr Patel | last result: Booked for Tuesday 3pm"
    assert (record["request_count"], record["last_active_at"], record["people"]) == (
        1,
        "2026-11-20 09:01:00",
        ["Dr Patel"],
    )
    assert roster.refresh_card("No such agent") is False


class _FakeRuntime:
    """Stands in for ExecutionAgentRuntime: logs a response like the real one, no LLM call."""

    fail = False

    def __init__(self, agent_name: str) -> None:
        self.agent_name = agent_name

    async def execute(self, instructions: str) -> ExecutionResult:
        if self.fail:
            raise RuntimeError("simulated crash")
        from server.services.execution import get_execution_agent_logs

        get_execution_agent_logs().record_agent_response(self.agent_name, "Booked for Tuesday")
        return ExecutionResult(agent_name=self.agent_name, success=True, response="Booked for Tuesday")


@pytest.mark.parametrize("fail", [False, True])
def test_card_is_refreshed_after_every_run(monkeypatch: pytest.MonkeyPatch, fail: bool) -> None:
    from server.services.execution import get_execution_agent_logs

    monkeypatch.setattr(batch_manager_module, "ExecutionAgentRuntime", type("R", (_FakeRuntime,), {"fail": fail}))
    manager = ExecutionBatchManager()
    monkeypatch.setattr(manager, "_dispatch_to_interaction_agent", lambda *_a: asyncio.sleep(0))
    roster, logs = get_agent_roster(), get_execution_agent_logs()
    roster.clear()
    try:
        roster.add_agent("Dentist")
        logs.record_request("Dentist", "Book a cleaning")

        asyncio.run(manager.execute_agent("Dentist", "Book a cleaning"))

        record = roster.get_records()[0]
        assert record["request_count"] == 1
        assert record["summary"].startswith("Book a cleaning")
    finally:
        roster.clear()
        logs.clear_all()


class _LockProbingLogStore(ExecutionAgentLogStore):
    """Fails if the log is read while the roster lock is held."""

    roster_lock_path: Path

    def iter_entries(self, agent_name: str):  # type: ignore[override]
        from filelock import FileLock, Timeout

        probe = FileLock(str(self.roster_lock_path), timeout=0)
        try:
            probe.acquire()
        except Timeout:
            raise AssertionError("log read while holding the roster lock")
        probe.release()
        return super().iter_entries(agent_name)


def test_refresh_card_reads_the_log_outside_the_roster_lock(tmp_path: Path) -> None:
    # A long log read under the lock would make every other writer wait (1.5 s budget).
    logs = _LockProbingLogStore(tmp_path / "logs")
    logs.roster_lock_path = tmp_path / "roster.json.lock"
    roster = AgentRoster(tmp_path / "roster.json", log_store=logs)
    roster.add_agent("Dentist")
    logs.record_request("Dentist", "Book a cleaning")

    assert roster.refresh_card("Dentist") is True
    assert roster.get_records()[0]["summary"] == "Book a cleaning"


class _BrokenLogStore(ExecutionAgentLogStore):
    def iter_entries(self, agent_name: str):  # type: ignore[override]
        raise OSError("simulated unreadable log")


def test_refresh_card_never_raises(tmp_path: Path) -> None:
    # The batch manager awaits this before reporting results; an exception would
    # leave the batch open and the interaction agent waiting forever.
    roster = AgentRoster(tmp_path / "roster.json", log_store=_BrokenLogStore(tmp_path / "logs"))
    roster.add_agent("Dentist")

    assert roster.refresh_card("Dentist") is False
