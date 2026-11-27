# Routing eval 20261126-212410-D3-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: 1be92c01bb58. Decisions: 216. Spend: $0.0994.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 72 | 46 (64% [52%-74%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 2 (3% [1%-10%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 400 | 72 | 43 (60% [48%-70%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 5 (7% [3%-15%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 1600 | 72 | 40 (56% [44%-66%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 7 (10% [5%-19%]) | 0 (0% [0%-5%]) | 7 (10% [5%-19%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 0.17 | 0 / 0 | 9 (100% [70%-100%]) | 6 (10% [4%-19%]) | 7802 | 7111 | 5686 | 0.49 | 1.10 | 2.73 / 2.34 |
| D3 | 400 | 0 | 0.29 | 0 / 0 | 9 (100% [70%-100%]) | 6 (10% [4%-19%]) | 7590 | 6918 | 5759 | 0.45 | 1.10 | 2.56 / 2.28 |
| D3 | 1600 | 0 | 0.39 | 0 / 0 | 9 (100% [70%-100%]) | 7 (11% [5%-21%]) | 7672 | 6905 | 5832 | 0.44 | 1.11 | 2.52 / 2.24 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 9/9 (100%) / 0.00 | 3/9 (33%) / 0.89 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 8/9 (89%) / 0.11 | 8/9 (89%) / 0.33 | 9/9 (100%) / 0.00 |
| D3 | 400 | 9/9 (100%) / 0.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 5/9 (56%) / 1.33 | 8/9 (89%) / 0.33 | 9/9 (100%) / 0.00 |
| D3 | 1600 | 9/9 (100%) / 0.00 | 3/9 (33%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 3/9 (33%) / 1.78 | 7/9 (78%) / 0.67 | 9/9 (100%) / 0.00 |
