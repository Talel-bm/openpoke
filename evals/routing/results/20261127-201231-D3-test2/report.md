# Routing eval 

Status: unknown. Model: ?. Commit: ?. Decisions: 944. Spend: $0.0000.

**433 decisions ended in an error.** They count in the outcome rates and are left out of mean cost, the two ask rates, tokens, calls and latency.

Outcomes: a dispatch or create wins over a reply, and a reply asks when it contains "?"; costs are in evals/routing/costs.py. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 240 | 140 (58% [52%-64%]) | 22 (9% [6%-13%]) | 51 (21% [17%-27%]) | 6 (2% [1%-5%]) | 0 (0% [0%-2%]) | 4 (2% [1%-4%]) | 9 (4% [2%-7%]) | 0 (0% [0%-2%]) | 8 (3% [2%-6%]) | 0 (0% [0%-2%]) |
| D3 | 100 | 240 | 140 (58% [52%-64%]) | 24 (10% [7%-14%]) | 48 (20% [15%-26%]) | 7 (3% [1%-6%]) | 0 (0% [0%-2%]) | 6 (2% [1%-5%]) | 10 (4% [2%-7%]) | 0 (0% [0%-2%]) | 5 (2% [1%-5%]) | 0 (0% [0%-2%]) |
| D3 | 400 | 240 | 21 (9% [6%-13%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 3 (1% [0%-4%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 216 (90% [86%-93%]) |
| D3 | 1600 | 224 | 7 (3% [2%-6%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 0 (0% [0%-2%]) | 217 (97% [94%-98%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 0 | 0.63 | 3 / 5 | 51 (85% [74%-92%]) | 6 (3% [2%-7%]) | 7646 | 7058 | 5690 | 0.48 | 1.08 | 2.86 / 2.53 |
| D3 | 100 | 0 | 0.57 | 1 / 4 | 48 (80% [68%-88%]) | 7 (4% [2%-8%]) | 7728 | 6869 | 5908 | 0.47 | 1.12 | 2.92 / 2.66 |
| D3 | 400 | 216 | 0.38 | 0 / 0 | - | 0 (0% [0%-14%]) | 6662 | 6662 | 5252 | 0.04 | 1.00 | 2.26 / 2.18 |
| D3 | 1600 | 217 | 0.00 | 0 / 0 | - | 0 (0% [0%-35%]) | 6883 | 6883 | 4502 | 0.02 | 1.00 | 2.53 / 2.30 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D3 | 25 | 27/30 (90%) / 0.30 | 27/30 (90%) / 0.10 | 27/30 (90%) / 1.00 | 29/30 (97%) / 0.10 | 22/30 (73%) / 2.83 | 25/30 (83%) / 0.50 | 26/30 (87%) / 0.20 | 30/30 (100%) / 0.00 |
| D3 | 100 | 27/30 (90%) / 0.30 | 27/30 (90%) / 0.10 | 27/30 (90%) / 1.00 | 27/30 (90%) / 1.00 | 24/30 (80%) / 1.37 | 24/30 (80%) / 0.60 | 26/30 (87%) / 0.20 | 30/30 (100%) / 0.00 |
| D3 | 400 | 21/30 (70%) / 0.38 | 0/30 (0%) / - | 0/30 (0%) / - | 0/30 (0%) / - | 0/30 (0%) / - | 0/30 (0%) / - | 0/30 (0%) / - | 0/30 (0%) / - |
| D3 | 1600 | 0/30 (0%) / - | 0/30 (0%) / - | 0/30 (0%) / - | 0/30 (0%) / - | 0/30 (0%) / - | 0/30 (0%) / - | 0/30 (0%) / - | 7/14 (50%) / 0.00 |
