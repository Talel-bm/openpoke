# Routing eval 20261127-042245-D0-test

Status: complete. Model: openai/gpt-6-luna. Commit: d0684e9b14dc. Decisions: 237. Spend: $0.0801.

**56 decisions ended in an error.** They count in the outcome rates and are left out of mean cost, the two ask rates, tokens, calls and latency.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D0 | 400 | 237 | 75 (32% [26%-38%]) | 4 (2% [1%-4%]) | 25 (11% [7%-15%]) | 11 (5% [3%-8%]) | 7 (3% [1%-6%]) | 11 (5% [3%-8%]) | 25 (11% [7%-15%]) | 11 (5% [3%-8%]) | 12 (5% [3%-9%]) | 56 (24% [19%-29%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D0 | 400 | 56 | 2.43 | 9 / 14 | 25 (50% [37%-63%]) | 11 (8% [5%-14%]) | 11788 | 6626 | 9964 | 0.34 | 1.78 | 4.42 / 3.38 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D0 | 400 | 16/30 (53%) / 0.87 | 14/30 (47%) / 1.41 | 16/30 (53%) / 2.12 | 18/30 (60%) / 1.25 | 4/27 (15%) / 7.70 | 13/30 (43%) / 1.14 | 3/30 (10%) / 5.36 | 20/30 (67%) / 0.27 |
