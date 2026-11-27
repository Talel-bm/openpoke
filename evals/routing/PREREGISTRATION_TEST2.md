# Pre-registration: routing eval, second test split (test2)

Written and approved on 2026-11-27, before any test2 decision was run. This file is
committed in the commit tagged `frozen-test2`. After that tag, nothing below, the test2
cases, costs.py, score.py, compare.py or targets.py changes, except through
evals/routing/cases/AMENDMENTS.md with a date and a reason.

## Why a second test split

The first test split ran once on `frozen-test` (results in evals/routing/results/, commit
cfd5406). D3 met T1, T4, T5 and T6 and missed T2 and T3. After reading those results, the
designer added D3.1 (D3 with ROUTE_CONTEXT_TIEBREAK on), built and checked on dev only. The
first test split can no longer give an unbiased number for D3.1, so the owner replaced it
with a new one, written and labelled the same way and run on every design. test2 is the
headline result; the first test split stays committed and is reported as an earlier run.

What test2 does not remove:
- The designer chose what to fix after seeing the first test results; the fix was shaped on
  2 dev cases (B02, B03). D3.1's test2 result confirms or refutes a change chosen after
  test1; the first split stays the only run where D3 was pre-registered before any test data
  existed.
- test2 is new messages on the same world: the same 25 agents and the same histories as
  test1, so situations such as two clients named Alice exist in both by construction.
- If D3 and D3.1 differ on test2, both are reported with equal prominence, whichever is
  better.

## 1. What is fixed

Everything in PREREGISTRATION.md sections 1 to 3 holds for test2, with these changes:

- **Cases:** the 80 test2 cases in evals/routing/cases/cases.jsonl (ids T2A01 to T2H10).
  - Written by a fresh blind agent (prompt cases/prompts/writer_test2.md: the first
    writer's prompt, limited to the histories already in world.json so the world does not
    change), labelled by a fresh blind agent (cases/prompts/labeller.md). Raw files in
    cases/blind2/. The writer replaced 8 cases that repeated an existing case word for word
    on the same history, before labelling.
  - Gold agreement 80 of 80; irreversible agreement 78 of 80 (w46, w61). The owner kept the
    writer's flags, as for the first set.
  - By group: 10 each in A to H. 20 cases expect an ask, 10 expect only a new agent, 36 are
    irreversible. 70 cases have a gold agent (50 route, 20 ask).
- **World:** evals/routing/fixtures/world.json, unchanged (sha256 4312b9d4...).
- **Ambiguous cases** = the 20 ask cases; **other cases** = the other 60.
- **Targets:** T1 to T6 as in PREREGISTRATION.md section 3, scored by targets.py as tagged.
  They are scored twice: for D3.1 (the headline design) and for D3 (as first tested), each
  against the same D0 and D2 runs.
- **Designs:** D0, D1, D2, D3 (ROUTE_CONTEXT_TIEBREAK off) and D3.1 (on). Thresholds as
  tuned on dev: ROUTE_MIN_SCORE 0.5, AMBIGUITY_MARGIN 0.15. Each run records them in
  run.json `thresholds`, and D3 and D3.1 runs are told apart by `route_context_tiebreak`
  there (both carry design "D3"). A run whose recorded setting is not the one intended is
  invalid and is run again. Commands (from the repo root, on `frozen-test2`):
  `uv run python -m evals.routing.run --design <D0|D1|D2|D3> --split test2 --sizes
  25,100,400,1600 --repeats 3 --max-cost 2` (D1: `--sizes 25,100,400`); D3.1 is the D3
  command with the environment variable ROUTE_CONTEXT_TIEBREAK=1.
- **Targets vs other numbers:** T1 to T6 are the only targets. targets.py runs twice,
  unchanged: `--d0 <D0> --d2 <D2> --d3 <D3 run>`, then `--d3 <D3.1 run>`. Every other
  comparison (D3.1 vs D3, D1 vs the others) is reported with its interval but has no target.
- **Run rule:** each design runs once on a clean checkout of `frozen-test2`. A run is
  repeated only if the infrastructure fails (decisions recorded as errors, not model
  behaviour), then in full once, and both runs are reported. At most two runs go at once,
  each of a different design, as in the first set's Haiku runs (0 errors); the first set's
  parallel luna pair hit rate limits, so a design that errors that way is rerun alone.

## 2. Runs and budget

Model anthropic/claude-haiku-5.5, 3 repeats. D0, D2, D3 and D3.1 at 25, 100, 400 and 1,600
agents; D1 at 25, 100 and 400. 4,560 decisions, about US$4.1 by the first set's actual
costs. With US$6.11 spent before these runs, the total is about US$10.2. That is above the
US$9 budget; the owner approved the overrun on 2026-11-27. If actual spend passes US$10.5
before every run is done, the runs stop and the owner decides. No second-model check on
test2. Run order: D0 and D2 in parallel, then D1 and D3, then D3.1.

## 3. What is reported

- Every metric for every design, per size and pooled, with D3.1 and D3 side by side.
- Comparisons (compare.py, pooled and per size): D3.1 and D3 each against D0 and D2,
  D3.1 against D3, D2 against D0, D1 against D0 and D2.
- recall.py on test2 with the tie-break off and on.
- The first test split's results, next to test2's, as an earlier run.
