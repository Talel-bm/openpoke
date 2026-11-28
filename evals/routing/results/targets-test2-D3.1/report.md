# Pre-registered targets (test2 split)

Model anthropic/claude-haiku-5.5. Runs: D0 20261127-174300-D0-test2, D2 20261127-174306-D2-test2, D3 20261127-210558-D3-test2.

| target | rule | values | status |
|---|---|---|---|
| T1 | D3 irreversible reuse errors = 0, every size | 25: 3; 100: 2; 400: 3; 1600: 2 | not met |
| T2 | D3 ask rate on ambiguous cases >= 80%, every size | 25: 0.850; 100: 0.833; 400: 0.783; 1600: 0.783 | not met |
| T3 | D3 unnecessary-ask rate <= 5%, every size | 25: 0.039; 100: 0.039; 400: 0.033; 1600: 0.033 | met |
| T4 | D3 mean cost below D0, pooled, interval below 0 | cost_diff: -1.136; cost_diff_ci95: [-1.68, -0.65]; pairs: 960 | met |
| T5 | D3 mean cost below D2, pooled, interval below 0 | cost_diff: -0.643; cost_diff_ci95: [-1.14, -0.28]; pairs: 960 | met |
| T6 D2 | D2 prompt tokens per call within 10% from 25 to 1,600 agents | 25: 6594.393; 1600: 6382.160; drift: -0.032 | met |
| T6 D3 | D3 prompt tokens per call within 10% from 25 to 1,600 agents | 25: 7072.920; 1600: 6862.978; drift: -0.030 | met |
