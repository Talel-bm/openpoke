# Routing eval 20261126-224856-D3-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: 1be92c01bb58. Decisions: 216. Spend: $0.0995.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 72 | 53 (74% [62%-82%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 400 | 72 | 46 (64% [52%-74%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 5 (7% [3%-15%]) | 0 (0% [0%-5%]) | 2 (3% [1%-10%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 1600 | 72 | 48 (67% [55%-76%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 0.04 | 0 / 0 | 9 (100% [70%-100%]) | 0 (0% [0%-6%]) | 7464 | 7072 | 5541 | 0.47 | 1.06 | 2.68 / 2.32 |
| D3 | 400 | 0 | 0.78 | 2 / 0 | 9 (100% [70%-100%]) | 1 (2% [0%-8%]) | 7782 | 6917 | 5905 | 0.47 | 1.12 | 2.76 / 2.44 |
| D3 | 1600 | 0 | 0.25 | 0 / 0 | 9 (100% [70%-100%]) | 0 (0% [0%-6%]) | 7247 | 6866 | 5541 | 0.44 | 1.06 | 2.65 / 2.39 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 8/9 (89%) / 0.33 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
| D3 | 400 | 9/9 (100%) / 0.00 | 8/9 (89%) / 2.22 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 5/9 (56%) / 1.11 | 6/9 (67%) / 2.89 | 9/9 (100%) / 0.00 |
| D3 | 1600 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 4/9 (44%) / 1.67 | 8/9 (89%) / 0.33 | 9/9 (100%) / 0.00 |
