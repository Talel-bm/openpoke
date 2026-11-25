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
