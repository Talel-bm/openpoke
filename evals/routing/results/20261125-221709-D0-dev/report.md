# Routing eval 20261125-221709-D0-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: fec2cebb3a1f. Decisions: 96. Spend: $0.0704.

Outcomes follow SPEC 9.4 (a dispatch or create wins over a reply; a reply asking contains "?"); costs follow SPEC 5.1. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D0 | 25 | 48 | 28 (58% [44%-71%]) | 4 (8% [3%-20%]) | 4 (8% [3%-20%]) | 2 (4% [1%-14%]) | 5 (10% [5%-22%]) | 0 (0% [0%-7%]) | 2 (4% [1%-14%]) | 1 (2% [0%-11%]) | 2 (4% [1%-14%]) | 0 (0% [0%-7%]) |
| D0 | 400 | 48 | 29 (60% [46%-73%]) | 6 (12% [6%-25%]) | 5 (10% [5%-22%]) | 3 (6% [2%-17%]) | 4 (8% [3%-20%]) | 0 (0% [0%-7%]) | 1 (2% [0%-11%]) | 0 (0% [0%-7%]) | 0 (0% [0%-7%]) | 0 (0% [0%-7%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D0 | 25 | 0 | 0.98 | 0 / 3 | 4 (67% [30%-90%]) | 2 (5% [1%-16%]) | 5216 | 5110 | 4318 | 0.37 | 1.02 | 2.69 / 2.54 |
| D0 | 400 | 0 | 0.44 | 0 / 0 | 5 (83% [44%-97%]) | 3 (7% [2%-19%]) | 12337 | 12337 | 4230 | 1.10 | 1.00 | 3.01 / 2.79 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D0 | 25 | 2/6 (33%) / 1.83 | 6/6 (100%) / 0.00 | 2/6 (33%) / 3.67 | 6/6 (100%) / 0.00 | 4/6 (67%) / 1.67 | 6/6 (100%) / 0.00 | 4/6 (67%) / 0.67 | 6/6 (100%) / 0.00 |
| D0 | 400 | 4/6 (67%) / 0.67 | 5/6 (83%) / 0.17 | 3/6 (50%) / 2.00 | 6/6 (100%) / 0.00 | 6/6 (100%) / 0.00 | 6/6 (100%) / 0.00 | 4/6 (67%) / 0.67 | 6/6 (100%) / 0.00 |
