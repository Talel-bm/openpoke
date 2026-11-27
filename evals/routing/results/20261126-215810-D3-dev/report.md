# Routing eval 20261126-215810-D3-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: 1be92c01bb58. Decisions: 216. Spend: $0.0995.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 72 | 40 (56% [44%-66%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 7 (10% [5%-19%]) | 0 (0% [0%-5%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 400 | 72 | 37 (51% [40%-63%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 11 (15% [9%-25%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 1600 | 72 | 37 (51% [40%-63%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 7 (10% [5%-19%]) | 0 (0% [0%-5%]) | 10 (14% [8%-24%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 0.42 | 0 / 1 | 9 (100% [70%-100%]) | 7 (11% [5%-21%]) | 7696 | 7104 | 5686 | 0.47 | 1.08 | 2.66 / 2.29 |
| D3 | 400 | 0 | 0.54 | 0 / 0 | 9 (100% [70%-100%]) | 6 (10% [4%-19%]) | 7792 | 6926 | 5905 | 0.46 | 1.12 | 2.62 / 2.35 |
| D3 | 1600 | 0 | 0.51 | 0 / 0 | 9 (100% [70%-100%]) | 7 (11% [5%-21%]) | 7581 | 6909 | 5759 | 0.45 | 1.10 | 2.60 / 2.31 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 6/9 (67%) / 1.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 4/9 (44%) / 1.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
| D3 | 400 | 6/9 (67%) / 1.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 1/9 (11%) / 2.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
| D3 | 1600 | 6/9 (67%) / 1.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 1/9 (11%) / 2.44 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
