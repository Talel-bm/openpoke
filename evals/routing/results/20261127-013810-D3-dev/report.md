# Routing eval 20261127-013810-D3-dev

Status: complete. Model: openai/gpt-6-luna. Commit: 13a17ed34bb6. Decisions: 24. Spend: $0.0056.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 24 | 13 (54% [35%-72%]) | 2 (8% [2%-26%]) | 3 (12% [4%-31%]) | 2 (8% [2%-26%]) | 0 (0% [0%-14%]) | 3 (12% [4%-31%]) | 0 (0% [0%-14%]) | 0 (0% [0%-14%]) | 1 (4% [1%-20%]) | 0 (0% [0%-14%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 0.67 | 0 / 1 | 3 (100% [44%-100%]) | 2 (10% [3%-29%]) | 9446 | 4277 | 9177 | 0.23 | 2.21 | 5.09 / 3.77 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 3/3 (100%) / 0.00 | 1/3 (33%) / 0.67 | 3/3 (100%) / 0.00 | 3/3 (100%) / 0.00 | 2/3 (67%) / 1.67 | 3/3 (100%) / 0.00 | 0/3 (0%) / 3.00 | 3/3 (100%) / 0.00 |
