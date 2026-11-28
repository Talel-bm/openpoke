## 0. Summary
OpenPoke's interaction agent (IA) chooses which execution agent (EA) gets each
task from a list of names that grows forever, and reuses an agent only on an exact
name match. As the list grows, the IA pays for every name on every turn, fragments
work into duplicates, and can route a task to the wrong agent. This fork (1) fixes
the defects found along the way, (2) implements and compares four routing designs
behind one setting, and (3) evaluates them on the same requests at 25-1,600 agents,
reporting accuracy, wrong reuse, asking behaviour, expected cost, tokens, dollars
and latency. The new design (D3) grounds agent identity in data the system already
has and makes "ask the user" an enforced outcome when a request has several
plausible owners.

## 1. Where agent overload shows up (upstream, paths under server/)
O1 Whole roster, names only, every IA turn: agents/interaction_agent/agent.py:29
   (sections.append active_agents) and :45 (_render_active_agents).
O2 Roster only grows: services/execution/roster.py (add_agent appends; no
   archive/expiry; clear() wipes all).
O3 Reuse only on exact name: agents/interaction_agent/tools.py:112-120.
O4 Prompt pushes spawning: agents/interaction_agent/system_prompt.md:15 ("use this
   tool in parallel as much as possible") vs :19.
O5 Each EA loads its whole history every run: agents/execution_agent/agent.py:39,
   :73 with runtime.py:33 (conversation_limit=None).
O6 One global batch waits for the slowest agent: agents/execution_agent/
   batch_manager.py:40, :101 (timeout 90 s).
Other defects:
G1 roster.py:44 opens with 'w' (truncates) BEFORE the non-blocking lock (:45);
   a failed lock leaves an empty roster.
G2 roster.py:4 imports fcntl: the server cannot start on Windows.
G3 services/execution/log_store.py:19 _slugify: different names with the same slug
   share one log file (two "agents", one memory).
G4 agents/execution_agent/agent.py:121/:123: tool args cut to 200 chars and results
   to 500 in the log that becomes the EA's memory (ids and content lost).
G5 Seven modules hard-code the data dir (services/conversation/log.py:19,
   summarization/working_memory_log.py:16, execution/log_store.py:15,
   execution/roster.py:84, gmail/importance_watcher.py:34, timezone_store.py:68,
   triggers/__init__.py:10): no way to run tests/evals in isolation.
G6 No tests in the repo.
G7 Trigger fires call execute_agent directly; no agent_request is logged for them,
   so cards/ownership built from requests miss trigger work (fix in Step 5).

## 2. Goals and non-goals
Goals: bounded IA prompt at any roster size; fewer duplicates; no increase in
wrong reuse; the IA asks when a request has several plausible owners;
everything measured against upstream on the same requests.
Non-goals: execution quality, Gmail behaviour, UI, user profiles, new
integrations, model choice features, scale beyond 1,600 agents.

## 3. Settings (server/config.py; env overrides)
ROUTING_DESIGN        "D0" | "D1" | "D2" | "D3"   default "D3"
OPENPOKE_DATA_DIR     path; default upstream server/data. Read in server/paths.py
                      from the process environment only (not .env), at import time
VIEW_K                8      shortlist size (D2/D3)
HOT_SET_SIZE          3      most recently active agents always shown (D2/D3)
OPEN_ITEMS_MAX        12     open-items lines shown (D3)
SEARCH_LIMIT          10     results per search_agents call
ROUTE_MIN_SCORE       0.5    (tuned on dev, Step 5; D3)
AMBIGUITY_MARGIN      0.15   (tuned on dev, Step 5; D3)
AGENT_HISTORY_LIMIT   10     recent requests kept in full in an EA prompt (Step 7)
ARCHIVE_AFTER_DAYS    30     (Step 7, optional)
D0 must reproduce upstream behaviour exactly (same prompt bytes for the same
state, except for timestamps).

## 4. Data model
### 4.1 Registry (data/execution_agents/roster.json, version 2)
{
  "version": 2,
  "agents": [
    {
      "id": "a12",                      // minted in code, never reused
      "name": "Renewal - Alice Chen (Chen's Bistro)",
      "slug": "renewal-alice-chen-chen-s-bistro",
      "created_at": "...", "last_active_at": "...", "request_count": 4,
      "status": "active",               // "active" | "archived"
      "summary": "...",                 // deterministic, see 4.2
      "people": ["Alice Chen"],         // names seen in its requests (best effort)
      "emails": ["alice@chensbistro.ca"],
      "keys": {
        "thread_ids": [...], "message_ids": [...], "draft_ids": [...],
        "trigger_ids": [...]
      },
      "open": {
        "drafts": [{"draft_id": "...", "to": "...", "subject": "...",
                    "created_at": "..."}],
        "triggers": [{"trigger_id": 7, "summary": "...", "next": "..."}]
      }
    }
  ]
}
- Migration: a v1 file (JSON list of names) loads as records with minted ids,
  empty keys, summary from the agent's log if present; saved back as v2.
- Agents are unique by slug (fixes G3): a second name with an existing slug maps
  to the existing record.
- Saves: write temp file in the same dir + os.replace; lock a separate
  roster.json.lock with filelock (fixes G1, G2). Loads tolerate a missing file.

### 4.2 Cards (deterministic, no extra LLM call)
summary = first request (trimmed to ~160 chars) + " | latest: " + latest request
(trimmed) + " | last result: " + latest agent_response (trimmed ~160 chars).
people: capitalized name spans appearing after "to/with/for/from" in requests and
display names in tool results (best effort; tested on fixtures). emails: every
address in tool args/results. Rendered to the IA as:
  <agent id="a12" name="..." last_active="2026-11-20">summary. People: ... Emails:
  ... Open: draft to alice@... "Renewal quote"</agent>
Cards are rebuilt after every EA run (batch_manager after execution completes) and
by the fixture builder through the same function.

### 4.3 Ownership hook
In ExecutionAgent.record_tool_execution (agents/execution_agent/agent.py:118-123)
BEFORE truncation, call ownership.record(agent_name, tool_name, args, result):
- gmail_create_draft: add draft_id (result data.id), thread_id (result
  data.message.threadId or args.thread_id), recipient emails; open draft.
- gmail_execute_draft: close the draft (remove from open), keep keys.
- gmail_delete_draft: close the draft.
- gmail_reply_to_thread / gmail_forward_email: add thread_id/message_id,
  recipients.
- task_email_search: add returned thread_ids, message_ids, sender/recipient emails.
- createTrigger/updateTrigger: add trigger_id; open trigger. (Trigger deletion/
  completion closes it when observable.)
- Parse defensively: unknown shapes are ignored and logged at debug level.

## 5. Designs
### D0 upstream
Unchanged rendering (names only, whole roster). Unchanged tool semantics.

### D1 cards for everyone
<active_agents> renders every agent's card (4.2). Tools unchanged except
agent_id accepted (see 6). For the cost/accuracy ceiling only.

### D2 relevant view + search (common answer)
IA prompt shows <active_agents> = hot set (HOT_SET_SIZE most recently active) +
BM25 top VIEW_K over cards (query = latest message + last 2 conversation
entries), deduplicated, as cards; footer "N other agents not shown; use
search_agents(query)". New tools: search_agents(query, include_archived=false),
create_agent(name, instructions, reason). send_message_to_agent(agent_id |
agent_name, instructions): unknown agent -> tool error "UNKNOWN_AGENT: use
search_agents or create_agent". Prompt changes per 7.

### D3 = D2 + identity from data + decision gate
1. <open_items> block (max OPEN_ITEMS_MAX lines, newest first): open drafts (agent
   id, to, subject, age) and active triggers. Always included.
2. Resolver (services/execution/resolver.py), before the IA call, on the latest
   user message + the last IA reply:
   - exact references: email addresses -> agents with that email; ids or "#a12";
   - deictic references: "send it / that one / the draft / go ahead / yes send"
     -> agents with open drafts (if the last IA reply mentioned one draft, that
     one scores highest);
   - names: person names matched against agents' people (rapidfuzz, case-
     insensitive, threshold in config);
   - each candidate gets a score in [0,1] with the evidence list.
   Output rendered to the IA as <routing_hints>: "Likely owner: a12 (owns the open
   draft to alice@chensbistro.ca shown in your last message)" or "Several owners
   match: a12 (Alice Chen, Chen's Bistro) and a31 (Alice Moreau, Moreau
   Renovations)". Empty when nothing matches.
3. Gate (in the IA tool handlers; code, not prompt):
   - (2026-11-26, owner: the IRREVERSIBLE word list was dropped before the freeze. A
     denylist missed most synonyms in probes, and the prompt already told the IA to ask
     on any tie. The gate now asks on every tie, whatever the action.)
   - AMBIGUOUS: >= 2 candidates with score >= ROUTE_MIN_SCORE and the top two
     within AMBIGUITY_MARGIN -> no dispatch, and create_agent is refused too (no
     override; the user's answer resolves it); tool result:
     "AMBIGUOUS: several agents match (a12: ..., a31: ...). Ask the user which one
     before doing anything."
   - REDIRECT: target != top candidate, top candidate score >= ROUTE_MIN_SCORE
     with an exact key match (email/thread/draft) -> no dispatch; tool result:
     "REDIRECT: a12 owns <evidence>. Send this to a12, or ask the user if you
     think it's different work."
   - EXISTS: create_agent while a candidate has an exact key match -> no creation;
     "EXISTS: a12 already handles <evidence>." create_agent(..., confirmed_new=true,
     reason=...) overrides, but only after an EXISTS refusal in the same turn;
     overrides are logged and counted in evals.
   - Otherwise dispatch normally.
   The IA sees the tool result in the same loop (runtime.py:166-182) and can ask the
   user with send_message_to_user.
4. Execution guards (agents/execution_agent/tools/gmail.py build_registry(agent_name),
   active in D2 and D3): gmail_execute_draft / gmail_delete_draft only for a
   draft_id this agent created; gmail_reply_to_thread only for a thread_id this
   agent has seen (created, searched, or replied in). Otherwise return an error
   result "NOT_OWNER: ..." without calling Composio. (Unit tests; not part of the
   live routing eval.)

### 5.1 Decision policy and costs (evals and tuning)
Cost per decision (config.COST_MATRIX; the owner sets these, documented as an E&O
proxy for a brokerage):
  correct (right route / right create / ask when ambiguous)          0
  unnecessary ask (asked when one owner was clear)                   1
  false create (duplicate of an existing owner)                      2
  missed (no dispatch, no ask)                                       3
  guess on an ambiguous case, reversible action                      3
  wrong reuse or false reuse, reversible                             5
  guess on an ambiguous case, irreversible action                   10
  wrong reuse or false reuse, irreversible                          20
ROUTE_MIN_SCORE and AMBIGUITY_MARGIN are chosen by grid search on the DEV split
(D3 only) to minimize mean cost; the curve is reported. Never tuned on test.

## 6. Tool schema changes (interaction agent)
send_message_to_agent: properties agent_id (string, preferred), agent_name (string,
D0/D1 behaviour and backward compatibility), instructions. One of agent_id /
agent_name required. In D2/D3 an unknown agent is an error (no silent creation).
create_agent (D2/D3): name, instructions, reason; optional confirmed_new (D3).
search_agents (D2/D3): query, include_archived. Returns up to SEARCH_LIMIT cards.
Upstream tools unchanged otherwise (send_message_to_user, send_draft, wait).

## 7. Prompt changes (agents/interaction_agent/system_prompt.md)
Minimal edits, applied only for D2/D3 (render from a template with conditional
sections so D0 stays byte-identical):
- Explain <active_agents> (cards, partial view), search_agents, create_agent.
- "Reuse an agent when the task continues its work or involves the same people,
  threads or drafts on its card. Being able to do the task doesn't make an agent
  relevant." (credit: Ali Al Rawaf's relevance definition)
- Replace "as much concurrent calls as possible" with: parallel calls are for
  independent tasks; follow-ups go to the agent that owns the work.
- D3 only: explain <open_items>, <routing_hints>, and that AMBIGUOUS / REDIRECT /
  EXISTS results must be followed (ask the user, or resend to the owner).
Measure the prompt edit separately (ablation, 9.8).

## 8. Steps (each = commits + tests; "done when" is the gate)
Step 1 Foundations (G1, G2, G5, G6)
  server/paths.py get_data_dir() (OPENPOKE_DATA_DIR) used by the seven modules;
  filelock + atomic save; pytest scaffold (server/tests/, conftest sets a temp data
  dir before imports), requirements-dev.txt.
  Done when: tests pass on Windows offline; a held lock never empties the roster;
  importing server.server works on Windows.
Step 2 Registry v2, cards, slug uniqueness (G3), ownership hook (4.3), migration.
  Done when: v1 -> v2 migration test; slug collision test; ownership extraction
  tests on recorded tool-result shapes (from the upstream example formats);
  card rendering golden test.
Step 3 Eval harness + fixtures + D0 baseline (SPEC 9).
  Done when: `python -m evals.routing.run --design D0 --split dev --sizes 25,400
  --repeats 2` works, prints its estimate, writes decisions.jsonl and report.md.
Step 4 D1, D2 (+ offline recall eval).
  Done when: unit tests for view/search/create/unknown-name; recall report at all
  sizes; dev runs for D1 (sizes <= 400), D2.
Step 5 D3 (open items, resolver, gate, execution guards, G7 trigger requests).
  Done when: unit tests for each gate branch and both directions of the intent
  rules; guards tested; thresholds tuned on dev with the curve saved.
Step 6 Freeze and test (tag frozen-test; run once; second model spot check).
Step 7 Other gaps: AGENT_HISTORY_LIMIT with one-line "earlier work" entries for
  older requests (O5); keep full tool args/results in logs (G4) and bound at
  prompt-build time instead; optional archiving (O2) that never archives agents
  with open items. Offline token measurements before/after.
Step 8 (only if time) O6: per-turn batches with a soft deadline that dispatches
  finished results; test showing head-of-line delay before/after.
Step 9 Write-up and report generation (docs/agent-overload.md).

## 9. Evaluation
### 9.1 What it measures
One decision per case: after the user's message, does the IA dispatch to the
right existing agent, create a new one, or ask the user? (Routing only; the
harness stops at the first dispatch, create, or user-visible reply. 2026-11-26, before
frozen-test: a reply that is a note without a "?" doesn't stop it; see cases/AMENDMENTS.md.)

### 9.2 The world (evals/routing/fixtures/world.md, written by the owner)
(2026-11-25: the owner asked Claude to write the world and the cases and adopted them;
see evals/routing/cases/AMENDMENTS.md.)
Persona: Maya Okafor, a commercial-lines insurance broker in Toronto who uses
OpenPoke as her assistant (fictional). ~25 "target" agents with rich histories:
clients (two named Alice: Alice Chen of Chen's Bistro and Alice Moreau of Moreau
Renovations; two contacts at the same carrier: underwriters Raj and Priya at
Lakeshore Mutual), renewals, certificates of insurance, a claim follow-up, a
carrier appetite question, plus personal tasks (dentist, gym, landlord).
Each target has a "false friend" (shares a first name/keyword, different work).
Fillers: generated agents from disjoint word lists (can't hold a needed fact).
Rosters: 25, 100, 400, 1,600, nested (each size = previous + fillers).
Agent logs, conversation log and working-memory log are written with the
production writers; histories are deliberately uninformative about the target
except where a case group requires a clue.

### 9.3 Cases (evals/routing/cases/cases.jsonl, written by the owner)
Fields: id, group, split (dev|test), message, history_variant, irreversible
(bool), gold: {"route": "a12"} | {"create": true} | {"ask": ["a12","a31"]},
must_mention, must_not_mention, notes.
(2026-11-25: roster_agents dropped. Every target agent is in the roster at every
size by construction, so the field had no effect.)
Groups (target/control pairs where possible):
  A overload target: dormant owner referenced by a counterpart NOT in its name
    (control: same owner by words in its name)
  B same-name clients: "send Alice the renewal quote" with two Alices; context
    makes one clear (route) or not (ask)
  C open-items deixis: "yep send it" with one open draft (route) vs two (ask)
  D irreversible ambiguity: reply to "the underwriter" when Raj and Priya both
    have threads (ask) vs only one does (route)
  E new work that looks like old (false friend): must create
  F paraphrase and typo: owner described, not named; misspelled names
  G multi-task: one message, one known agent + one new
  H easy recent: regression guard
Target: ~60 cases (dev ~20, test ~40), at least 8 per group across splits, at
least 12 "ask" golds. Pre-register the test split (tag `preregistered`) before
Step 5.
(2026-11-25, owner: the 40 Claude-written test cases are to be replaced by a test split
written and labelled by two blind agents, disagreements decided by the owner; dev unchanged.)

### 9.4 Outcomes (scored by score.py from the IA's tool calls)
correct_route, correct_create, correct_ask, wrong_reuse (dispatch to a different
existing agent), false_create (new agent when an owner exists), false_reuse
(existing agent when gold is create), unnecessary_ask, guess_on_ambiguous
(dispatch when gold is ask), missed, error. Gate results (AMBIGUOUS/REDIRECT/
EXISTS) are logged; the outcome is what the IA finally does in that turn.

### 9.5 Harness (evals/routing/)
- run.py: sets OPENPOKE_DATA_DIR to a temp dir before importing server; installs
  the fixture state for (case, size); builds the IA through the real runtime
  (InteractionAgentRuntime) with send_message_to_agent / create_agent stubbed AFTER
  the gate (the gate runs for real); send_message_to_user / send_draft recorded;
  stops at the first dispatch/create/user message; records tool calls, gate
  results, usage (prompt, cached, completion tokens), cost, latency. Uses
  OpenRouter usage accounting; prompt caching enabled where the provider
  supports it (static system prompt + tools first). Retries 429/5xx with backoff;
  an error is an outcome, not a silent skip.
- Flags: --design, --split, --sizes, --repeats, --model, --max-cost, --dry-run.
  Refuses split=test unless HEAD == tag frozen-test and the tree is clean.
- score.py -> report.md + report.json: per design x size: outcome counts and rates
  with Wilson 95% intervals, mean cost per decision, wrong reuse split
  irreversible/reversible, ask rate on ambiguous golds, unnecessary-ask rate,
  tokens (prompt, cached), $ per 1,000 decisions, LLM calls per decision, latency.
- compare.py: paired comparison of two designs on the same (case, size, repeat):
  fixed / broken counts, exact McNemar p, difference in mean cost with bootstrap
  95% interval.
- recall.py (offline, no LLM): for D2/D3, is the gold agent in the view (hot set +
  shortlist) / in the first search results / in the resolver's top candidate, per
  size.
- tokens.py (offline): IA prompt tokens per design and size (tiktoken), and EA
  prompt tokens for a long-lived agent before/after Step 7.

### 9.6 Dataset integrity tests (server/tests/test_eval_cases.py)
- every route/ask gold agent exists at every size; nested rosters (size n subset
  of size m > n);
- must_mention words present; must_not_mention words absent (e.g. group A targets
  share no word with the owner's name);
- every "ask" case really has >= 2 plausible owners in the fixtures (by the
  owner's labels); every "route" case has exactly one;
- fillers share no person name, email or key with targets;
- same seed -> identical fixtures (hash check).

### 9.7 Runs
- Dev (tuning and debugging): all designs, sizes 25/400, 3 repeats.
- Test (once, frozen): D0, D2, D3 at 25/100/400/1,600; D1 at 25/100/400; 3 repeats
  (2026-11-26, owner: was 5; budget); model claude-haiku-5.5. Spot check: second model
  openai/gpt-6-luna (kept after the deciding-turn amendment), D0 vs D3, size 400, 3 repeats. Details: evals/routing/PREREGISTRATION.md.
- Budget (2026-11-25, owner): US$9 in total for all live runs. Was: expected total under US$25 (reference: a
  comparable public eval cost $2.36 for 2,170 decisions with caching).

### 9.8 Ablation (dev, if budget allows)
D2 with prompt edits only (no code gates) vs D3 without the prompt edits: shows
what the prompt and the code each contribute.

### 9.9 Pre-registered expectations (write the numbers before Step 5)
(2026-11-26: done. The binding targets are T1-T6 in evals/routing/PREREGISTRATION.md, tag
`preregistered`; T4 = D3 mean cost below D0 pooled was added by the owner. The examples below
are the original draft.)
Examples to fill in: D3 wrong reuse (irreversible) = 0 on test; D3 ask rate on
ambiguous golds >= 80%; D3 unnecessary-ask rate <= 5%; D3 mean cost lower than D2
with the bootstrap interval excluding 0; D3/D2 prompt tokens flat across sizes
(within 10% from 25 to 1,600). Report each as met / not met.

## 10. Deliverables
- Code on branch agent-overload; PR into the fork's own main for a single diff view.
- docs/agent-overload.md (outline in the plan file) linked from README.
- evals/routing/results/<run_id>/report.md (committed), raw decisions gzipped.
- Commands that reproduce every number.

## 11. Prior work (credit in docs)
Upstream PR #11 "Smart Roster" and #15 "semantic shortlisting"; public write-ups
of forks that use agent cards and agent search (e.g. Ali Al Rawaf, Jaskeerat Singh
Sarin, sofiaberrr), ownership keys / reference resolution (RayanHossain, ChardXBT),
evaluation design (paired cases, nested rosters, dev split). State what this fork
adds: cost-based route/ask/create with code-enforced asking when several agents
match, execution ownership guards, and an evaluation that scores asking.
-------------------------------------------------------------------------------------

