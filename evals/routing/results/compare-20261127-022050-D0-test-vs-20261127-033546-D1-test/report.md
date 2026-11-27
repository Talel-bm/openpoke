# D1 vs D0: paired comparison

A = D0 (run 20261127-022050-D0-test, anthropic/claude-haiku-5.5); B = D1 (run 20261127-033546-D1-test, anthropic/claude-haiku-5.5).

Decisions pair on (case, size, repeat). Fixed: A wrong, B correct; broken: the reverse. McNemar p is the exact two-sided test on fixed vs broken; it treats every pair as independent, but one case's repeats and sizes are not, so p is too small (most of all in the "all" row). Judge differences by the cost interval. Cost difference is B - A (negative: B is cheaper), with a bootstrap 95% interval over cases (10000 resamples, seed 0). Pairs with an error on either side are left out of the counts and the costs. "all" pools sizes; the same cases appear at every size, so it is not a larger independent sample.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `fb265c3f28113bc1cf6ff83705f45230f2bdb81583b9812508ed0289902747fc`; decisions without a partner: 237

| size | pairs | errors | fixed | broken | McNemar p | mean cost A | mean cost B | B - A [95% CI] |
|---|---|---|---|---|---|---|---|---|
| 25 | 237 | 0 | 43 | 19 | 0.003 | 1.56 | 1.27 | -0.28 [-1.00, 0.30] |
| 100 | 237 | 0 | 39 | 18 | 0.008 | 1.37 | 1.12 | -0.25 [-0.81, 0.24] |
| 400 | 237 | 0 | 41 | 24 | 0.046 | 1.60 | 1.30 | -0.30 [-1.07, 0.36] |
| all | 711 | 0 | 123 | 61 | 0.000 | 1.51 | 1.23 | -0.28 [-0.92, 0.26] |
