# Routing eval 20261126-214105-D3-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: 1be92c01bb58. Decisions: 216. Spend: $0.0999.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 72 | 42 (58% [47%-69%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 400 | 72 | 40 (56% [44%-66%]) | 8 (11% [6%-20%]) | 9 (12% [7%-22%]) | 8 (11% [6%-20%]) | 0 (0% [0%-5%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 1600 | 72 | 37 (51% [40%-63%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 11 (15% [9%-25%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 0.33 | 0 / 0 | 9 (100% [70%-100%]) | 6 (10% [4%-19%]) | 7694 | 7102 | 5614 | 0.48 | 1.08 | 2.82 / 2.29 |
| D3 | 400 | 0 | 0.43 | 0 / 1 | 9 (100% [70%-100%]) | 8 (13% [7%-23%]) | 7693 | 6924 | 5832 | 0.46 | 1.11 | 2.58 / 2.27 |
| D3 | 1600 | 0 | 0.54 | 0 / 0 | 9 (100% [70%-100%]) | 6 (10% [4%-19%]) | 7682 | 6914 | 5832 | 0.45 | 1.11 | 2.58 / 2.30 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 9/9 (100%) / 0.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 5/9 (56%) / 1.33 | 7/9 (78%) / 0.67 | 9/9 (100%) / 0.00 |
| D3 | 400 | 9/9 (100%) / 0.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 8/9 (89%) / 0.11 | 2/9 (22%) / 2.33 | 8/9 (89%) / 0.33 | 9/9 (100%) / 0.00 |
| D3 | 1600 | 9/9 (100%) / 0.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 1/9 (11%) / 2.67 | 6/9 (67%) / 1.00 | 9/9 (100%) / 0.00 |
