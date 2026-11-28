## Context
This is a fork of OpenPoke (github.com/shlokkhemani/openpoke) for a take-home:
find where "agent overload" shows up in OpenPoke, fix it inside this codebase,
and prove the fix with tests and evaluators. Reviewers are senior engineers who
know this problem well. They will read the diff line by line and ask why.
SPEC.md is the plan and the source of truth. If SPEC.md and this file conflict,
stop and ask. WORKLOG.md holds status, decisions made in conversation, verified
facts and carry-forward notes: read it at the start of every session and keep it
updated. CLAUDE.md, SPEC.md and WORKLOG.md are never committed.

## Roles
- The owner (Talel) decides scope, design, labels, costs and wording of
  judgments. Claude proposes, implements, tests and reviews.
- Before any non-trivial step: survey the real code/data, then present a short
  plan (files, functions, tests, risks). Wait for approval. No code before that.
- If something in SPEC.md turns out wrong on contact with the code, say so with
  evidence (file:line) and propose the smallest change; don't silently deviate.

## Scope rules (most important)
1. Minimal, reviewable diff. Change OpenPoke only where the spec says. No
   refactors, renames, reformatting or "cleanups" outside the task.
2. Follow upstream style: type hints, module-level docstrings, `logger` from
   server.logging_config, small functions, existing naming. Python 3.10
   compatible (no 3.11+ syntax or stdlib-only features).
3. Every behaviour change sits behind a setting in server/config.py, and the
   upstream behaviour stays reachable (ROUTING_DESIGN=D0 must reproduce upstream).
4. Backward compatible data: an old roster.json (list of names) must load and
   migrate in place; old agent logs keep working.
5. Out of scope unless SPEC.md says otherwise: UI, model selection features,
   user profiles/memory of the user, new integrations, MCP, voice, deployment.
6. Never add a dependency without asking. Runtime deps go in
   server/requirements.txt, dev/eval deps in server/requirements-dev.txt.

## Data and secrets
- Never read or write server/data/ from tests or evals. They set
  OPENPOKE_DATA_DIR to a temp dir BEFORE importing anything under server/.
- Never print, log or commit .env or API keys. Check `git status` before commits.
- Fixtures are written through the production writers (log store, conversation
  log, working-memory log, registry save) so formats are byte-identical. Never
  hand-format log lines.

## Evaluation integrity (non-negotiable)
- Case files under evals/routing/cases/ are written by the owner. Claude never
  writes or edits gold labels. Claude may flag a case it believes is wrong, with
  the reason; the owner decides and the change goes into
  evals/routing/cases/AMENDMENTS.md with date and reason.
- The test split is pre-registered (commit tagged `preregistered`). After that tag,
  test cases, metrics definitions, cost matrix and targets do not change.
- The test split is run ONCE, on a tagged frozen commit (`frozen-test`). The
  runner refuses to run split=test unless HEAD is that tag and the working tree is
  clean. Tuning uses split=dev only.
- Every live run prints a cost estimate first and refuses to start if it exceeds
  --max-cost (default 3 USD). Spend is recorded in evals/routing/SPEND.md.
- Results are written by scripts only. Never edit a results file by hand. Reports
  are regenerated from raw decisions.
- Report every metric for every design, including ones where D3 is worse.
- Never read, copy or run code from other OpenPoke forks. Public write-ups may be
  cited in docs/agent-overload.md "Prior work"; nothing else.

## Testing
- `uv run pytest server/tests -q` must pass offline, on Windows and Linux, with
  no API key and no network. Live tests are marked `@pytest.mark.live` and
  skipped by default.
- Each module in the spec gets unit tests, including at least one test that
  would fail if the key rule were broken (e.g. a held lock must not empty the
  roster; an agent must not execute a draft it doesn't own).
- Dataset integrity tests live in server/tests/test_eval_cases.py (see SPEC 9.6).
- Seeds everywhere; same seed -> byte-identical fixtures.

## Commits
- One step (or one fix) per commit, with its tests. Message: imperative, says
  what and why ("Make roster saves atomic and Windows-safe: open('w') truncated the
  file before the lock was taken").
- Work on branch agent-overload. Don't push to upstream; don't open PRs upstream.
- Don't commit large raw run files: gzip them under evals/routing/runs/ (or leave
  them out and keep the command); commit compact report.md/report.json.

## Review before every commit (two passes)
1. Correctness: run the tests; check edge cases on real fixture data; verify any
   claim against the data before writing it in docs.
2. Design: is this the smallest change that does the job? Does it match upstream
   style? Is the old behaviour still reachable? Anything a reviewer would ask "why?"
   about that isn't explained in a comment or the spec?

## Writing (docs, reports, commit messages)
- Plain English, short sentences, numbers with intervals and sample sizes.
- Say what improved, by how much, and what didn't. No "solved", no superlatives.
- Credit prior work precisely; never present someone else's idea as new.

## Environment
- Windows 10, PowerShell, uv, Python 3.12 venv (code stays 3.10-compatible).
- Run modules from the repo root: `uv run python -m evals.routing.run ...`.

## Glossary
IA: interaction agent (talks to the user, delegates). EA: execution agent (does
work with tools). Roster/registry: the list of EAs. Card: an EA's record shown to
the IA (id, name, summary, people/emails, open items, last active). Ownership key:
an identifier an EA has acted on (thread_id, message_id, draft_id, recipient
email, trigger_id). Open item: a draft not yet sent or deleted, an active trigger.
Decision outcomes: see SPEC 9.4.
