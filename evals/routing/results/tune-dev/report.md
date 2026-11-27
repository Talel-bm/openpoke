# D3 threshold curve (dev split)

One D3 dev run per point. Mean cost is per decision (costs.py), errors left out, pooled over sizes, with a 95% bootstrap interval that resamples whole cases (24 cases, so the intervals are wide; the rule uses the paired interval against the placeholder, not these). Rule, fixed before the runs: lowest pooled mean cost among points with no irreversible wrong reuse; if the paired interval of its difference to the placeholder (0.5, 0.15) includes 0, keep the placeholder.

Chosen: ROUTE_MIN_SCORE 0.5, AMBIGUITY_MARGIN 0.15 (the best point's paired difference to the placeholder includes 0).

| min score | margin | decisions | errors | mean cost [95%] | 25 agents | 400 agents | 1600 agents | irrev. wrong reuse | gate refusals | replies without ? | run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.5 | 0.15 | 216 | 0 | 0.28 [0.08, 0.51] | 0.17 | 0.29 | 0.39 | 0 | AMBIGUOUS 1 | 10 | 20261126-212410-D3-dev |
| 0.5 | 0.3 | 216 | 0 | 0.44 [0.17, 0.76] | 0.33 | 0.43 | 0.54 | 0 | AMBIGUOUS 9 | 17 | 20261126-214105-D3-dev |
| 0.5 | 0.4 | 216 | 0 | 0.49 [0.14, 0.91] | 0.42 | 0.54 | 0.51 | 0 | AMBIGUOUS 18 | 27 | 20261126-215810-D3-dev |
| 0.6 | 0.15 | 216 | 0 | 0.28 [0.08, 0.53] | 0.12 | 0.32 | 0.39 | 0 | - | 9 | 20261126-221510-D3-dev |
| 0.6 | 0.3 | 216 | 0 | 0.40 [0.13, 0.74] | 0.25 | 0.49 | 0.47 | 0 | AMBIGUOUS 10 | 19 | 20261126-223159-D3-dev |
| 0.9 | 0.15 | 216 | 0 | 0.36 [0.08, 0.69] | 0.04 | 0.78 | 0.25 | 2 | - | 9 | 20261126-224856-D3-dev |
| 1.0 | 0.15 | 216 | 0 | 0.32 [0.07, 0.62] | 0.21 | 0.25 | 0.50 | 1 | - | 13 | 20261126-230615-D3-dev |
