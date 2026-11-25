# Cases: authorship and amendments

## Authorship (2026-11-25)
CLAUDE.md asks for the cases and the world to be written by the owner. The owner did not
have time and asked Claude to write them: first as development drafts, then (same day)
adopted them as the evaluation dataset. So cases.jsonl (64 cases, 8 per group, 12 ask
golds; dev = the first 3 of each group) and fixtures/world.json are Claude-written, and
every case's notes say so. The dataset integrity tests (SPEC 9.6) therefore check these
labels for consistency with the world; they are not an independent check of the labels.
The write-up must say all of this.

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
