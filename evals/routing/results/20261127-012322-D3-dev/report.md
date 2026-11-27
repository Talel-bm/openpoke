# Routing eval 20261127-012322-D3-dev

Status: complete. Model: openai/gpt-5.4-nano. Commit: 13a17ed34bb6. Decisions: 24. Spend: $0.0116.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 24 | 5 (21% [9%-40%]) | 0 (0% [0%-14%]) | 1 (4% [1%-20%]) | 7 (29% [15%-49%]) | 0 (0% [0%-14%]) | 10 (42% [24%-61%]) | 1 (4% [1%-20%]) | 0 (0% [0%-14%]) | 0 (0% [0%-14%]) | 0 (0% [0%-14%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 1.96 | 0 / 0 | 1 (33% [6%-79%]) | 7 (33% [17%-55%]) | 4354 | 4179 | 2603 | 0.48 | 1.04 | 1.11 / 1.06 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 1/3 (33%) / 2.00 | 1/3 (33%) / 1.33 | 1/3 (33%) / 2.00 | 1/3 (33%) / 4.33 | 0/3 (0%) / 1.67 | 1/3 (33%) / 0.67 | 0/3 (0%) / 1.67 | 1/3 (33%) / 2.00 |
