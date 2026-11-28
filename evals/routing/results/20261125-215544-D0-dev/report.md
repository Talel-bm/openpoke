# Routing eval 20261125-215544-D0-dev

Status: complete. Model: anthropic/claude-haiku-5.5. Commit: fec2cebb3a1f. Decisions: 96. Spend: $0.0706.

Outcomes follow SPEC 9.4 (a dispatch or create wins over a reply; a reply asking contains "?"); costs follow SPEC 5.1. Wrong reuse counts wrong_reuse and false_reuse, split by the case's irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not independent, so the intervals are too narrow.

## Outcomes: count (rate [95% interval])

| design | size | n | correct_route | correct_create | correct_ask | unnecessary_ask | false_create | missed | guess_on_ambiguous | wrong_reuse | false_reuse | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D0 | 25 | 48 | 24 (50% [36%-64%]) | 6 (12% [6%-25%]) | 4 (8% [3%-20%]) | 2 (4% [1%-14%]) | 5 (10% [5%-22%]) | 2 (4% [1%-14%]) | 2 (4% [1%-14%]) | 3 (6% [2%-17%]) | 0 (0% [0%-7%]) | 0 (0% [0%-7%]) |
| D0 | 400 | 48 | 25 (52% [38%-66%]) | 4 (8% [3%-20%]) | 4 (8% [3%-20%]) | 2 (4% [1%-14%]) | 5 (10% [5%-22%]) | 2 (4% [1%-14%]) | 2 (4% [1%-14%]) | 2 (4% [1%-14%]) | 2 (4% [1%-14%]) | 0 (0% [0%-7%]) |

## Cost and usage

| design | size | errors | mean cost | wrong reuse irrev. / rev. | ask rate (ambiguous golds) | unnecessary asks (other golds) | prompt tokens | per call | cached | $ per 1,000 | calls per decision | latency mean / median (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D0 | 25 | 0 | 1.73 | 2 / 1 | 4 (67% [30%-90%]) | 2 (5% [1%-16%]) | 5102 | 5102 | 4142 | 0.38 | 1.00 | 2.60 / 2.52 |
| D0 | 400 | 0 | 1.83 | 2 / 2 | 4 (67% [30%-90%]) | 2 (5% [1%-16%]) | 12337 | 12337 | 4230 | 1.10 | 1.00 | 2.73 / 2.70 |

## By case group: correct (rate) / mean cost

| design | size | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| D0 | 25 | 2/6 (33%) / 1.83 | 6/6 (100%) / 0.00 | 2/6 (33%) / 3.67 | 6/6 (100%) / 0.00 | 6/6 (100%) / 0.00 | 6/6 (100%) / 0.00 | 2/6 (33%) / 7.33 | 4/6 (67%) / 1.00 |
| D0 | 400 | 3/6 (50%) / 1.00 | 6/6 (100%) / 0.00 | 2/6 (33%) / 3.67 | 6/6 (100%) / 0.00 | 4/6 (67%) / 1.67 | 6/6 (100%) / 0.00 | 2/6 (33%) / 7.33 | 4/6 (67%) / 1.00 |
