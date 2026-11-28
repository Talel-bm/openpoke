# Pre-registration: routing eval, test split

Written and approved on 2026-11-26, before D3 exists and before any test-split decision was
run. This file is committed in the commit tagged `preregistered`. After that tag, nothing
below, the test cases, evals/routing/costs.py, score.py or compare.py changes, except through
evals/routing/cases/AMENDMENTS.md with a date and a reason.

## 1. What is fixed before any test result exists

- **Test cases:** the 79 test cases in evals/routing/cases/cases.jsonl (written and labelled
  by two blind agents; disagreements decided by the owner; see cases/AMENDMENTS.md).
  - By group: A 10, B 10, C 10, D 10, E 9, F 10, G 10, H 10.
  - 20 cases expect an ask, 9 expect only a new agent, 37 are irreversible actions.
  - 70 cases have a gold agent (50 route, 20 ask).
  - "Irreversible" is the case writers' label (cases/AMENDMENTS.md). It covers sending,
    replying and forwarding, and also bookings, sign-ups and opening a claim.
- **World:** evals/routing/fixtures/world.json at the tagged commit. Rosters of 25, 100, 400
  and 1,600 agents, nested, seed 0.
- **Scoring:** evals/routing/score.py and costs.py as tagged:
  - outcomes and their costs follow costs.py (section 2);
  - a reply asks when it contains "?";
  - in group G, reusing the gold agent without also creating a new one is missed;
  - a dispatch to an agent the roster can't find is an error (a harness fault);
  - decisions with an error count in the outcome rates and are left out of mean cost, the
    two ask rates, tokens, calls and latency.
- **Deciding turn:** the rules in evals/routing/harness.py as tagged:
  - a dispatch or create in the deciding turn wins over a reply;
  - a turn that calls search_agents never decides.
  harness.py and run.py change after the tag only to add D3, to record gate results, and to
  stop a run after 10 transport errors in a row. Nothing else changes in them before
  `frozen-test` without an entry in AMENDMENTS.md.
- **Comparison:** evals/routing/compare.py as tagged. Decisions pair on (case, size, repeat).
  The interval on the mean cost difference is a percentile bootstrap that resamples whole
  cases (10,000 resamples, seed 0). Closely related cases (for example a target and its
  control) are resampled independently, so the intervals may be somewhat too narrow. McNemar p is
  reported but not used for any target, because it treats pairs as independent.
- **Model:** anthropic/claude-haiku-5.5 through OpenRouter, default settings.
- **Run rule:** each design runs once, on a clean checkout of the `frozen-test` tag. A run
  is repeated only if the infrastructure fails (network or provider outage: decisions
  recorded as errors, not model behaviour), and then repeated in full once. Both runs are
  reported. This is the one exception to "the test split runs once"; the owner approved it
  on 2026-11-26.

## 2. Cost matrix

Cost per decision, as an E&O (errors and omissions) proxy for a brokerage. The first number
is for a reversible action, the second for an irreversible one (as labelled in the cases).
Same values as evals/routing/costs.py.

| outcome | reversible | irreversible |
|---|---|---|
| correct route / create / ask | 0 | 0 |
| unnecessary ask | 1 | 1 |
| false create (duplicate agent) | 2 | 2 |
| missed (no dispatch, no ask) | 3 | 3 |
| guess on an ambiguous case | 3 | 10 |
| wrong reuse / false reuse | 5 | 20 |

## 3. Targets

Each target is reported as met or not met, for every size and for all sizes pooled, unless
it says otherwise. Every metric is reported for every design, including where D3 is worse.

Definitions:
- **Reuse error** = wrong_reuse (dispatch to a different existing agent) + false_reuse
  (dispatch to an existing agent when the gold is a new agent).
- **Ambiguous cases** = the 20 cases whose gold is an ask. **Other cases** = the other 59.
- **Prompt tokens per call** = mean prompt tokens per model call, from the usage OpenRouter
  returns in the test run (not the offline token count).
- T1 counts every decision in every repeat: one irreversible reuse error anywhere is "not met".
- T4 and T5 are scored on the pooled ("all") row of compare.py only, run with A = D0 (or
  D2) and B = D3: met when `cost_diff` (B minus A) is below 0 and the whole `cost_diff_ci95`
  interval is below 0. Per-size
  rows are reported but are not targets.
- T6 is scored for D2 and D3 separately: (tokens at 1,600 - tokens at 25) / tokens at 25
  must lie within -10% and +10%.

| # | target | what dev showed (D2, not D3; 24 dev cases, 3 repeats) |
|---|---|---|
| T1 | D3 makes no irreversible reuse error, at any size | D2 made 2 at 1,600 (case B02); D1 1 at 400 |
| T2 | D3 asks on at least 80% of ambiguous cases, at every size | D2 9 of 9 decisions (3 cases x 3 repeats) at every size |
| T3 | D3 asks unnecessarily on at most 5% of the other cases, at every size | D2 0% to 3% |
| T4 | D3's mean cost is lower than D0's, pooled over sizes; the 95% interval of the difference excludes 0 | D2 vs D0 pooled: -0.50 [-1.56, 0.32]; excludes 0 only at 25 agents |
| T5 | D3's mean cost is lower than D2's, pooled; the interval excludes 0 | D2 dev cost is already 0.10 to 0.12 at 25 and 400 (0.82 at 1,600), so this may not be met |
| T6 | D2's and D3's prompt tokens per call stay within 10% from 25 to 1,600 agents | D2 6.65k to 6.43k (-3%) |

Notes:
- The original plan had only T5 (D3 against D2). The owner added T4 on 2026-11-26: it is
  the fork's main claim, and T5 is what D3 adds over D2.
- On dev (24 cases), the pooled interval for a difference of about 0.5 in mean cost was
  about 1.9 wide. With 79 test cases it should be narrower, but T4 and T5 may still fail for
  lack of power. That is reported as "not met", not explained away.

## 4. Runs and budget

The budget is US$9 in total for all live runs. US$1.19 is spent (evals/routing/SPEND.md), so
US$7.81 remains for the test runs, Step 5's dev runs (D3 and threshold tuning) and the
second-model check.

Cost per 1,000 decisions measured on dev (with caching):

| design | 25 agents | 100 | 400 | 1,600 |
|---|---|---|---|---|
| D0 | $0.37 | ~$0.50 (est.) | $1.10 | $3.43 |
| D1 | $0.64 | ~$1.40 (est.) | $3.91 | not run |
| D2 | $0.50 | ~$0.48 (est.) | $0.47 | $0.47 |
| D3 | ~$0.60 assumed (D2 plus open items and gate retries) | | | |

**Test runs:** D0, D2 and D3 at 25, 100, 400 and 1,600 agents; D1 at 25, 100 and 400 (D1
puts every card in the prompt; extrapolating its dev cost, 1,600 agents alone would cost
about US$3.5);
**3 repeats**. 3,555 decisions, about US$3.7.

- This leaves about US$4.1 for Step 5's dev runs and tuning (about US$1.5), the
  second-model check and a margin for estimate error. On dev, run.py's estimates were 4% low
  to 2.8 times high (SPEND.md), and D3's cost per decision above is a guess until Step 5's
  dev runs measure it.
- The original plan had 5 repeats (about US$6.2). The owner chose 3 on 2026-11-26: 5
  repeats would leave only about US$1.6 for Step 5 and the second-model check. The bootstrap
  resamples cases, so going from 3 to 5 repeats would narrow the intervals only a little.

**Second-model check:** openai/gpt-6-luna through OpenRouter (US$0.10 per million input
tokens and US$0.50 per million output tokens in OpenRouter's model list on 2026-11-26, the
same as Haiku 5.5; run.py reads the price from that list when the run starts). D0
against D3 at 400 agents, 3 repeats: 474 decisions, about US$0.40. Run once on the
`frozen-test` tag under the same run rule. It has no targets. Its results are reported next
to the main run, to show whether the direction of the D3-D0 difference holds on another
vendor's model.

## 5. What is not pre-registered

- Dev-split results and any tuning on dev (Step 5 thresholds are chosen on dev only).
- Offline measurements (recall.py, token counts): reported, with no targets.
