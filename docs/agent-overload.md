# Agent overload in OpenPoke: where it shows up, what this fork changes, and what it measured

## TL;DR

Upstream (D0) against this fork's default (D3.1), on the second test split: 80 blind-written
cases, 3 repeats, claude-haiku-5.5.
- Upstream sends every agent's name on every turn. At 1,600 agents that is about 35.6k prompt
  tokens per call; this fork keeps it at about 6.9k (-81%), and $3.46 becomes $0.47 per 1,000
  decisions.
- Correct decisions at 1,600 agents: 61% become 88%. When several agents match, the IA asks
  in 78% of cases instead of 32%.
- Mean error cost per decision, pooled over sizes: 1.80 becomes 0.67 (difference -1.14, 95%
  interval -1.68 to -0.65).
- Still failing: irreversible reuse errors (10, all on one case), and more missed decisions
  than upstream (section 5.2).

## Summary

OpenPoke's interaction agent (IA) talks to the user and hands work to execution agents (EAs).
Upstream, the IA picks an EA from a list of names that only grows, sees every name on every
turn, and reuses an agent only when it repeats the name exactly. As the list grows, every turn
costs more, work splits into duplicate agents, and a follow-up can land on the wrong agent.

This fork fixes the defects found along the way and puts four routing designs (D0 to D3) behind
one setting. D0 is upstream. D3 adds agent cards, a partial view with search, and a list of
open drafts and reminders. It also adds routing hints built from data the system already
holds, and a gate in code that refuses to dispatch when several agents match equally well.
D3.1, on by default, adds a tie-break on context words (`ROUTE_CONTEXT_TIEBREAK=0` gives D3 as
first tested). Every design ran on the same requests at 25, 100, 400 and 1,600 agents (D1 up
to 400).

Headline (second test split, 80 blind-written cases, 3 repeats, claude-haiku-5.5, 960
decisions per design): mean cost per decision (the cost matrix in section 4), pooled over
sizes, was 1.80 for D0, 1.31 for D2 and 0.67 for D3.1. D3.1 minus D0 is -1.14 [95% interval
-1.68, -0.65]. D3.1 minus D2 is -0.64 [-1.14, -0.28]. D3.1 met 4 of the 6 targets. The
targets were pre-registered for the first test split, before D3 existed. D3.1 was designed
after the first split's results and committed together with test2 and its pre-registration.
D3.1 passes T3 (unnecessary asks) mostly because of the 3 test2 cases its tie-break changes
(section 5.4). It missed T1: 10 irreversible reuse errors, all on one case. (An irreversible reuse
error sends work for a send, booking or similar action to the wrong existing agent.) It also
missed T2: it asked on 78% of ambiguous cases at 400 and 1,600 agents, against a target of
80%. D3.1 still misses more decisions than D0 and asks unnecessarily more often than D2
(section 5.2).

## 1. Where agent overload shows up upstream

Paths are under `server/`, line numbers at upstream commit 5b5f635.

| id | what | where |
|---|---|---|
| O1 | The whole roster, names only, goes into every IA prompt | agents/interaction_agent/agent.py:29, :45 |
| O2 | The roster only grows: no archive or expiry; `clear()` wipes everything | services/execution/roster.py |
| O3 | An agent is reused only on an exact name match | agents/interaction_agent/tools.py:112-120 |
| O4 | The prompt pushes spawning ("use this tool in parallel as much as possible") | agents/interaction_agent/system_prompt.md:15 |
| O5 | Each EA loads its whole history on every run | agents/execution_agent/agent.py:39, :73; runtime.py:33 |
| O6 | One global batch waits for the slowest agent (90 s timeout) | agents/execution_agent/batch_manager.py:40, :101 |

Other defects found on the way:

| id | what | where |
|---|---|---|
| G1 | The roster file is opened with `'w'` (truncated) before the lock; a failed lock leaves it empty | services/execution/roster.py:44-45 |
| G2 | `import fcntl`: the server cannot start on Windows | services/execution/roster.py:4 |
| G3 | Different names with the same slug share one log file: two agents, one memory | services/execution/log_store.py:19 |
| G4 | Tool arguments are cut to 200 characters and results to 500 in the log that becomes the EA's memory | agents/execution_agent/agent.py:121, :123 |
| G5 | Seven modules hard-code the data directory, so tests cannot run in isolation | conversation/log.py, working_memory_log.py, log_store.py, roster.py, importance_watcher.py, timezone_store.py, triggers |
| G6 | No tests | |
| G7 | Trigger fires call the EA directly and log no request, so anything built from requests misses trigger work | services/trigger_scheduler.py |

## 2. What changed

Bug fixes with no setting, because the upstream behaviour is a fault:
- G1, G2: saves write a temp file in the same directory and `os.replace` it, under a separate
  `roster.json.lock` taken with `filelock`. A held lock can no longer empty the roster.
- G3: the roster is a v2 registry, unique by slug, with ids minted in code. A v1 file (a list
  of names) loads and is migrated in place.
- G5: `server/paths.py` reads `OPENPOKE_DATA_DIR`; the seven modules use it.
- G6: 482 offline tests (`uv run pytest server/tests -q`, no key, no network).
- G4: tool arguments and results are logged whole. The 200/500 cut moves to prompt-build time,
  so the EA prompt is unchanged (see `AGENT_HISTORY_LIMIT` below).

Behaviour changes, each behind a setting in `server/config.py`:

| setting | default | upstream | what it does |
|---|---|---|---|
| `ROUTING_DESIGN` | D3 | D0 | Routing design (section 3). D0 gives the same IA prompt bytes and tool schemas as upstream. |
| `ROUTE_CONTEXT_TIEBREAK` | on | off (= D3 as first tested) | D3.1 tie-break (section 3). |
| `AGENT_HISTORY_LIMIT` | 10 | 0 | Requests kept in full in an EA prompt; each older request becomes one line (O5). |
| `ARCHIVE_AFTER_DAYS` | 30 | 0 | Archive agents idle this long with no open draft or reminder (O2). |
| `BATCH_SOFT_DEADLINE_SECONDS` | 10 | 0 | Per-turn result batches with a soft deadline (O6). |

D3's tuning settings are `ROUTE_MIN_SCORE` 0.5, `AMBIGUITY_MARGIN` 0.15 and
`NAME_MATCH_THRESHOLD` 0.8. D2 and D3's view settings are `HOT_SET_SIZE` 3 (most recently
active agents always shown), `VIEW_K` 8 (best matches added), `SEARCH_LIMIT` 10 and
`OPEN_ITEMS_MAX` 12. Setting all five rows to their upstream value
restores upstream behaviour, apart from the bug fixes above.

Cards and ownership. After every EA run, the agent's card is rebuilt from its log with no
LLM call: a summary (first request, latest request, last result), people, email addresses,
and open items (drafts not yet sent or deleted, active reminders). Before tool output is
logged, a hook records the ids an agent has acted on: thread, message and draft ids,
recipients, trigger ids. With G7 fixed, trigger fires log a request too (D1 and up), so
cards include trigger work.

## 3. Routing designs

- **D0, upstream.** Names only, the whole roster, reuse on an exact name.
- **D1, cards for everyone.** Every agent's card in every prompt. A ceiling on what full
  information buys; run up to 400 agents only.
- **D2, view and search.** The prompt shows the 3 most recently active agents plus the 8 best
  BM25 matches for the latest messages, as cards, and says how many agents are not shown. New
  tools: `search_agents(query)` and `create_agent(name, instructions, reason)`.
  `send_message_to_agent` takes an `agent_id`; an unknown agent is an error, not a silent
  creation. The prompt says to reuse an agent when the task continues its work or involves the
  people, threads or drafts on its card, and that parallel calls are for independent tasks
  (O4).
- **D3, identity from data and a gate in code.** D2, plus:
  - an `<open_items>` block: every open draft and reminder, newest first, with its owner;
  - a resolver that scores agents against the latest request and the last IA reply. It uses
    email addresses, agent ids, references to open drafts such as "send it", and people's
    names (fuzzy). Each candidate gets a score in [0, 1] and its evidence. It makes no LLM
    call. The result goes to the IA as `<routing_hints>`;
  - a gate in the tool handlers:
    - **AMBIGUOUS:** two or more candidates at or above `ROUTE_MIN_SCORE` within
      `AMBIGUITY_MARGIN` of each other. Nothing is dispatched or created; the IA is told to
      ask the user. A dispatch goes through when every tied owner has exact evidence and the
      target is one of them: the user asked for several agents.
    - **REDIRECT:** exactly one owner has exact evidence (an email, id or draft), and the
      target is not among the request's candidates at all, even by name. Nothing is
      dispatched; the IA is told who owns the work.
    - **EXISTS:** `create_agent` while a candidate has an exact key match. Nothing is created.
      `confirmed_new=true` overrides this, but only after an EXISTS refusal in the same turn.
  - Gmail ownership guards (D2 and D3): an agent can send or delete only an open draft it
    created, and reply only on a thread it created, searched or replied in. Otherwise the tool returns `NOT_OWNER` without
    calling Gmail. These are unit-tested, not part of the routing eval.
- **D3.1, context tie-break.** It was added after the first test run. When owners tie on names
  with no exact evidence, and exactly one of them has words from the request (or capitalized
  words from the last reply) on its card that the others lack, that agent wins. Otherwise the
  tie stands and the gate asks.

## 4. How it was evaluated

What is scored: one decision per case. After the user's message, does the IA dispatch to the
right existing agent, create a new one, or ask? The harness runs the real IA runtime and the
real gate; only EA execution is stubbed. A turn ends at the first dispatch, create or user
message. A note without a "?" does not end it (an amendment made before the freeze; see below).

World and cases. The world is a fictional commercial insurance broker with 25 target agents.
It includes deliberate collisions: two clients named Alice, and two underwriters at the same
carrier. Each target has a "false friend": another agent that shares a first name or keyword but does
different work. Generated fillers make up rosters of 25, 100, 400
and 1,600 agents, nested, seed 0. Fixtures are written with the production writers. There are
eight case groups: A dormant owner referenced by a counterpart, B same-name clients, C
"send it" with one or two open drafts, D irreversible ambiguity, E new work that looks like
old, F paraphrase and typos, G multi-task, H easy recent.

Who wrote what:
- Dev, 24 cases, used for tuning: written and labelled by Claude (not blind), adopted by the
  owner; some labels were revised after a D0 run (`cases/AMENDMENTS.md`).
- Test, 79 cases: written and labelled by two blind agents; the owner decided disagreements.
  One case (w49) was dropped because the agents disagreed, which leaves the set slightly
  easier.
- Test2, 80 cases: a fresh blind writer and a fresh blind labeller, the same way. The writer
  rewrote 8 cases that repeated an earlier case word for word, before labelling. Gold labels
  agreed on 80 of 80 cases; the irreversible flag on 78 of 80.
- The blind agents are Claude models, so they may share blind spots. The world and the
  group definitions were written by Claude with the designs in mind. The cases are scored
  against a relevance rule that the D2 and D3 prompts state and D0's does not, so D2 against
  D0 mixes prompt wording with the other changes.

Cost per decision, an errors-and-omissions proxy, set by the owner before any test data
(`evals/routing/costs.py`):

| outcome | reversible | irreversible |
|---|---|---|
| correct route, create or ask | 0 | 0 |
| unnecessary ask | 1 | 1 |
| false create (duplicate) | 2 | 2 |
| missed (no dispatch, no ask) | 3 | 3 |
| guess on an ambiguous case | 3 | 10 |
| wrong or false reuse | 5 | 20 |

Integrity:
- The test split, the costs, the scoring and targets T1-T6 were committed before D3 existed
  (tag `preregistered`, `evals/routing/PREREGISTRATION.md`). The second split, its
  pre-registration (`PREREGISTRATION_TEST2.md`, the same targets) and D3.1 were committed
  together after the first split's results (tag `frozen-test2`). For D3.1, the targets were
  fixed before its test result, but not before it was designed.
- Each test split ran once per design, on a frozen tag (`frozen-test`, `frozen-test2`). Two
  runs were repeated after infrastructure failures, as the run rule allows (sections 5.3 and
  5.4). Both luna pairs are reported; the stopped D3.1 run is kept in `results/` but left out
  of every comparison. The runner refuses to run a test split anywhere else.
- Thresholds were tuned on dev only (`evals/routing/results/tune-dev`).
- Every change to data or rules after a tag is in `evals/routing/cases/AMENDMENTS.md`. The
  main one changed the deciding-turn rule before the first freeze. A second model
  (gpt-6-luna) sends a status note in its own turn, as upstream's prompt asks, and the old
  rule scored that note as its final answer. Compared with the old rule, the new one favours
  the designs that refuse calls: D3's gate most, and the unknown-agent error in D2 and D3.
- Intervals: Wilson 95% for rates. For cost differences, a bootstrap that resamples whole
  cases. Repeats and sizes of one case are not independent, so rate intervals and McNemar p
  are too narrow. Judge differences by the cost interval.

## 5. Results

### 5.1 Second test split (headline)

The run ids are under `evals/routing/results/`. D0 is `20261127-174300-D0-test2`, D1
`185835`, D2 `174306`, D3 `185934` and D3.1 `210558`.

Correct decisions, mean cost and irreversible reuse errors, per size (240 decisions each):

| design (correct, mean cost, irrev. reuse errors) | 25 | 100 | 400 | 1,600 |
|---|---|---|---|---|
| D0 | 66%, 1.66, 7 | 61%, 1.72, 5 | 60%, 1.80, 5 | 61%, 2.03, 8 |
| D1 | 77%, 1.56, 6 | 75%, 1.71, 6 | 74%, 1.61, 6 | not run |
| D2 | 82%, 1.19, 5 | 82%, 1.27, 5 | 78%, 1.41, 5 | 78%, 1.36, 6 |
| D3 | 83%, 0.69, 3 | 84%, 0.68, 3 | 83%, 0.61, 1 | 82%, 0.79, 2 |
| D3.1 | 88%, 0.63, 3 | 89%, 0.59, 2 | 86%, 0.80, 3 | 88%, 0.64, 2 |

Asking, missed decisions, prompt size and price, at 25 and 1,600 agents (D1 at 400):

| design (25 / 1,600 agents) | ask rate on ambiguous (60 per size) | unnecessary asks | missed | prompt tokens per call | $ per 1,000 decisions |
|---|---|---|---|---|---|
| D0 | 43% / 32% | 7% / 6% | 0 / 0 | 5,105 / 35,639 | 0.39 / 3.46 |
| D1 | 43% / 43% | 3% / 4% | 5 / 7 | 7,798 / 40,282 | 0.66 / 3.92 |
| D2 | 53% / 50% | 0% / 2% | 5 / 5 | 6,594 / 6,382 | 0.50 / 0.47 |
| D3 | 82% / 75% | 10% / 7% | 9 / 13 | 7,076 / 6,843 | 0.49 / 0.46 |
| D3.1 | 85% / 78% | 4% / 3% | 8 / 8 | 7,073 / 6,863 | 0.49 / 0.47 |

Median latency per decision was 2.4 to 3.1 s for every design and size. Offline
(`results/recall-test2`, 70 cases with a gold agent), the gold agent is in D2's view for 97%
of cases at 25 agents and 91% at 1,600; in the first 10 search results for 83% and 77%; and
D3's hints name exactly the gold agents on 22 of 70 (25 with the tie-break). These are upper
bounds, because fillers share no words with the target agents by construction.

Paired comparisons (pooled over sizes, 960 pairs; cost difference B minus A with its 95%
interval; "fixed" and "broken" count decisions that went from wrong to right and the reverse):

| B vs A | mean cost A, B | B - A | fixed / broken |
|---|---|---|---|
| D2 vs D0 | 1.80, 1.31 | -0.49 [-0.88, -0.11] | 230 / 61 |
| D3 vs D0 | 1.80, 0.69 | -1.11 [-1.66, -0.62] | 282 / 82 |
| D3.1 vs D0 | 1.80, 0.67 | -1.14 [-1.68, -0.65] | 295 / 52 |
| D3 vs D2 | 1.31, 0.69 | -0.62 [-1.12, -0.23] | 113 / 82 |
| D3.1 vs D2 | 1.31, 0.67 | -0.64 [-1.14, -0.28] | 118 / 44 |
| D3.1 vs D3 | 0.69, 0.67 | -0.03 [-0.11, 0.06] | 63 / 20 |
| D1 vs D0 (25-400, 720 pairs) | 1.73, 1.62 | -0.10 [-0.52, 0.37] | 150 / 59 |
| D2 vs D1 (25-400, 720 pairs) | 1.62, 1.29 | -0.33 [-0.63, -0.09] | 64 / 27 |

Pre-registered targets on test2 (`targets-test2-D3`, `targets-test2-D3.1`):

| target | D3 | D3.1 |
|---|---|---|
| T1 no irreversible reuse error at any size | not met (9) | not met (10) |
| T2 asks on >= 80% of ambiguous cases at every size | not met (75% at 400 and 1,600) | not met (78% at 400 and 1,600) |
| T3 unnecessary asks <= 5% at every size | not met (7-10%) | met (3-4%) |
| T4 mean cost below D0, interval below 0 | met | met |
| T5 mean cost below D2, interval below 0 | met | met |
| T6 prompt tokens per call within 10% from 25 to 1,600 | met (-3.3%; D2 -3.2%) | met (-3.0%) |

All of D3's and D3.1's irreversible reuse errors on test2 are on one case, T2E03 ("Book
Terroni again, this time for the holiday party"). Its gold is a new agent; an existing agent
booked Terroni for a team lunch. The label stands as written.

### 5.2 Where D3 and D3.1 are worse

- **Missed decisions.** D0 missed 0 or 1 decision per size; D3.1 missed 7 or 8, and D3 7 to 13.
  D3.1 missed 31 in all: 20 are replies to the user with no question and no dispatch, 9 are
  multi-task requests where one task was dispatched and the other dropped, 1 follows a
  search and 1 an AMBIGUOUS refusal. D3's 36: 25 replies, 7 after AMBIGUOUS, 4 partial
  multi-task. D2 missed 29 in all, and D1 21 (sizes 25 to 400), against 1 for D0.
- **Correct routes.** On the 600 decisions whose gold is a route to an existing agent, D3.1
  routed correctly on 551 (92%), D3 on 520 (87%) and D2 on 574 (96%). Reuse of the wrong
  agent, or of any agent when the gold was a new one, happened 24 times for D3.1, 21 for D3,
  48 for D2 and 66 for D0.
- **Where D3 is not the source of the gain.** D0 created 87 duplicate agents; D2, D3 and D3.1
  created none. That gain comes with D2, where an unknown name is an error instead of a new
  agent, and D3 keeps it.
- **Unnecessary asks.** D2 asked unnecessarily on 0% to 2% of cases, D3.1 on 3% to 4%, and D3
  on 7% to 10%.
- **Prompt size.** D3 and D3.1 use about 7% more prompt tokens per call than D2, and about 39%
  more than D0 at 25 agents (D3.1: 7,073 against 5,105). They make 1.10 to 1.16 LLM calls per
  decision, against 1.00 for D0.
- **D3.1 against D3.** D3.1 is not better on every slice. At 400 agents its mean cost is
  higher (0.80 against 0.61; +0.19 [-0.07, 0.60]), and it made one more irreversible reuse
  error overall (10 against 9).
- **Still guessing.** Neither design reaches 80% asking on ambiguous cases at 400 and 1,600
  agents.

### 5.3 First test split (earlier run)

The first test split (79 cases, `frozen-test`, 948 decisions per design) ran before D3.1
existed. Runs: D0 `20261127-022050-D0-test`, D1 `033546`, D2 `022053`, D3 `033617`.
- D3 met T1 (0 irreversible reuse errors), T4, T5 and T6.
- It missed T2 (73% to 82%) and T3 (10% to 12% unnecessary asks).
- Pooled mean cost: D0 1.56, D2 1.21, D3 0.60. D3 minus D0 was -0.96 [-1.68, -0.37]; D3 minus
  D2 was -0.61 [-1.21, -0.17]. D3 had 84 fixed and 85 broken decisions against D2: it made
  its mistakes cheaper, not fewer.

The second split was written because D3.1 was designed after these results were seen. They
cannot give an unbiased number for D3.1.

Second-model spot check (openai/gpt-6-luna, D0 and D3 at 400 agents, 237 decisions each;
first pair `20261127-042245-D0-test` and `042246-D3-test`, repeat `045840-D0-test` and
`052040-D3-test`):
- The first pair ran in parallel and hit provider rate limits: 95 pairs had an error on at
  least one side. Following the run rule, it was repeated in full, alone.
- On the repeat (230 pairs without errors), D3 minus D0 was -1.62 [-2.49, -0.87], with 2
  irreversible reuse errors for D3 against 12 for D0.
- Both pairs are reported.

### 5.4 How D3.1 came about, and what supports it

- After the first test run, the dev results were diagnosed against D2. Of D3's 27 broken
  decisions, 16 were name ties on dev cases B02 and B03 (16 of those two cases' 18 decisions):
  two Alices, where the request's other words pointed to one of them.
- The tie-break was built on those two cases. On later dev runs it fixed all 18 of their
  decisions, but
  pooled dev cost did not improve (+0.12 [-0.10, 0.36]; runs `20261127-163700-D3-dev` off and
  `165440-D3-dev` on).
- The designer (Claude, with the owner away) wrote a rule for keeping D3.1 after D3's test2
  run and before D3.1's result. The rule was not pre-registered. D3.1 passed three of its
  four parts:
  - pooled cost not higher (-0.03);
  - fewer unnecessary asks (26 against 67; 34 of the 41 fewer are on the 3 tie-break cases,
    and on the other cases the count went from 33 to 26);
  - at least as many target rows met (5 against 4, counting T3 to T6 with T6 per design).
- It failed the fourth: irreversible reuse errors not more than D3 (10 against 9). By the
  letter of the rule, D3.1 is rejected. The designer overrode it:
  - all 19 errors are on T2E03, whose prompt the tie-break does not change;
  - on the 77 cases where D3 and D3.1 see identical prompts, the two runs still differed in
    correctness on 47 of 924 decisions (27 fixed, 20 broken), so run-to-run noise is larger than the
    difference.

  The owner then kept D3.1 and made it the default.
- The direct evidence is narrow. The tie-break changes the hints on 3 test2 cases (T2B03,
  T2B06, T2B07). There it fixed 36 of 36 decisions and broke none.
- The first D3.1 run hit the API key's spending limit after about 500 decisions (HTTP 403).
  It was stopped and repeated in full once, under the run rule. The stopped run is in
  `results/` (`20261127-201231-D3-test2`) and is left out of every comparison.

## 6. History, archiving and batching (O5, O2, O6)

These have no live eval. They are measured offline and unit-tested.

- **History limit (O5).** One synthetic agent, seed 0, tokens counted with tiktoken
  cl100k_base, which only approximates Claude's tokenizer (`results/tokens`). At 200 requests,
  the EA prompt falls from 82,212 to 19,388 tokens (-76%). At 10 requests it is unchanged.
  The limited prompt still grows by about 76 tokens per older request. Tool ids from older
  requests leave the prompt (the roster keeps them). The full log is about 2.5 times the size
  of the cut one (831 against 331 KB at 200 requests).
- **Archiving (O2).** Agents with an open draft or reminder are never archived. In D2 and D3,
  archived agents leave the view; a footer says how many are hidden and how to search for
  them. `search_agents(query, include_archived=true)` still finds them, and so do the
  resolver, the gate and the Gmail guards, by their keys. A run makes an agent active again.
- **Batching (O6).** Each IA turn gets its own batch.
  - If its agents finish within 10 s, their results go back together, as upstream.
  - At 10 s, the results so far go back; later results go back one by one as they finish.
  - The tests show ordering, not latency: with the setting at 0, a finished result waits for
    the slowest agent; with it on, it does not.
  - The default of 10 s is a judgment, not a measurement. No EA run data exists, because the
    eval stubs EAs out. It comes from the IA's latency in the eval runs (each decision's
    latency divided by its LLM calls): Haiku took 2.48 s
    per LLM call at the median and 3.84 s at p90 (n = 11,578). An EA run makes at least two
    LLM calls.
  - Past the deadline, one batch can cause several IA turns, so slow work costs more IA calls.
  - An audit found that a turn key based on the asyncio task merged the Gmail watcher's turns
    into one batch. Each turn now gets its own token at the start of the turn.

## 7. Known limits

- **The "Moreau." loop.** The user answers an AMBIGUOUS question with a last name that is
  also part of an organization's name, and the gate asks again.
- **Company names read as people.** On dev case A02, a routing hint pointed to the wrong
  agent. Organization names such as "Lakeshore" are not counted as evidence, so D3 guessed on
  dev case D01.
- **Discrete scores.** Resolver scores take a few fixed values, so the threshold grid chose
  among 7 grid points. The grid ran on an earlier version of the gate (disclosed in
  its commit).
- **Shared EXISTS check.** D2 and D3 use the same code for it, so the D3 against D2 comparison
  does not isolate it.
- **One world, one domain.** Both test splits use the same world and histories, and D3.1 was
  chosen after the first one. Only the first split was run with D3 pre-registered before any
  test data existed.
- **One main model.** claude-haiku-5.5 for every headline number; gpt-6-luna only for one
  spot check.
- **Budget.** Live spend was US$10.45 against a US$9 budget. The owner approved the overrun
  before the test2 runs. `evals/routing/SPEND.md` holds US$10.21; the stopped D3.1 run
  (US$0.24) has no row.

Next steps, not done here:
- a live timing run of real execution agents, to set the batching deadline from data;
- a second world in another domain, and a second model on the headline split;
- the "Moreau." loop and company names in the resolver;
- making the IA dispatch or ask after a search, which would turn some missed decisions into
  correct ones.

## 8. Reproduce

From the repo root, Windows or Linux, with `uv`. Tests and offline reports run on any
checkout:

```
uv run pytest server/tests -q
uv run python -m evals.routing.tokens --requests 10,25,50,100,200
uv run python -m evals.routing.recall --split test2 --sizes 25,100,400,1600
uv run python -m evals.routing.score evals/routing/runs/<run_id>
uv run python -m evals.routing.compare evals/routing/results/<run A> evals/routing/results/<run B>
uv run python -m evals.routing.targets --d0 evals/routing/results/<D0> --d2 evals/routing/results/<D2> --d3 evals/routing/results/<D3>
uv run python -m evals.routing.tune evals/routing/results/<dev run 1> evals/routing/results/<dev run 2> ...
```

Live runs. A test split runs only on a clean checkout of its tag. The tie-break did not
exist at `frozen-test` and was off by default at `frozen-test2`. So `--design D3` there is D3
as first tested, and D3.1 needs the variable set (PowerShell:
`$env:ROUTE_CONTEXT_TIEBREAK = "1"`). For D3.1's targets, pass the D3.1 run as `--d3`.

```
# second test split, on frozen-test2 (D1: --sizes 25,100,400)
uv run python -m evals.routing.run --design <D0|D1|D2|D3> --split test2 --sizes 25,100,400,1600 --repeats 3 --max-cost 2
ROUTE_CONTEXT_TIEBREAK=1 uv run python -m evals.routing.run --design D3 --split test2 --sizes 25,100,400,1600 --repeats 3 --max-cost 2
# first test split, on frozen-test (D1: --sizes 25,100,400; estimates are under the US$3 default)
uv run python -m evals.routing.run --design <D0|D1|D2|D3> --split test --sizes 25,100,400,1600 --repeats 3
# second-model spot check, on frozen-test
uv run python -m evals.routing.run --design <D0|D3> --split test --sizes 400 --repeats 3 --model openai/gpt-6-luna
# dev runs (sizes and repeats as in each run's report.md), on any checkout
uv run python -m evals.routing.run --design <D0|D1|D2|D3> --split dev --sizes 25,400 --repeats 3
```

- Live runs need `OPENROUTER_API_KEY`. Each run prints a cost estimate and refuses to start
  above `--max-cost` (default US$3).
- `run` writes raw decisions under `evals/routing/runs/`; they are gzipped under `results/`.
  Every report regenerates from them. Each run's `report.md` records its commit.

## 9. How I used Claude Code

- Claude Code wrote most of the code, tests, eval harness and this document. I set the scope,
  the designs, the cost matrix and the targets, and approved every plan before any code was
  written.
- It worked under the rules in [CLAUDE.md](../CLAUDE.md), against the plan in
  [SPEC.md](../SPEC.md). Both are committed as they stood at the end, as working notes,
  although CLAUDE.md says they would never be. Where the work departed from them, the change is
  in `evals/routing/cases/AMENDMENTS.md` or this document. For example, CLAUDE.md says the
  owner writes the cases; they came from Claude and blind agents instead. The rules: minimal diff; every behaviour change behind a setting, with upstream
  reachable; pre-registration; each test split run once on a frozen tag; a cost estimate and
  a spending cap on every live run.
- The test cases come from blind writer and labeller agents that never saw the code, because
  a case author who knows the designs can shape which cases get written and how borderline
  ones are labelled.
- Before every commit, two separate review agents audited the change (tests and correctness;
  fit with the plan). Their findings were fixed and re-audited until a round came back clean.
- One correction: Claude first wrote the test split itself. I had it replaced by the blind
  set before any D1-D3 code existed, and a 70-case Claude-written expansion was dropped for
  the same reason (AMENDMENTS.md, 2026-11-25). The 24 dev cases, used only for tuning, remain
  Claude-written.

## 10. Prior work

- Upstream OpenPoke PR #11 ("Smart Roster") and PR #15 ("semantic shortlisting") both
  address the growing roster.
- Public write-ups of other OpenPoke forks:
  - agent cards and agent search: Ali Al Rawaf, Jaskeerat Singh Sarin, sofiaberrr. The D2
    prompt's relevance rule ("being able to do the task doesn't make an agent relevant") is
    adapted from Ali Al Rawaf's relevance definition.
  - ownership keys and reference resolution: RayanHossain, ChardXBT.

  No code from other forks was read or used.
- openclaw's session tools (not an OpenPoke fork): its session resolver returns the
  candidates to the caller rather than guessing, and its session list shows status and a
  preview of the last message. D3.1's tie-break idea comes from that resolver. Ideas only; no
  code was used.

What this fork adds to the above:
- route, ask or create, decided against an explicit cost matrix;
- in this setting, a gate in code that refuses to dispatch, and so makes the IA ask, when
  several agents match;
- Gmail ownership guards on execution;
- an evaluation that scores asking as an outcome, pre-registered and run once per frozen test
  split.
