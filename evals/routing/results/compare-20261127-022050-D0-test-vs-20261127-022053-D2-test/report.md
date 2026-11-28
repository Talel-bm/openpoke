# D2 vs D0: paired comparison

A = D0 (run 20261127-022050-D0-test, anthropic/claude-haiku-5.5); B = D2 (run 20261127-022053-D2-test, anthropic/claude-haiku-5.5).

Decisions pair on (case, size, repeat). Fixed: A wrong, B correct; broken: the reverse. McNemar p is the exact two-sided test on fixed vs broken; it treats every pair as independent, but one case's repeats and sizes are not, so p is too small (most of all in the "all" row). Judge differences by the cost interval. Cost difference is B - A (negative: B is cheaper), with a bootstrap 95% interval over cases (10000 resamples, seed 0). Pairs with an error on either side are left out of the counts and the costs. "all" pools sizes; the same cases appear at every size, so it is not a larger independent sample.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `fb265c3f28113bc1cf6ff83705f45230f2bdb81583b9812508ed0289902747fc`; decisions without a partner: 0

| size | pairs | errors | fixed | broken | McNemar p | mean cost A | mean cost B | B - A [95% CI] |
|---|---|---|---|---|---|---|---|---|
| 25 | 237 | 0 | 43 | 11 | 0.000 | 1.56 | 1.12 | -0.44 [-1.16, 0.16] |
| 100 | 237 | 0 | 41 | 12 | 0.000 | 1.37 | 1.05 | -0.32 [-1.02, 0.45] |
| 400 | 237 | 0 | 37 | 13 | 0.001 | 1.60 | 1.17 | -0.43 [-1.22, 0.27] |
| 1600 | 237 | 0 | 39 | 11 | 0.000 | 1.72 | 1.51 | -0.21 [-0.84, 0.46] |
| all | 948 | 0 | 160 | 47 | 0.000 | 1.56 | 1.21 | -0.35 [-0.97, 0.18] |
