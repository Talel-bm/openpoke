# D3 vs D2: paired comparison

A = D2 (run 20261127-174306-D2-test2, anthropic/claude-haiku-5.5); B = D3 (run 20261127-185934-D3-test2, anthropic/claude-haiku-5.5).

Decisions pair on (case, size, repeat). Fixed: A wrong, B correct; broken: the reverse. McNemar p is the exact two-sided test on fixed vs broken; it treats every pair as independent, but one case's repeats and sizes are not, so p is too small (most of all in the "all" row). Judge differences by the cost interval. Cost difference is B - A (negative: B is cheaper), with a bootstrap 95% interval over cases (10000 resamples, seed 0). Pairs with an error on either side are left out of the counts and the costs. "all" pools sizes; the same cases appear at every size, so it is not a larger independent sample.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `d5036958842a29b35d30336614ac165156f5df3b83748e08be7cdde2c7137aa0`; decisions without a partner: 0

| size | pairs | errors | fixed | broken | McNemar p | mean cost A | mean cost B | B - A [95% CI] |
|---|---|---|---|---|---|---|---|---|
| 25 | 240 | 0 | 26 | 23 | 0.775 | 1.19 | 0.69 | -0.50 [-1.02, -0.08] |
| 100 | 240 | 0 | 24 | 18 | 0.441 | 1.27 | 0.68 | -0.60 [-1.13, -0.17] |
| 400 | 240 | 0 | 33 | 19 | 0.070 | 1.41 | 0.61 | -0.80 [-1.41, -0.30] |
| 1600 | 240 | 0 | 30 | 22 | 0.332 | 1.36 | 0.79 | -0.57 [-1.23, -0.07] |
| all | 960 | 0 | 113 | 82 | 0.031 | 1.31 | 0.69 | -0.62 [-1.12, -0.23] |
