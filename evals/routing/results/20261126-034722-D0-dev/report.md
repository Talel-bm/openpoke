# Routing eval 20261126-034722-D0-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: b56c462372db. Decisions: 216. Spend: $0.3525.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D0 | 25 | 72 | 43 (60% [48%-70%]) | 7 (10% [5%-19%]) | 6 (8% [4%-17%]) | 3 (4% [1%-12%]) | 7 (10% [5%-19%]) | 0 (0% [0%-5%]) | 3 (4% [1%-12%]) | 1 (1% [0%-7%]) | 2 (3% [1%-10%]) | 0 (0% [0%-5%]) |
| D0 | 400 | 72 | 41 (57% [45%-68%]) | 9 (12% [7%-22%]) | 6 (8% [4%-17%]) | 4 (6% [2%-13%]) | 8 (11% [6%-20%]) | 0 (0% [0%-5%]) | 3 (4% [1%-12%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D0 | 1600 | 72 | 42 (58% [47%-69%]) | 6 (8% [4%-17%]) | 6 (8% [4%-17%]) | 3 (4% [1%-12%]) | 8 (11% [6%-20%]) | 1 (1% [0%-7%]) | 3 (4% [1%-12%]) | 0 (0% [0%-5%]) | 3 (4% [1%-12%]) | 0 (0% [0%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D0 | 25 | 0 | 0.86 | 0 / 3 | 6 (67% [35%-88%]) | 3 (5% [2%-13%]) | 5102 | 5102 | 4171 | 0.37 | 1.00 | 2.57 / 2.48 |
| D0 | 400 | 0 | 0.76 | 0 / 1 | 6 (67% [35%-88%]) | 4 (6% [2%-15%]) | 12337 | 12337 | 4230 | 1.10 | 1.00 | 2.82 / 2.66 |
| D0 | 1600 | 0 | 0.93 | 0 / 3 | 6 (67% [35%-88%]) | 3 (5% [2%-13%]) | 35636 | 35636 | 4230 | 3.43 | 1.00 | 2.95 / 2.73 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D0 | 25 | 4/9 (44%) / 1.44 | 9/9 (100%) / 0.00 | 3/9 (33%) / 3.67 | 9/9 (100%) / 0.00 | 7/9 (78%) / 1.11 | 9/9 (100%) / 0.00 | 6/9 (67%) / 0.67 | 9/9 (100%) / 0.00 |
| D0 | 400 | 3/9 (33%) / 1.67 | 8/9 (89%) / 0.11 | 3/9 (33%) / 3.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 6/9 (67%) / 0.67 | 9/9 (100%) / 0.00 |
| D0 | 1600 | 4/9 (44%) / 1.11 | 9/9 (100%) / 0.00 | 3/9 (33%) / 3.67 | 9/9 (100%) / 0.00 | 6/9 (67%) / 1.67 | 9/9 (100%) / 0.00 | 5/9 (56%) / 1.00 | 9/9 (100%) / 0.00 |
