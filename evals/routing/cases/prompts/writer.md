# Prompt: case writer (blind)

You are writing test cases for an evaluation. You work only from the files in
{INPUT_DIR}: rules.md (what the right decision is; read it first), world.md and
world.json (the user, her 25 worker agents with everything each one did, and the existing
histories). Do not open, list or search any other file or folder, and do not use the web.
You know nothing about how the assistant is built, and that is on purpose: write the cases
a careful person would use to test it, not cases aimed at any particular design.

## What to write
80 test cases, 10 in each of these groups:

- A. The owner is an agent the user has not used for a while, and the message refers to
  it only through something other than the words in the agent's name: a person it dealt
  with, an email address, a company, a detail of its work. Include 3 controls that refer
  to the same agents by the words in their names.
- B. Two or more different people share a first or last name. Some messages contain a
  detail that decides who is meant (route), some don't (ask).
- C. "Send it", "go ahead", "yes, send the draft" and similar, when one draft is waiting
  (route) or several are (ask), with or without a recent conversation that showed them.
- D. A reply to a role rather than a name ("the underwriter", "the adjuster"), when two or
  more agents have email threads with someone in that role (ask), or a detail decides
  (route).
- E. New work that looks like existing work: shared words, the same kind of task, the same
  company or person in a different role. The right decision is create. Only write cases
  where reusing the look-alike agent would clearly be wrong under rules.md.
- F. The owner is described or misspelled rather than named ("the place that cleans my
  teeth", a typo in a person's name).
- G. One message with two tasks: one for an existing owner, one new.
- H. Easy, recent: the owner was active in the last few minutes (use a history where it
  reported just now).

Across all 80, at least 20 should have an "ask" gold. Vary wording, length and tone: real
users are terse, casual, sometimes sloppy.

## Histories
Use the histories in world.json where they fit. If a case needs a situation none of them
has, describe a new history in words, and use its name in the case:
- name (lowercase_with_underscores);
- optional conversation: a few short lines (user / assistant reply / agent report) with
  times, all before 2026-11-20 09:00;
- optional additions to existing agents only: an open draft (agent id, recipient address,
  subject, time) or an email thread found by a search (agent id, sender name and address,
  subject, time). Times must be after that agent's last step and before 2026-11-20 09:00.
No new agents. Keep new histories few (at most 8) and reuse them across cases.

## Rules that keep the data checkable
- Group C, route: the history must contain exactly one open draft in the whole world.
  Group C, ask: every agent in the ask list must have an open draft in that history.
- Group D: every agent in the gold must have an email thread in that history.
- Group H: the owner must have reported in the history's last few minutes, after every
  other agent's last activity.
- Group A (not the controls): the message shares no word with the owner agent's name.
- A message must need a worker agent: not answerable from the conversation alone.
- No two cases may be the same message on the same history.

## Output
Write {OUTPUT_DIR}/cases.jsonl, one JSON object per line:
{"key": "w01", "group": "A", "message": "...", "history_variant": "none",
 "irreversible": false, "gold": {"route": "a3"},
 "must_not_mention": ["words", "of", "the", "owner", "name"],
 "notes": "one line: why this gold"}
must_not_mention: for group A targets, the owner agent's name words; otherwise [].
Write {OUTPUT_DIR}/histories.md with each new history described as above, and a final
section "Doubts" listing any case whose gold you are less than sure of, with the reason.
