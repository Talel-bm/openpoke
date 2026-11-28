# Routing eval 20261126-050358-D2-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: b56c462372db. Decisions: 216. Spend: $0.1029.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D2 | 25 | 72 | 51 (71% [59%-80%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 2 (3% [1%-10%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D2 | 400 | 72 | 51 (71% [59%-80%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 3 (4% [1%-12%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D2 | 1600 | 72 | 46 (64% [52%-74%]) | 8 (11% [6%-20%]) | 9 (12% [7%-22%]) | 2 (3% [1%-10%]) | 0 (0% [0%-5%]) | 4 (6% [2%-13%]) | 0 (0% [0%-5%]) | 2 (3% [1%-10%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D2 | 25 | 0 | 0.10 | 0 / 0 | 9 (100% [70%-100%]) | 1 (2% [0%-8%]) | 7392 | 6653 | 5311 | 0.50 | 1.11 | 2.82 / 2.56 |
| D2 | 400 | 0 | 0.12 | 0 / 0 | 9 (100% [70%-100%]) | 0 (0% [0%-6%]) | 7186 | 6468 | 5378 | 0.47 | 1.11 | 2.81 / 2.49 |
| D2 | 1600 | 0 | 0.82 | 2 / 1 | 9 (100% [70%-100%]) | 2 (3% [1%-11%]) | 7237 | 6433 | 5445 | 0.47 | 1.12 | 2.84 / 2.50 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D2 | 25 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 6/9 (67%) / 0.78 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
| D2 | 400 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 7/9 (78%) / 0.67 | 8/9 (89%) / 0.33 | 9/9 (100%) / 0.00 |
| D2 | 1600 | 9/9 (100%) / 0.00 | 7/9 (78%) / 4.44 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 8/9 (89%) / 0.56 | 4/9 (44%) / 1.22 | 8/9 (89%) / 0.33 | 9/9 (100%) / 0.00 |
