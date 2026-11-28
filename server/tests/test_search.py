"""Tests for the D2 ranking: BM25 over cards, the partial view and search_agents."""

from __future__ import annotations

from typing import Any, Dict, List

from server.services.execution.roster import _new_record
from server.services.execution.search import card_text, most_recent, rank, search, select_view, tokenize


def _agent(number: int, name: str, last_active: str = "2026-11-01 09:00:00", **fields: Any) -> Dict[str, Any]:
    record = _new_record(f"a{number}", name, "2026-10-01 09:00:00")
    record["last_active_at"] = last_active
    record.update(fields)
    return record


def _fillers(count: int, start: int = 100) -> List[Dict[str, Any]]:
    return [_agent(start + i, f"Filler task {i}", summary="Sort the garden shed") for i in range(count)]


def _ids(records: List[Dict[str, Any]]) -> List[str]:
    return [record["id"] for record in records]


def test_tokenize_lowercases_and_drops_single_characters() -> None:
    assert tokenize("Send Alice's Q3 quote to alice@chensbistro.ca, a.s.a.p") == [
        "send", "alice", "q3", "quote", "to", "alice", "chensbistro", "ca",
    ]


def test_card_text_covers_everything_a_card_shows() -> None:
    record = _agent(
        1, "Renewal", summary="Prepare the quote", people=["Alice Chen"], emails=["alice@chensbistro.ca"],
        open={"drafts": [{"to": "raj@lakeshore.ca", "subject": "Liability limits"}],
              "triggers": [{"trigger_id": 7, "summary": "Dentist reminder"}]},
    )
    words = set(tokenize(card_text(record)))
    assert {"renewal", "quote", "chen", "chensbistro", "raj", "liability", "dentist"} <= words


def test_rank_finds_the_owner_by_person_email_and_draft_subject() -> None:
    owner = _agent(
        1, "Renewal", people=["Alice Chen"], emails=["alice@chensbistro.ca"],
        open={"drafts": [{"to": "alice@chensbistro.ca", "subject": "Liability limits"}], "triggers": []},
    )
    records = _fillers(30) + [owner]
    for query in ("what did Alice Chen say", "email alice@chensbistro.ca", "the liability limits draft"):
        assert _ids(rank(query, records, 3))[0] == "a1", query


def test_rank_weighs_rare_words_over_common_ones() -> None:
    common = [_agent(i, f"Garden task {i}", summary="Sort the garden shed") for i in range(10)]
    rare = _agent(50, "Garden quote", summary="Ask Priya at Lakeshore about the garden")
    assert _ids(rank("garden priya", common + [rare], 1)) == ["a50"]


def test_rank_ties_keep_roster_order_and_drop_non_matches() -> None:
    records = [_agent(1, "Dentist"), _agent(2, "Gym"), _agent(3, "Dentist")]
    assert _ids(rank("dentist", records, 10)) == ["a1", "a3"]
    assert rank("", records, 10) == [] and rank("dentist", [], 10) == []


def test_most_recent_is_newest_first_with_ties_in_roster_order() -> None:
    records = [_agent(1, "A", "2026-11-01 09:00:00"), _agent(2, "B", "2026-11-03 09:00:00"),
               _agent(3, "C", "2026-11-01 09:00:00")]
    assert _ids(most_recent(records, 3)) == ["a2", "a1", "a3"]


def test_view_shows_hot_set_first_then_best_matches_without_duplicates() -> None:
    fillers = _fillers(20)
    hot = _agent(1, "Dentist cleaning", "2026-11-24 09:00:00")
    match = _agent(2, "Renewal", people=["Alice Chen"])
    shown, hidden = select_view(fillers + [hot, match], "dentist and Alice Chen", hot_size=1, k=2)

    assert _ids(shown)[:2] == ["a1", "a2"]  # hot set first; the hot agent isn't repeated in the shortlist
    assert len(shown) == len(set(_ids(shown))) == 2  # nothing else matches
    assert hidden == 20


def test_view_shows_everyone_in_roster_order_when_they_fit() -> None:
    records = [_agent(1, "A", "2026-11-01 09:00:00"), _agent(2, "B", "2026-11-05 09:00:00")]
    assert select_view(records, "anything", hot_size=1, k=1) == (records, 0)


def test_archived_agents_are_hidden_unless_searched_for() -> None:
    archived = _agent(1, "Dentist", status="archived")
    records = [archived] + _fillers(5)
    shown, hidden = select_view(records, "dentist", hot_size=1, k=1)
    assert "a1" not in _ids(shown) and hidden == 4
    assert search(records, "dentist", 10) == []
    assert _ids(search(records, "dentist", 10, include_archived=True)) == ["a1"]


def test_search_without_words_returns_the_most_recent() -> None:
    records = [_agent(1, "A", "2026-11-01 09:00:00"), _agent(2, "B", "2026-11-05 09:00:00")]
    assert _ids(search(records, "  ?! ", 1)) == ["a2"]
