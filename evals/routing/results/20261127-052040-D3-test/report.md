# Routing eval 20261127-052040-D3-test

Status: complete. Model: openai/gpt-6-luna. Commit: d0684e9b14dc. Decisions: 237. Spend: $0.0609.

**5 decisions ended in an error.** They count in the outcome rates and are left out of mean cost, the two ask rates, tokens, calls and latency.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 400 | 237 | 107 (45% [39%-52%]) | 9 (4% [2%-7%]) | 47 (20% [15%-25%]) | 27 (11% [8%-16%]) | 0 (0% [0%-2%]) | 16 (7% [4%-11%]) | 12 (5% [3%-9%]) | 5 (2% [1%-5%]) | 9 (4% [2%-7%]) | 5 (2% [1%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 400 | 5 | 1.00 | 2 / 12 | 47 (78% [66%-87%]) | 27 (16% [11%-22%]) | 8690 | 4140 | 8142 | 0.26 | 2.10 | 4.52 / 3.25 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 400 | 27/30 (90%) / 0.10 | 17/30 (57%) / 0.48 | 30/30 (100%) / 0.00 | 19/30 (63%) / 1.71 | 9/27 (33%) / 2.69 | 26/30 (87%) / 0.31 | 7/30 (23%) / 2.73 | 28/30 (93%) / 0.20 |
