# Routing eval 20261127-045840-D0-test

Status: complete. Model: openai/gpt-6-luna. Commit: d0684e9b14dc. Decisions: 237. Spend: $0.0716.

**2 decisions ended in an error.** They count in the outcome rates and are left out of mean cost, the two ask rates, tokens, calls and latency.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D0 | 400 | 237 | 98 (41% [35%-48%]) | 5 (2% [1%-5%]) | 27 (11% [8%-16%]) | 15 (6% [4%-10%]) | 8 (3% [2%-7%]) | 12 (5% [3%-9%]) | 33 (14% [10%-19%]) | 21 (9% [6%-13%]) | 16 (7% [4%-11%]) | 2 (1% [0%-3%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D0 | 400 | 2 | 2.59 | 12 / 25 | 27 (45% [33%-58%]) | 15 (9% [5%-14%]) | 11899 | 6626 | 11186 | 0.30 | 1.80 | 4.00 / 3.41 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D0 | 400 | 19/30 (63%) / 1.10 | 16/30 (53%) / 2.07 | 18/30 (60%) / 2.20 | 23/30 (77%) / 1.17 | 5/27 (19%) / 7.07 | 18/30 (60%) / 1.20 | 4/30 (13%) / 5.97 | 27/30 (90%) / 0.30 |
