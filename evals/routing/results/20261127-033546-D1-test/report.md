# Routing eval 20261127-033546-D1-test

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: d0684e9b14dc. Decisions: 711. Spend: $1.3952.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 | 25 | 237 | 138 (58% [52%-64%]) | 19 (8% [5%-12%]) | 29 (12% [9%-17%]) | 2 (1% [0%-3%]) | 0 (0% [0%-2%]) | 9 (4% [2%-7%]) | 28 (12% [8%-17%]) | 4 (2% [1%-4%]) | 8 (3% [2%-7%]) | 0 (0% [0%-2%]) |
| D1 | 100 | 237 | 134 (57% [50%-63%]) | 21 (9% [6%-13%]) | 29 (12% [9%-17%]) | 2 (1% [0%-3%]) | 1 (0% [0%-2%]) | 15 (6% [4%-10%]) | 25 (11% [7%-15%]) | 4 (2% [1%-4%]) | 6 (3% [1%-5%]) | 0 (0% [0%-2%]) |
| D1 | 400 | 237 | 132 (56% [49%-62%]) | 19 (8% [5%-12%]) | 28 (12% [8%-17%]) | 3 (1% [0%-4%]) | 5 (2% [1%-5%]) | 9 (4% [2%-7%]) | 29 (12% [9%-17%]) | 4 (2% [1%-4%]) | 8 (3% [2%-7%]) | 0 (0% [0%-2%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 | 25 | 0 | 1.27 | 3 / 9 | 29 (48% [36%-61%]) | 2 (1% [0%-4%]) | 7825 | 7792 | 4295 | 0.65 | 1.00 | 2.68 / 2.59 |
| D1 | 100 | 0 | 1.12 | 1 / 9 | 29 (48% [36%-61%]) | 2 (1% [0%-4%]) | 14405 | 14285 | 4331 | 1.31 | 1.01 | 2.79 / 2.77 |
| D1 | 400 | 0 | 1.30 | 3 / 9 | 28 (47% [35%-59%]) | 3 (2% [1%-5%]) | 40451 | 40281 | 4313 | 3.93 | 1.00 | 3.10 / 3.00 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D1 | 25 | 30/30 (100%) / 0.00 | 22/30 (73%) / 0.80 | 20/30 (67%) / 3.33 | 20/30 (67%) / 1.33 | 19/27 (70%) / 2.59 | 22/30 (73%) / 0.80 | 23/30 (77%) / 1.47 | 30/30 (100%) / 0.00 |
| D1 | 100 | 30/30 (100%) / 0.00 | 22/30 (73%) / 0.67 | 22/30 (73%) / 2.67 | 21/30 (70%) / 1.60 | 21/27 (78%) / 1.11 | 17/30 (57%) / 1.30 | 22/30 (73%) / 1.53 | 29/30 (97%) / 0.10 |
| D1 | 400 | 29/30 (97%) / 0.03 | 21/30 (70%) / 0.90 | 21/30 (70%) / 3.00 | 21/30 (70%) / 1.30 | 19/27 (70%) / 2.59 | 20/30 (67%) / 0.93 | 18/30 (60%) / 1.80 | 30/30 (100%) / 0.00 |
