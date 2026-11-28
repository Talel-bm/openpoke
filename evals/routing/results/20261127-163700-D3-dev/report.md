# Routing eval 20261127-163700-D3-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: cfd540637c6b. Decisions: 216. Spend: $0.1017.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 72 | 47 (65% [54%-75%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 400 | 72 | 44 (61% [50%-72%]) | 8 (11% [6%-20%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 0 (0% [0%-5%]) | 2 (3% [1%-10%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 1600 | 72 | 43 (60% [48%-70%]) | 8 (11% [6%-20%]) | 9 (12% [7%-22%]) | 8 (11% [6%-20%]) | 0 (0% [0%-5%]) | 4 (6% [2%-13%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 0.12 | 0 / 0 | 9 (100% [70%-100%]) | 6 (10% [4%-19%]) | 7925 | 7132 | 5763 | 0.50 | 1.11 | 2.72 / 2.23 |
| D3 | 400 | 0 | 0.21 | 0 / 0 | 9 (100% [70%-100%]) | 9 (14% [8%-25%]) | 7795 | 6929 | 5908 | 0.46 | 1.12 | 2.57 / 2.27 |
| D3 | 1600 | 0 | 0.28 | 0 / 0 | 9 (100% [70%-100%]) | 8 (13% [7%-23%]) | 7685 | 6917 | 5836 | 0.46 | 1.11 | 2.63 / 2.26 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 9/9 (100%) / 0.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 8/9 (89%) / 0.33 | 9/9 (100%) / 0.00 |
| D3 | 400 | 9/9 (100%) / 0.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 8/9 (89%) / 0.11 | 5/9 (56%) / 0.89 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
| D3 | 1600 | 9/9 (100%) / 0.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 8/9 (89%) / 0.33 | 4/9 (44%) / 1.22 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
