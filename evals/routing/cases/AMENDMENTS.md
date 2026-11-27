# Cases: authorship and amendments

## Authorship (2026-11-25)
CLAUDE.md asks for the cases and the world to be written by the owner. The owner did not
have time and asked Claude to write them: first as development drafts, then (same day)
adopted them as the evaluation dataset. So cases.jsonl (64 cases, 8 per group, 12 ask
golds; dev = the first 3 of each group) and fixtures/world.json are Claude-written, and
every case's notes say so. The dataset integrity tests (SPEC 9.6) therefore check these
labels for consistency with the world; they are not an independent check of the labels.
The write-up must say all of this. Since 2026-11-25 only the 24 dev cases are
Claude-written; the test split was replaced by a blind-written set (last section).

## Amendments
2026-11-25, before any test-split run, after one D0 dev run on the drafts
(results/20261125-215544-D0-dev, kept so the findings below can be checked). Seven
amendments, covering 11 cases. The first four were found in that run's failures; the last
three were found by reviewing every case for the same problems before running again.

Direction: most amendments remove cases where D0's choice was defensible (answering from
the conversation, or reusing an agent that could own the work), so they make D0 look
better, not worse. Even so, the dev split is no longer an untouched measurement: its
labels were revised after seeing a model's behaviour on it. Six test cases changed too
(C04, C06, C08 through the shared history; H07, G04, G07 by review), informed by dev
behaviour only.

1. two_drafts history: the last reply asked "Want me to send them?", so "Yep, send it"
   sending both drafts was a fair reading. The question was removed; the reply only lists
   the two drafts. Affects C02, C04, C06, C08.
2. H02 "When is Biscuit's appointment again?" could be answered from the conversation, so
   no dispatch was needed. Now: "Ask the vet whether Biscuit needs to fast before the
   checkup."
3. G01 "... and start a cyber quote for Chen's Bistro too": the existing Northbridge cyber
   agent (a7) was a defensible owner for the second task. Now: "... and book me a meeting
   room for Friday."
4. E01 "Get a cyber quote for Patel Auto Body": reusing the Patel Auto Body agent (a13) was
   defensible. Now: "Get a cyber quote for a new client, Lumen Dental Lab."
5. H01 "What else did FitLab say?" could be answered from the conversation. Now: "Ask
   FitLab if I can sign the form electronically."
6. H07 "How many people opened the newsletter?" could be answered from the conversation.
   Now: "Find out the newsletter's click-through rate."
7. G04 "... look for a pilates class nearby" and G07 "... draft a LinkedIn post about cyber
   risk": the existing gym (a10) and Northbridge (a7) agents were defensible owners of the
   second task. Now: "... renew my library card" and "... order flowers for my mother's
   birthday".

## Runs on the amended data
Run 20261125-220732-D0-dev used the amended data but was written with CRLF line endings on
Windows, so the file hashes it recorded do not match the LF files in git. The files were
converted to LF (same content) and D0 dev was run again; that run is the committed baseline.

## Labels flagged as debatable (not changed; owner to decide)
Found in the pre-commit review, left unchanged to avoid further changes after seeing
results: E02 (a new gym vs the FitLab agent), E04 (holiday party vs team lunch), E05 (a
new-client quote from Lakeshore vs the Lakeshore support agent), D06 ("the underwriter's
last email" could mean the most recent thread), B03 ("Email Alice and confirm it's done":
asking is defensible), H03 (confirming a flight is marked reversible).

## Test split replaced by a blind-written set (2026-11-25, before any D1-D3 code)
Why: the author of the cases above (Claude) knows the routing designs, which can shape
both which cases get written and how borderline ones are labelled. The owner asked for
the test split to come from agents that know nothing about the code. A Claude-written
expansion of the old test split (70 more cases) was drafted, audited and dropped for the
same reason; it never reached the test split.

How:
- Writer: a fresh agent (Claude Opus 5.5), given only prompts/rules.md, prompts/writer.md,
  fixtures/world.md and fixtures/world.json as committed in d24a7cf (world.json sha256
  14c24620...), told not to open anything else. It wrote 80 cases, 10 per group (20 asks),
  asked for five new histories in words (blind/writer_histories.md), and listed its doubts.
- Claude built those five histories as described (world.json, world.md). The only choice
  was ids: a draft whose subject is "Re: <a subject the agent already has>" joins that
  thread; everything else gets new ids.
- Labeller: a second fresh agent on a different model (Claude Sonnet 5.5), given only
  prompts/rules.md, prompts/labeller.md, the new world.md and world.json, and the messages
  with their histories in a shuffled order (blind/labeller_messages.jsonl; no groups,
  golds or notes). It labelled each one (blind/labeller_labels.jsonl).
- Agreement (blind/comparison.txt, key map in blind/key_map.json): gold 79/80, the
  irreversible flag 74/80. Seven cases differ: w49 on the gold, six others on the flag.
  comparison.txt lists ten to review: those seven and three the labeller marked
  low-confidence (w34, w58, w59), on which both agreed.
- Owner decisions: w49 (Tom Becker asked about a different client's builders' risk:
  create vs route to a7) dropped as a genuine grey area; the six irreversible
  disagreements (bookings, a sign-up, opening a claim) keep the writer's "irreversible",
  which rules.md's "confirming something with a third party" supports; low-confidence and
  doubted cases on which both agents agreed are kept.

Result: the 40 old test cases are replaced by 79 blind cases with ids TA01-TH10 (new ids,
so they are not confused with the old test ids above). The 24 dev cases are unchanged.
Three blind D cases are questions, not replies ("ask the underwriter if ..."), and both
agents marked them reversible; the loader's "always irreversible" rule now covers group C
only. The prompts in prompts/ have placeholders where the agents were given the paths of
their input and output folders.

Limits: blindness was by instruction (each agent had file tools); the exact prompts and
inputs are here to check. Both agents are Claude models, so they may share blind spots.
The world and rules.md were written by Claude with the owner's approval. Only the cases
are blind: the group definitions in writer.md come from SPEC 9.3, which was written with
the designs in mind (A, C and D match what cards, open items and the resolver address).
rules.md's ownership rule ("being able to do the task is not enough") is adapted from
prior work (Ali Al Rawaf's relevance definition), the same idea the D2/D3 prompts will
state (SPEC 7), so D2/D3 are told the rule they are scored against and D0 is not. w49 was
dropped after the comparison, because the agents disagreed; dropping disagreements leaves
a set slightly easier than what the writer wrote. Gold labels now come from agents and the
owner's decisions on their disagreements, not from the owner alone (CLAUDE.md). The
debatable labels listed above that were test cases (E04, E05, D06, H03) left with the old test split.

## Deciding-turn rule amended (2026-11-26 local, run ids are UTC; before `frozen-test`; owner approved)

What changed: in evals/routing/harness.py, a turn whose only successful decision calls are
send_message_to_user notes without a "?" no longer decides; the agent gets its next turn.
A second such turn does decide (a turn that also called search_agents doesn't count), so a
model that only sends notes ends "missed" (as before), not at the runtime's limit of 8
calls, which would be an error and leave the decision out of mean cost. The rest of the rule is unchanged: a dispatch or create in the turn wins,
a reply with a "?" decides as an ask, a turn that calls search_agents never decides. score.py,
compare.py, costs.py, the cases and PREREGISTRATION.md are unchanged; this entry is the record.

Why: the second-model smoke run (openai/gpt-6-luna, D3, dev, 25 agents, 1 repeat, run
20261127-011256-D3-dev) answered every decision with a send_message_to_user turn of its own;
20 of the 24 were status notes without a question ("I'll check Luc's latest email ..."),
which the old rule took as the final answer: 0 correct routes, 20 missed. Upstream's
interaction-agent prompt asks for exactly this ("Always let the user know what you're about
to do (via send_message_to_user) before calling this tool", system_prompt.md lines 18 and
39), so the old rule measured whether a model put the note and the dispatch in one turn,
not where it routed. openai/gpt-6-luna-pro behaved the same (run 20261127-012049-D3-dev).

What it changes for Haiku 5.5 (counted by a one-off script over the decisions.jsonl.gz files
in results/, not committed; a decision is affected when it ended with no dispatch, on a reply
without "?"):
- D0, D1, D2 and the final-gate D3 dev run (792 decisions): 0, 3, 7 and 7. Reading them,
  all are direct status answers to cases F01 and F02 ("Renewal is in motion ..."), not notes
  before work; under the new rule they cost one more model call. Two of D2's ended on a
  send_message_to_user call, the rest on plain text.
- The other D3 dev runs (the threshold grid): 0 to 18 more per run (cases A02, B02, B03,
  E01, F03; none at (0.6, 0.15) or (0.9, 0.15)). Each is one turn with a note plus a dispatch
  that failed: refused by the D3 gate (AMBIGUOUS), except one E01 decision whose dispatch got
  UNKNOWN_AGENT. The old rule took the note as the answer, so the model never saw the error
  it was meant to act on (SPEC: "the IA sees the tool result in the same loop and can ask the
  user"). The new rule gives it that turn. Against the old rule this favours the designs
  that refuse calls: D3's gate most, and D2/D3's UNKNOWN_AGENT.
- Threshold choice: not re-run. As a bound, scoring every gate-refused grid decision at cost
  0 (or 1), no grid point's paired cost difference to the placeholder has an interval that
  excludes 0 (2,000 resamples), so the pre-set rule would still keep (0.5, 0.15).
- Checks after the change, D3, dev, 25 agents, 1 repeat: luna 15 of 24 correct routes, 0
  missed, 2.0 calls per decision (run 20261127-015437-D3-dev; run 20261127-013810-D3-dev, 13
  of 24, ran before the second-note cap was added, and one of its decisions went past a
  second note); Haiku 15 of 24 correct routes, mean cost 0.25, 1.12 calls per decision (run
  20261127-014037-D3-dev, also before the cap; none of its decisions reached a second note).
  The two earlier Haiku D3 dev runs at the same thresholds had mean cost 0.17 and 0.18 at 25
  agents, over 72 decisions each, so 24 decisions can't tell these apart.

A known side effect: a request for an answer phrased without a "?" ("Let me know which Alice
you mean.") now gets another turn, which can turn a "missed" (cost 3) into a guess (cost 3
or 10) if the agent then dispatches. It applies to every design.

## Second blind test split, test2 (2026-11-27, after the first test run; owner approved)

The first test split ran once on `frozen-test` (commit cfd5406). After its results, D3.1 (D3
with the resolver's context tie-break, ROUTE_CONTEXT_TIEBREAK) was built on dev. The owner
chose to replace the first test split as the headline with a new blind one, run on every
design: PREREGISTRATION_TEST2.md.

- Writer: a fresh agent (default model) with cases/prompts/writer_test2.md. It is
  writer.md with one change: only the histories already in world.json, so world.json and
  its hash stay the same for both test splits. Inputs: rules.md, world.md, world.json.
- 8 of its 80 cases (w21, w22, w23, w26, w27, w28, w71, w75) repeated an earlier case word
  for word on the same history (1 dev, 7 first test split: "send it" style drafts and two
  recent-history replies). Before any labelling, the writer was told which of its cases
  repeated earlier ones and was given the repeated wordings to avoid (10 short phrases such
  as "send it" and "yes confirm", which are earlier cases' messages). It was shown no other
  earlier case, gold, label or result. It replaced the 8 (same key, group, history and kind
  of gold, new wording); the replacements were checked only for repeats.
- Labeller: a fresh Sonnet agent with cases/prompts/labeller.md on the 80 messages, shuffled
  (seed 20261127, new keys; cases/blind2/key_map.json), without golds.
- Gold agreement 80 of 80. Irreversible agreement 78 of 80: w46 (opening a water damage
  claim) and w61 (asking a bookkeeper, plus booking a haircut) are irreversible for the
  writer, reversible for the labeller. The owner kept the writer's flags, as for the first
  split. Low-confidence agreed cases are kept (w33, w34, w58; writer doubts in
  cases/blind2/writer_doubts.md).
- Ids T2A01 to T2H10, split "test2", assembled by a script that appends them and leaves the
  dev and first test lines unchanged. run.py runs test2 only on the `frozen-test2` tag.
- The first test split's cases and results are unchanged and stay in the repository.
