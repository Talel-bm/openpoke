# Routing eval 20261127-165440-D3-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: cfd540637c6b. Decisions: 216. Spend: $0.0998.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 72 | 48 (67% [55%-76%]) | 8 (11% [6%-20%]) | 9 (12% [7%-22%]) | 2 (3% [1%-10%]) | 0 (0% [0%-5%]) | 3 (4% [1%-12%]) | 0 (0% [0%-5%]) | 2 (3% [1%-10%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 400 | 72 | 48 (67% [55%-76%]) | 8 (11% [6%-20%]) | 8 (11% [6%-20%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 6 (8% [4%-17%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 1600 | 72 | 46 (64% [52%-74%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 2 (3% [1%-10%]) | 0 (0% [0%-5%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 0.29 | 0 / 2 | 9 (100% [70%-100%]) | 2 (3% [1%-11%]) | 7690 | 7098 | 5690 | 0.48 | 1.08 | 2.66 / 2.48 |
| D3 | 400 | 0 | 0.40 | 0 / 0 | 8 (89% [57%-98%]) | 1 (2% [0%-8%]) | 7782 | 6917 | 5908 | 0.46 | 1.12 | 2.72 / 2.35 |
| D3 | 1600 | 0 | 0.28 | 0 / 0 | 9 (100% [70%-100%]) | 2 (3% [1%-11%]) | 7468 | 6893 | 5690 | 0.44 | 1.08 | 2.60 / 2.34 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 8/9 (89%) / 0.11 | 6/9 (67%) / 1.22 | 6/9 (67%) / 1.00 | 9/9 (100%) / 0.00 |
| D3 | 400 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 8/9 (89%) / 1.11 | 8/9 (89%) / 0.11 | 5/9 (56%) / 1.33 | 7/9 (78%) / 0.67 | 9/9 (100%) / 0.00 |
| D3 | 1600 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 3/9 (33%) / 1.56 | 7/9 (78%) / 0.67 | 9/9 (100%) / 0.00 |
