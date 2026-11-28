# D3 vs D3: paired comparison

A = D3 (run 20261127-163700-D3-dev, anthropic/claude-haiku-5.5); B = D3 (run 20261127-165440-D3-dev, anthropic/claude-haiku-5.5).

Decisions pair on (case, size, repeat). Fixed: A wrong, B correct; broken: the reverse. McNemar p is the exact two-sided test on fixed vs broken; it treats every pair as independent, but one case's repeats and sizes are not, so p is too small (most of all in the "all" row). Judge differences by the cost interval. Cost difference is B - A (negative: B is cheaper), with a bootstrap 95% interval over cases (10000 resamples, seed 0). Pairs with an error on either side are left out of the counts and the costs. "all" pools sizes; the same cases appear at every size, so it is not a larger independent sample.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `fb265c3f28113bc1cf6ff83705f45230f2bdb81583b9812508ed0289902747fc`; decisions without a partner: 0

| size | pairs | errors | fixed | broken | McNemar p | mean cost A | mean cost B | B - A [95% CI] |
|---|---|---|---|---|---|---|---|---|
| 25 | 72 | 0 | 7 | 7 | 1.000 | 0.12 | 0.29 | 0.17 [-0.11, 0.53] |
| 400 | 72 | 0 | 7 | 4 | 0.549 | 0.21 | 0.40 | 0.19 [-0.08, 0.56] |
| 1600 | 72 | 0 | 7 | 3 | 0.344 | 0.28 | 0.28 | 0.00 [-0.21, 0.25] |
| all | 216 | 0 | 21 | 14 | 0.311 | 0.20 | 0.32 | 0.12 [-0.10, 0.36] |
