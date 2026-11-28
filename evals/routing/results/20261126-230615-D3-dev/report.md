# Routing eval 20261126-230615-D3-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: 1be92c01bb58. Decisions: 216. Spend: $0.1010.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 72 | 52 (72% [61%-81%]) | 6 (8% [4%-17%]) | 9 (12% [7%-22%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 3 (4% [1%-12%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) |
| D3 | 400 | 72 | 48 (67% [55%-76%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 6 (8% [4%-17%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |
| D3 | 1600 | 72 | 47 (65% [54%-75%]) | 9 (12% [7%-22%]) | 9 (12% [7%-22%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 5 (7% [3%-15%]) | 0 (0% [0%-5%]) | 1 (1% [0%-7%]) | 0 (0% [0%-5%]) | 0 (0% [0%-5%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 0.21 | 0 / 1 | 9 (100% [70%-100%]) | 1 (2% [0%-8%]) | 7677 | 7087 | 5686 | 0.48 | 1.08 | 2.78 / 2.41 |
| D3 | 400 | 0 | 0.25 | 0 / 0 | 9 (100% [70%-100%]) | 0 (0% [0%-6%]) | 7676 | 6908 | 5832 | 0.46 | 1.11 | 2.78 / 2.38 |
| D3 | 1600 | 0 | 0.50 | 1 / 0 | 9 (100% [70%-100%]) | 1 (2% [0%-8%]) | 7543 | 6874 | 5759 | 0.46 | 1.10 | 2.85 / 2.62 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 6/9 (67%) / 1.00 | 7/9 (78%) / 0.67 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
| D3 | 400 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 3/9 (33%) / 2.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 |
| D3 | 1600 | 9/9 (100%) / 0.00 | 8/9 (89%) / 2.22 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 9/9 (100%) / 0.00 | 4/9 (44%) / 1.44 | 8/9 (89%) / 0.33 | 9/9 (100%) / 0.00 |
