# Routing eval 20261126-040412-D1-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: b56c462372db. Decisions: 144. Spend: $0.3271.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 | 25 | 72 | 51 (71% [59%-80%]) | 9 (12% [7%-22%]) | 6 (8% [4%-17%]) | 2 (3% [1%-10%]) | 0 (0% [0%-5%]) | 1 (1% [0%-7%]) | 3 (4% [1%-12%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D1 | 400 | 72 | 47 (65% [54%-75%]) | 9 (12% [7%-22%]) | 6 (8% [4%-17%]) | 4 (6% [2%-13%]) | 0 (0% [0%-5%]) | 2 (3% [1%-10%]) | 3 (4% [1%-12%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 | 25 | 0 | 0.49 | 0 / 0 | 6 (67% [35%-88%]) | 2 (3% [1%-11%]) | 7786 | 7786 | 4235 | 0.64 | 1.00 | 2.63 / 2.45 |
| D1 | 400 | 0 | 0.83 | 1 / 0 | 6 (67% [35%-88%]) | 4 (6% [2%-15%]) | 40276 | 40276 | 4295 | 3.91 | 1.00 | 3.04 / 2.91 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D1 | 25 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 6/9 (67%) / 3.33 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 6/9 (67%) / 0.56 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
| D1 | 400 | 9/9 (100%) / 0.00 | 6/9 (67%) / 2.44 | 5/9 (56%) / 3.44 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 6/9 (67%) / 0.78 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
