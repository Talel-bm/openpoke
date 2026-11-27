# Routing eval 20261127-014037-D3-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: 13a17ed34bb6. Decisions: 24. Spend: $0.0121.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 24 | 15 (62% [43%-79%]) | 2 (8% [2%-26%]) | 3 (12% [4%-31%]) | 3 (12% [4%-31%]) | 0 (0% [0%-14%]) | 1 (4% [1%-20%]) | 0 (0% [0%-14%]) | 0 (0% [0%-14%]) | 0 (0% [0%-14%]) | 0 (0% [0%-14%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 0.25 | 0 / 0 | 3 (100% [44%-100%]) | 3 (14% [5%-35%]) | 7997 | 7109 | 5690 | 0.51 | 1.12 | 2.60 / 2.28 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 3/3 (100%) / 0.00 | 1/3 (33%) / 0.67 | 3/3 (100%) / 0.00 | 3/3 (100%) / 0.00 | 2/3 (67%) / 0.33 | 3/3 (100%) / 0.00 | 2/3 (67%) / 1.00 | 3/3 (100%) / 0.00 |
