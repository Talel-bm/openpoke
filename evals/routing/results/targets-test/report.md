# Pre-registered targets (test split)

Model anthropic/claude-haiku-5.5. Runs: D0 20261127-022050-D0-test, D2 20261127-022053-D2-test, D3 20261127-033617-D3-test.

| target | rule | values | status |
|---|---|---|---|
| T1 | D3 irreversible reuse errors = 0, every size | 25: 0; 100: 0; 400: 0; 1600: 0 | met |
| T2 | D3 ask rate on ambiguous cases >= 80%, every size | 25: 0.817; 100: 0.800; 400: 0.750; 1600: 0.733 | not met |
| T3 | D3 unnecessary-ask rate <= 5%, every size | 25: 0.107; 100: 0.102; 400: 0.119; 1600: 0.119 | not met |
| T4 | D3 mean cost below D0, pooled, interval below 0 | cost_diff: -0.964; cost_diff_ci95: [-1.68, -0.37]; pairs: 948 | met |
| T5 | D3 mean cost below D2, pooled, interval below 0 | cost_diff: -0.614; cost_diff_ci95: [-1.21, -0.17]; pairs: 948 | met |
| T6 D2 | D2 prompt tokens per call within 10% from 25 to 1,600 agents | 25: 6528.245; 1600: 6357.678; drift: -0.026 | met |
| T6 D3 | D3 prompt tokens per call within 10% from 25 to 1,600 agents | 25: 7047.405; 1600: 6829.884; drift: -0.031 | met |
