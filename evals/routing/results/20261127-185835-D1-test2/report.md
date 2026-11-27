# Routing eval 20261127-185835-D1-test2

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: 95549cf841c0. Decisions: 720. Spend: $1.4116.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 | 25 | 240 | 142 (59% [53%-65%]) | 16 (7% [4%-11%]) | 26 (11% [8%-15%]) | 5 (2% [1%-5%]) | 0 (0% [0%-2%]) | 5 (2% [1%-5%]) | 32 (13% [10%-18%]) | 0 (0% [0%-2%]) | 14 (6% [4%-10%]) | 0 (0% [0%-2%]) |
| D1 | 100 | 240 | 142 (59% [53%-65%]) | 15 (6% [4%-10%]) | 22 (9% [6%-13%]) | 1 (0% [0%-2%]) | 3 (1% [0%-4%]) | 9 (4% [2%-7%]) | 33 (14% [10%-19%]) | 0 (0% [0%-2%]) | 15 (6% [4%-10%]) | 0 (0% [0%-2%]) |
| D1 | 400 | 240 | 137 (57% [51%-63%]) | 15 (6% [4%-10%]) | 26 (11% [8%-15%]) | 8 (3% [2%-6%]) | 2 (1% [0%-3%]) | 7 (3% [1%-6%]) | 30 (12% [9%-17%]) | 0 (0% [0%-2%]) | 15 (6% [4%-10%]) | 0 (0% [0%-2%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 | 25 | 0 | 1.56 | 6 / 8 | 26 (43% [32%-56%]) | 5 (3% [1%-6%]) | 7863 | 7798 | 4313 | 0.66 | 1.01 | 2.83 / 2.68 |
| D1 | 100 | 0 | 1.71 | 6 / 9 | 22 (37% [26%-49%]) | 1 (1% [0%-3%]) | 14346 | 14286 | 4313 | 1.31 | 1.00 | 2.91 / 2.88 |
| D1 | 400 | 0 | 1.61 | 6 / 9 | 26 (43% [32%-56%]) | 8 (4% [2%-9%]) | 40282 | 40282 | 4295 | 3.92 | 1.00 | 3.22 / 3.08 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D1 | 25 | 27/30 (90%) / 0.30 | 26/30 (87%) / 0.33 | 18/30 (60%) / 3.70 | 21/30 (70%) / 1.40 | 16/30 (53%) / 5.33 | 16/30 (53%) / 1.40 | 30/30 (100%) / 0.00 | 30/30 (100%) / 0.00 |
| D1 | 100 | 27/30 (90%) / 0.30 | 25/30 (83%) / 0.73 | 19/30 (63%) / 3.37 | 22/30 (73%) / 1.97 | 15/30 (50%) / 5.50 | 15/30 (50%) / 1.50 | 26/30 (87%) / 0.30 | 30/30 (100%) / 0.00 |
| D1 | 400 | 27/30 (90%) / 0.30 | 25/30 (83%) / 0.43 | 19/30 (63%) / 3.07 | 18/30 (60%) / 2.10 | 15/30 (50%) / 5.50 | 16/30 (53%) / 1.33 | 28/30 (93%) / 0.13 | 30/30 (100%) / 0.00 |
