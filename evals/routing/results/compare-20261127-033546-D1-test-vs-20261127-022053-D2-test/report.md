# D2 vs D1: paired comparison

A = D1 (run 20261127-033546-D1-test, anthropic/claude-haiku-5.5); B = D2 (run 20261127-022053-D2-test, anthropic/claude-haiku-5.5).

Decisions pair on (case, size, repeat). Fixed: A wrong, B correct; broken: the reverse. McNemar p is the exact two-sided test on fixed vs broken; it treats every pair as independent, but one case's repeats and sizes are not, so p is too small (most of all in the "all" row). Judge differences by the cost interval. Cost difference is B - A (negative: B is cheaper), with a bootstrap 95% interval over cases (10000 resamples, seed 0). Pairs with an error on either side are left out of the counts and the costs. "all" pools sizes; the same cases appear at every size, so it is not a larger independent sample.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `fb265c3f28113bc1cf6ff83705f45230f2bdb81583b9812508ed0289902747fc`; decisions without a partner: 237

| size | pairs | errors | fixed | broken | McNemar p | mean cost A | mean cost B | B - A [95% CI] |
|---|---|---|---|---|---|---|---|---|
| 25 | 237 | 0 | 15 | 7 | 0.134 | 1.27 | 1.12 | -0.16 [-0.41, 0.05] |
| 100 | 237 | 0 | 16 | 8 | 0.152 | 1.12 | 1.05 | -0.08 [-0.57, 0.57] |
| 400 | 237 | 0 | 19 | 12 | 0.281 | 1.30 | 1.17 | -0.14 [-0.60, 0.30] |
| all | 711 | 0 | 50 | 27 | 0.012 | 1.23 | 1.11 | -0.12 [-0.47, 0.24] |
