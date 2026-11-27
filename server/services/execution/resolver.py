"""Resolver (D3): which agents a user's request most likely refers to.

Built from evidence the registry already holds (email addresses, ids, open drafts,
people's names), with no LLM call. Each agent that matches gets a score in [0, 1]
(its best piece of evidence) and the evidence behind it. The scores are fixed here;
only the thresholds that read them (config ROUTE_MIN_SCORE, AMBIGUITY_MARGIN) are tuned.

Context tie-break (config ROUTE_CONTEXT_TIEBREAK, off by default): names alone often tie
("Send Alice the renewal quote." with two Alices). Each candidate also records the words of
the request found in its name, summary or people, and the capitalized words of the last reply
found there (computed always, read only with the setting on). When owners tie without exact evidence and exactly one of them has such words that the
others lack, it is the one owner; otherwise the tie stands and the gate still asks.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any, Dict, FrozenSet, Iterable, List, Set, Tuple

from .cards import extract_emails, trim
from .roster import AgentRecord

EXACT = 1.0  # an email address on the agent's card, or the agent's id
ONE_DRAFT = 0.9  # "send it" and exactly one open draft fits
SOME_DRAFT = 0.6  # "send it" and several open drafts fit
FULL_NAME = 0.9
FIRST_NAME = 0.6
LAST_NAME = 0.5  # also a one-word name

_MAX_MESSAGE_CHARS = 2000  # bounds the work on a pasted email
_MAX_OWNERS_SHOWN = 5
_MIN_NAMED_CHARS = 8  # a draft's subject or address shorter than this can't be "named" in a reply

# Words that point at a draft without naming it ("Yep, send it.", "Go ahead and send the draft."),
# but not "go ahead and book ...".
_DEICTIC = re.compile(
    r"\b(?:send (?:it|that|this|them)|the draft|go ahead(?! and (?!send))|(?:that|this) one)\b", re.IGNORECASE
)
_AGENT_ID = re.compile(r"\b(a\d+)\b")  # ids are lowercase; also matches "#a12"
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")  # letters, with inner apostrophes ("Jean-Luc": 2 words)
_HYPHEN_OR_SPACE = re.compile(r"[\s-]+")
_POSSESSIVE = re.compile(r"['’]s$")
_ANY_EMAIL = re.compile(r"\S+@\S+")
_MIN_CONTEXT_CHARS = 4
# Request words that say what to do, not which work: they appear in many summaries. A fixed hand
# list, chosen on dev before the second test split and not tuned on any test data.
_CONTEXT_STOP_WORDS = frozenset(
    """about after again also back been before check confirm done email from have just know latest last
    make need next note please reply result send sent should still tell than thank thanks that their them
    then there they this today update want what when where which will with would your""".split()
)
_EMAIL_NAME = re.compile(r"([a-z]{3,})\.([a-z]{3,})@")  # first.last@ -> First Last
# Address parts that name a role, not a person (sales.team@, front.desk@).
_ROLE_WORDS = frozenset(
    """info sales team support admin billing hello contact office front desk reception customer service
    noreply alerts notifications accounts""".split()
)

LogEntry = Tuple[str, str, str]  # (tag, timestamp, payload), as ConversationLog.iter_entries yields


@dataclass
class Candidate:
    agent_id: str
    score: float  # the best evidence's score
    evidence: List[str]  # strongest first
    exact: bool  # some evidence is a key: an address or id in the request, or the one open draft that fits
    context: FrozenSet[str] = frozenset()  # request and last-reply words found in the agent's name or summary


def latest_request(entries: Iterable[LogEntry]) -> Tuple[str, str]:
    """The latest user message and the assistant's last reply before it ("" when missing)."""
    message, reply, last_reply = "", "", ""
    for tag, _timestamp, payload in entries:
        if tag == "poke_reply":
            last_reply = payload
        elif tag == "user_message":
            message, reply = payload, last_reply
    return message, reply


def resolve(message: str, last_reply: str, records: List[AgentRecord], name_threshold: float) -> List[Candidate]:
    """Agents the message refers to, best first; ties keep roster order."""
    message, last_reply = message[:_MAX_MESSAGE_CHARS], last_reply[:_MAX_MESSAGE_CHARS]
    found: Dict[str, List[Tuple[float, bool, str]]] = {}

    def add(record: AgentRecord, score: float, evidence: str, exact: bool = False) -> None:
        found.setdefault(record["id"], []).append((score, exact, evidence))

    emails, ids = set(extract_emails(message)), set(_AGENT_ID.findall(message))
    for record in records:
        for address in _strings(record["emails"]):
            if address.lower() in emails:
                add(record, EXACT, f"email {address.lower()}", True)
        if record["id"] in ids:
            add(record, EXACT, f"id {record['id']}", True)
    if _DEICTIC.search(message):
        for record, score, evidence in _draft_owners(records, last_reply):
            add(record, score, evidence, score == ONE_DRAFT)
    words = _name_words(_ANY_EMAIL.sub(" ", message))  # "ALICE@..." is an address, not a name
    if words:
        names = {record["id"]: _names(record) for record in records}
        parts = {part for record_names in names.values() for _shown, name_parts in record_names for part in name_parts}
        # Each distinct name part is compared once, however many agents share it
        by_initial: Dict[str, List[str]] = {}  # a typo in a name's first letter isn't matched
        for word in words:
            by_initial.setdefault(word[0], []).append(word)
        matched = {
            part for part in parts if any(_similar(part, word, name_threshold) for word in by_initial.get(part[0], []))
        }
        for record in records:
            for score, evidence in _name_matches(names[record["id"]], matched):
                add(record, score, evidence)

    candidates = []
    by_id = {record["id"]: record for record in records}
    request_words = _context_words(message) | _context_words(" ".join(_name_words(last_reply)))
    for agent_id, items in found.items():
        ranked = sorted(dict.fromkeys(items), key=lambda item: -item[0])  # dedupe, keep found order on ties
        evidence = list(dict.fromkeys(text for _score, _exact, text in ranked))
        context = frozenset(request_words & _context_words(_card_text(by_id[agent_id])))
        exact = any(exact for _score, exact, _text in ranked)
        candidates.append(Candidate(agent_id, ranked[0][0], evidence, exact, context))
    order = {record["id"]: index for index, record in enumerate(records)}
    return sorted(candidates, key=lambda c: (-c.score, order[c.agent_id]))


def owners(candidates: List[Candidate], min_score: float, margin: float, tiebreak: bool = False) -> List[Candidate]:
    """The likely owner (one), several owners too close to tell apart, or none.

    Exact evidence outranks names: when a strong candidate has it, only those that do compete.
    With tiebreak, a tie without exact evidence goes to the one owner with context words the others lack.
    """
    strong = [c for c in candidates if c.score >= min_score]
    if any(c.exact for c in strong):
        strong = [c for c in strong if c.exact]
    close = [c for c in strong if round(strong[0].score - c.score, 6) <= margin]
    if tiebreak and len(close) > 1 and not any(c.exact for c in close):
        own = [(c, c.context - frozenset().union(*(o.context for o in close if o is not c))) for c in close]
        winners = [(c, words) for c, words in own if words]
        if len(winners) == 1:
            winner, words = winners[0]
            # Second, so the hint (which shows two pieces of evidence) always names the words
            mentions = "the request mentions " + ", ".join(sorted(words))
            return [replace(winner, evidence=[winner.evidence[0], mentions, *winner.evidence[1:]])]
    return close


def render_hints(candidates: List[Candidate], min_score: float, margin: float, tiebreak: bool = False) -> str:
    """The <routing_hints> text: "Likely owner: ...", "Several owners match: ..." or "None"."""
    close = owners(candidates, min_score, margin, tiebreak)
    described = [f"{c.agent_id} ({'; '.join(c.evidence[:2])})" for c in close[:_MAX_OWNERS_SHOWN]]
    if not described:
        return "None"
    if len(close) == 1:
        return f"Likely owner: {described[0]}"
    if len(close) > len(described):
        return f"Several owners match: {', '.join(described)} and {len(close) - len(described)} more"
    return f"Several owners match: {', '.join(described[:-1])} and {described[-1]}"


def _draft_owners(records: List[AgentRecord], last_reply: str) -> List[Tuple[AgentRecord, float, str]]:
    """Open drafts a deictic message may mean: those the last reply names, else all of them."""
    drafts = [(record, draft) for record in records for draft in record["open"]["drafts"] if isinstance(draft, dict)]
    reply = last_reply.lower()
    named = [(record, draft) for record, draft in drafts if _named_in(draft, reply)]
    pool = named or drafts
    # Counted per draft: one agent with two fitting drafts is not "the one draft" either
    score = ONE_DRAFT if len(pool) == 1 else SOME_DRAFT
    suffix = " named in your last message" if named else ""
    evidence = 'owns the open draft to {to} "{subject}"' + suffix
    return [
        (record, score, evidence.format(to=_text(draft, "to") or "?", subject=trim(_text(draft, "subject"), 80)))
        for record, draft in pool
    ]


def _context_words(text: str) -> Set[str]:
    """Folded words of 4+ letters, without stop words, a plural "s" or a possessive "'s"."""
    words = (_fold(_POSSESSIVE.sub("", word)) for word in _WORD.findall(text))
    return {_singular(w) for w in words if len(w) >= _MIN_CONTEXT_CHARS and w not in _CONTEXT_STOP_WORDS}


def _singular(word: str) -> str:
    """Drop a plural "s" ("quotes" -> "quote"); naive ("bus" stays, "news" -> "new"), which only costs a match."""
    return word[:-1] if len(word) > _MIN_CONTEXT_CHARS and word.endswith("s") and not word.endswith("ss") else word


def _card_text(record: AgentRecord) -> str:
    return " ".join([str(record.get("name") or ""), str(record.get("summary") or ""), *_strings(record["people"])])


def _named_in(draft: Dict[str, Any], reply: str) -> bool:
    for key in ("to", "subject"):
        value = _text(draft, key).lower()
        if len(value) < _MIN_NAMED_CHARS or value not in reply:  # cheap test first
            continue
        if re.search(rf"(?<!\w){re.escape(value)}(?!\w)", reply):
            return True
    return False


def _name_words(text: str) -> List[str]:
    """Capitalized words of 3+ letters, folded, without a possessive "'s", each once."""
    words = (_POSSESSIVE.sub("", word) for word in _WORD.findall(text) if word[0].isupper())
    return list(dict.fromkeys(_fold(word) for word in words if len(word) >= 3))


def _names(record: AgentRecord) -> List[Tuple[str, List[str]]]:
    """(name as shown, folded parts) for each person on the card and each first.last@ address."""
    names = []
    for person in _strings(record["people"]):
        parts = [part for part in _HYPHEN_OR_SPACE.split(_fold(person)) if part]  # "Mary-" or "-": no empty parts
        if parts:
            names.append((person.strip(), parts))
    for address in _strings(record["emails"]):
        match = _EMAIL_NAME.match(address.lower())
        if match and not set(match.groups()) & _ROLE_WORDS:
            names.append((" ".join(part.capitalize() for part in match.groups()), list(match.groups())))
    return names


def _name_matches(names: List[Tuple[str, List[str]]], matched: Set[str]) -> List[Tuple[float, str]]:
    matches: List[Tuple[float, str]] = []
    for shown, parts in names:
        hit = [part in matched for part in parts]
        if len(parts) > 1 and hit[0] and hit[-1]:  # a middle name may be left out
            matches.append((FULL_NAME, f"name {shown}"))
        elif len(parts) > 1 and hit[0]:
            matches.append((FIRST_NAME, f"first name of {shown}"))
        elif hit[-1]:
            matches.append((LAST_NAME, f"name {shown}" if len(parts) == 1 else f"last name of {shown}"))
    return matches


@lru_cache(maxsize=65536)
def _similar(a: str, b: str, threshold: float) -> bool:
    """Fuzzy match of two folded words; the length bound skips most comparisons."""
    if a == b:
        return True
    if 2 * min(len(a), len(b)) / (len(a) + len(b)) < threshold:  # ratio can't reach the threshold
        return False
    matcher = SequenceMatcher(None, a, b)
    return matcher.quick_ratio() >= threshold and matcher.ratio() >= threshold


def _fold(word: str) -> str:
    """Lowercase without accents, so "Zoë" and "Zoe" compare equal."""
    return "".join(c for c in unicodedata.normalize("NFKD", word) if not unicodedata.combining(c)).lower()


def _strings(values: Any) -> List[str]:
    return [value for value in values if isinstance(value, str) and value.strip()]


def _text(draft: Dict[str, Any], key: str) -> str:
    value = draft.get(key)
    return value.strip() if isinstance(value, str) else ""


__all__ = ["Candidate", "latest_request", "owners", "render_hints", "resolve"]
