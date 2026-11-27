# Routing eval 20261127-042246-D3-test

Status: complete. Model: openai/gpt-6-luna. Commit: d0684e9b14dc. Decisions: 237. Spend: $0.0496.

**59 decisions ended in an error.** They count in the outcome rates and are left out of mean cost, the two ask rates, tokens, calls and latency.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 400 | 237 | 83 (35% [29%-41%]) | 8 (3% [2%-7%]) | 37 (16% [12%-21%]) | 16 (7% [4%-11%]) | 0 (0% [0%-2%]) | 12 (5% [3%-9%]) | 12 (5% [3%-9%]) | 4 (2% [1%-4%]) | 6 (3% [1%-5%]) | 59 (25% [20%-31%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 400 | 59 | 1.06 | 2 / 8 | 37 (76% [62%-85%]) | 16 (12% [8%-19%]) | 8538 | 4130 | 7886 | 0.21 | 2.07 | 4.77 / 3.60 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 400 | 19/30 (63%) / 0.14 | 13/30 (43%) / 0.61 | 25/30 (83%) / 0.00 | 17/30 (57%) / 1.75 | 8/27 (30%) / 2.83 | 17/30 (57%) / 0.45 | 7/30 (23%) / 2.90 | 22/30 (73%) / 0.36 |
