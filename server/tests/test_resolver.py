"""Tests for the D3 resolver: evidence, scores, owners and the rendered hints."""

from __future__ import annotations

import time
from typing import Any, List

import pytest

from server.services.execution import roster as roster_module
from server.services.execution import resolver
from server.services.execution.resolver import Candidate, latest_request, owners, render_hints, resolve


def _record(agent_id: str, people: List[str] = (), emails: List[str] = (), drafts: List[dict] = ()) -> dict:
    record = roster_module._new_record(agent_id, f"Agent {agent_id}", "2026-11-01 10:00:00")
    record.update(people=list(people), emails=list(emails))
    record["open"]["drafts"] = list(drafts)
    return record


def _draft(to: str, subject: str) -> dict:
    return {"draft_id": f"r-{to}", "to": to, "subject": subject, "created_at": "2026-11-20 08:40:00"}


def _scores(message: str, records: List[dict], last_reply: str = "", threshold: float = 0.8) -> List[Any]:
    return [(c.agent_id, c.score) for c in resolve(message, last_reply, records, threshold)]


ALICES = [_record("a1", ["Alice Chen"], ["alice@chensbistro.ca"]), _record("a2", ["Alice Moreau"])]


# --- evidence ----------------------------------------------------------------


def test_email_and_id_are_exact_evidence() -> None:
    records = [*ALICES, _record("a3")]

    assert _scores("Forward it to ALICE@chensbistro.ca and ask #a3", records) == [("a1", 1.0), ("a3", 1.0)]
    assert _scores("Email bob@elsewhere.ca about a99", records) == []  # unknown address and id


def test_a_draft_reference_needs_a_deictic_phrase() -> None:
    records = [_record("a1", drafts=[_draft("alice@chensbistro.ca", "Renewal quote")])]

    assert _scores("Yep, send it.", records) == [("a1", resolver.ONE_DRAFT)]
    assert _scores("Go ahead and send the draft.", records) == [("a1", resolver.ONE_DRAFT)]
    assert _scores("Send Bob a thank-you note.", records) == []


def test_draft_named_in_the_last_reply_wins_over_the_others() -> None:
    records = [
        _record("a1", drafts=[_draft("alice@chensbistro.ca", "Chen's Bistro renewal quote")]),
        _record("a8", drafts=[_draft("sofia@greenleafdaycare.ca", "Greenleaf Daycare renewal terms")]),
    ]

    one = 'Here\'s the draft to alice@chensbistro.ca, subject "Chen\'s Bistro renewal quote". Send it?'
    assert _scores("Yep, send it.", records, one) == [("a1", resolver.ONE_DRAFT)]
    both = "Two drafts are ready: the Chen's Bistro renewal quote and the Greenleaf Daycare renewal terms."
    assert _scores("Yep, send it.", records, both) == [("a1", resolver.SOME_DRAFT), ("a8", resolver.SOME_DRAFT)]
    assert _scores("Yep, send it.", records, "") == [("a1", resolver.SOME_DRAFT), ("a8", resolver.SOME_DRAFT)]


def test_names_full_first_and_last() -> None:
    records = [*ALICES, _record("a5", ["Raj Patel"]), _record("a7", emails=["tom.becker@northbridgeins.ca"])]

    assert _scores("Did Alise Chenn reply?", records) == [("a1", resolver.FULL_NAME), ("a2", resolver.FIRST_NAME)]
    assert _scores("Email Alice's accountant.", records) == [("a1", resolver.FIRST_NAME), ("a2", resolver.FIRST_NAME)]
    assert _scores("Ask Patel about it.", records) == [("a5", resolver.LAST_NAME)]
    assert _scores("Did Tom Becker come back?", records) == [("a7", resolver.FULL_NAME)]  # from first.last@
    assert _scores("email alice and raj", records) == []  # only capitalized words are names


def test_name_threshold_decides_how_far_a_typo_may_go() -> None:
    assert _scores("Ask Alicia.", ALICES) == []  # ratio 0.73
    assert _scores("Ask Alicia.", ALICES, threshold=0.7) == [("a1", resolver.FIRST_NAME), ("a2", resolver.FIRST_NAME)]


def test_best_evidence_sets_the_score_and_comes_first() -> None:
    records = [_record("a1", ["Alice Chen", "Chen"], ["alice@chensbistro.ca"])]

    [candidate] = resolve("Send Alice Chen the quote at alice@chensbistro.ca", "", records, 0.8)
    assert candidate.score == resolver.EXACT
    assert candidate.evidence == ["email alice@chensbistro.ca", "name Alice Chen", "name Chen"]


def test_exact_marks_keys_not_names_or_several_drafts() -> None:
    drafts = [_draft("alice@chensbistro.ca", "Renewal quote")]
    records = [
        _record("a1", ["Alice Chen"], ["alice@chensbistro.ca"]),
        _record("a2", ["Alice Moreau"], drafts=drafts),
        _record("a3", drafts=[_draft("sofia@greenleafdaycare.ca", "Renewal terms")]),
    ]

    def exact(message: str, reply: str = "") -> dict:
        return {c.agent_id: c.exact for c in resolve(message, reply, records, 0.8)}

    assert exact("Email alice@chensbistro.ca, ask #a3 and Alice Moreau") == {"a1": True, "a3": True, "a2": False}
    assert exact("Yep, send it.") == {"a2": False, "a3": False}  # two drafts fit: not a key
    assert exact("Yep, send it.", 'The draft "Renewal quote" is ready.') == {"a2": True}


def test_unusable_card_values_are_skipped() -> None:
    people = ["", "  ", None, "-", "Mary-", "Alice Chen"]
    record = _record("a1", people, [5, "alice@chensbistro.ca"])  # type: ignore[list-item]
    record["open"]["drafts"] = [{"to": 5, "subject": None}, "not a draft"]

    [candidate] = resolve("Send it to Alice", "", [record], 0.8)  # no crash
    assert candidate.evidence == ['owns the open draft to ? ""', "first name of Alice Chen"]


def test_a_short_subject_is_not_named_by_a_substring() -> None:
    records = [_record("a1", drafts=[_draft("x@y.ca", "Hi")]), _record("a2", drafts=[_draft("z@y.ca", "Quote")])]
    reply = "Which one? Anything else for this thing?"  # contains "hi" inside words
    assert _scores("ok send it", records, reply) == [("a1", resolver.SOME_DRAFT), ("a2", resolver.SOME_DRAFT)]
    records[0]["open"]["drafts"][0]["subject"] = "Renewal quote"
    reply = "The renewal quotes are ready."  # the subject only inside a longer word
    assert _scores("ok send it", records, reply) == [("a1", resolver.SOME_DRAFT), ("a2", resolver.SOME_DRAFT)]


def test_deictic_phrases() -> None:
    records = [_record("a1", drafts=[_draft("x@y.ca", "Quote")])]
    for message in ("Yes, go ahead.", "Go ahead and send the draft.", "Send them now."):
        assert _scores(message, records) == [("a1", resolver.ONE_DRAFT)], message
    assert _scores("Go ahead and book the room.", records) == []


def test_role_addresses_and_accents() -> None:
    records = [
        _record("a1", emails=["sales.team@x.ca", "front.desk@x.ca", "info-desk@x.ca", "customer.service@x.ca"]),
        _record("a2", ["Zoë Martin"]),
        _record("a3", ["Chen"]),
    ]
    assert _scores("Sales report for the Front Desk, Info and Customer Service", records) == []
    assert _scores("Ask Zoe Martin", records) == [("a2", resolver.FULL_NAME)]
    assert _scores("Is it Chen’s?", records) == [("a3", resolver.LAST_NAME)]  # curly possessive


def test_hyphenated_and_middle_names() -> None:
    records = [_record("a1", ["Jean-Luc Picard"]), _record("a2", ["Alice Marie Chen"])]
    assert _scores("Ask Jean Luc Picard", records) == [("a1", resolver.FULL_NAME)]
    assert _scores("Ask Jean-Luc", records) == [("a1", resolver.FIRST_NAME)]
    assert _scores("Ask Alice Chen", records) == [("a2", resolver.FULL_NAME)]


def _word(n: int) -> str:
    letters = "abcdefghijklmnopqrstuvwxyz"
    return "".join(letters[(n // 26 ** i) % 26] for i in range(4)).capitalize()


def test_long_messages_and_replies_stay_fast() -> None:
    # 1,600 agents with a person and a first.last@ address each, 250 distinct capitalized words,
    # and a 120 KB reply: about 6 s and 17 s before the caps and the first-letter index.
    records = [
        _record(f"a{n}", [f"{_word(n)} {_word(n + 5000)}"], [f"{_word(n + 9000).lower()}.x{_word(n).lower()}@x.ca"],
                drafts=[_draft(f"d{n}@x.ca", f"Subject {n}")])
        for n in range(1600)
    ]
    message = "Send it to " + " ".join(_word(n + 20000) for n in range(250)) + " " + "a" * 50000  # slow email regex
    reply = " ".join(f"subject {n}x" for n in range(1600)) * 6  # every subject inside a longer word: regex runs
    started = time.perf_counter()
    resolve(message, reply, records, 0.8)
    assert time.perf_counter() - started < 2.0


def test_ties_keep_roster_order() -> None:
    reversed_alices = list(reversed(ALICES))
    assert [agent for agent, _score in _scores("Email Alice.", reversed_alices)] == ["a2", "a1"]


# --- owners and hints --------------------------------------------------------


def _c(agent_id: str, score: float) -> Candidate:
    return Candidate(agent_id, score, [f"evidence {agent_id}"], False)


@pytest.mark.parametrize(
    "scores, expected",
    [
        ([0.9, 0.6], ["a1"]),  # clear winner
        ([0.6, 0.5], ["a1", "a2"]),  # 0.1 apart: within the margin
        ([0.6, 0.6, 0.6], ["a1", "a2", "a3"]),
        ([0.9, 0.4], ["a1"]),  # a2 is below the minimum score
        ([0.4, 0.4], []),
        ([], []),
    ],
)
def test_owners(scores: List[float], expected: List[str]) -> None:
    candidates = [_c(f"a{n}", score) for n, score in enumerate(scores, start=1)]
    assert [c.agent_id for c in owners(candidates, 0.5, 0.15)] == expected


def test_exact_evidence_outranks_close_names() -> None:
    exact, other_exact = Candidate("a1", 1.0, ["email"], True), Candidate("a3", 0.9, ["draft"], True)
    name = _c("a2", 0.9)
    assert [c.agent_id for c in owners([exact, name], 0.5, 0.15)] == ["a1"]
    assert [c.agent_id for c in owners([exact, name, other_exact], 0.5, 0.15)] == ["a1", "a3"]
    assert [c.agent_id for c in owners([name, _c("a4", 0.8)], 0.5, 0.15)] == ["a2", "a4"]  # no exact: names compete


def test_margin_boundary_is_inclusive() -> None:
    candidates = [_c("a1", 0.6), _c("a2", 0.5)]
    assert len(owners(candidates, 0.5, 0.1)) == 2
    assert len(owners(candidates, 0.5, 0.09)) == 1


def test_render_hints() -> None:
    assert render_hints([_c("a1", 0.9), _c("a2", 0.6)], 0.5, 0.15) == "Likely owner: a1 (evidence a1)"
    three = [_c("a1", 0.6), _c("a2", 0.6), _c("a3", 0.6)]
    expected = "Several owners match: a1 (evidence a1), a2 (evidence a2) and a3 (evidence a3)"
    assert render_hints(three, 0.5, 0.15) == expected
    assert render_hints([_c("a1", 0.4)], 0.5, 0.15) == "None"
    many = Candidate("a1", 1.0, ["one", "two", "three"], True)
    assert render_hints([many], 0.5, 0.15) == "Likely owner: a1 (one; two)"  # at most two pieces of evidence
    seven = [_c(f"a{n}", 0.6) for n in range(1, 8)]
    expected = "Several owners match: " + ", ".join(f"a{n} (evidence a{n})" for n in range(1, 6)) + " and 2 more"
    assert render_hints(seven, 0.5, 0.15) == expected


# --- context tie-break (ROUTE_CONTEXT_TIEBREAK) ---------------------------------


def _alices() -> List[dict]:
    chen, moreau = _record("a1", ["Alice Chen"]), _record("a2", ["Alice Moreau"])
    chen.update(name="Renewal - Alice Chen (Chen's Bistro)", summary="General liability renewal. Renewal quotes requested.")
    moreau.update(name="Policy change - Alice Moreau (Moreau Renovations)", summary="Add the new excavator. Waiting to confirm.")
    return [chen, moreau]


def _owner_ids(message: str, last_reply: str = "", tiebreak: bool = True) -> List[str]:
    return [c.agent_id for c in owners(resolve(message, last_reply, _alices(), 0.8), 0.5, 0.15, tiebreak)]


def test_a_name_tie_goes_to_the_one_agent_the_other_words_point_to() -> None:
    assert _owner_ids("Send Alice the renewal quote.") == ["a1"]  # "renewal", "quote(s)" only on a1
    assert _owner_ids("Send Alice the renewal quote.", tiebreak=False) == ["a1", "a2"]  # off: D3 as tested
    hint = render_hints(resolve("Send Alice the renewal quote.", "", _alices(), 0.8), 0.5, 0.15, True)
    assert hint == "Likely owner: a1 (first name of Alice Chen; the request mentions quote, renewal)"


def test_the_last_reply_names_break_a_tie() -> None:
    reply = "Good news: the excavator is now covered on Moreau Renovations' policy."
    assert _owner_ids("Email Alice and confirm it's done.", reply) == ["a2"]
    assert _owner_ids("Email Alice and confirm it's done.") == ["a1", "a2"]  # "confirm" is a stop word: still a tie


def test_a_tie_stands_when_both_or_neither_have_their_own_words() -> None:
    assert _owner_ids("Email Alice about the renewal and the excavator.") == ["a1", "a2"]
    assert _owner_ids("Email Alice.") == ["a1", "a2"]


def test_exact_ties_are_never_broken_by_context() -> None:
    a1, a2 = Candidate("a1", 1.0, ["email"], True, frozenset({"renewal"})), Candidate("a2", 1.0, ["email"], True)
    assert [c.agent_id for c in owners([a1, a2], 0.5, 0.15, True)] == ["a1", "a2"]


def test_latest_request_pairs_the_user_message_with_the_reply_before_it() -> None:
    entries = [
        ("user_message", "t1", "Draft the quote."),
        ("poke_reply", "t2", "Here's the draft. Send it?"),
        ("agent_message", "t3", "Draft created."),
        ("user_message", "t4", "Yep, send it."),
        ("poke_reply", "t5", "Sending."),
    ]
    assert latest_request(entries) == ("Yep, send it.", "Here's the draft. Send it?")
    assert latest_request(entries[:1]) == ("Draft the quote.", "")
    assert latest_request([]) == ("", "")
