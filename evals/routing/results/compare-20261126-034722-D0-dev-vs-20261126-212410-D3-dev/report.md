# D3 vs D0: paired comparison

A = D0 (run 20261126-034722-D0-dev, anthropic/claude-haiku-5.5); B = D3 (run 20261126-212410-D3-dev, anthropic/claude-haiku-5.5).

Decisions pair on (case, size, repeat). Fixed: A wrong, B correct; broken: the reverse. McNemar p is the exact two-sided test on fixed vs broken; it treats every pair as independent, but one case's repeats and sizes are not, so p is too small (most of all in the "all" row). Judge differences by the cost interval. Cost difference is B - A (negative: B is cheaper), with a bootstrap 95% interval over cases (10000 resamples, seed 0). Pairs with an error on either side are left out of the counts and the costs. "all" pools sizes; the same cases appear at every size, so it is not a larger independent sample.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `fb265c3f28113bc1cf6ff83705f45230f2bdb81583b9812508ed0289902747fc`; decisions without a partner: 0

| size | pairs | errors | fixed | broken | McNemar p | mean cost A | mean cost B | B - A [95% CI] |
|---|---|---|---|---|---|---|---|---|
| 25 | 72 | 0 | 16 | 8 | 0.152 | 0.86 | 0.17 | -0.69 [-1.71, 0.04] |
| 400 | 72 | 0 | 14 | 9 | 0.405 | 0.76 | 0.29 | -0.47 [-1.50, 0.25] |
| 1600 | 72 | 0 | 18 | 14 | 0.597 | 0.93 | 0.39 | -0.54 [-1.61, 0.28] |
| all | 216 | 0 | 48 | 31 | 0.071 | 0.85 | 0.28 | -0.57 [-1.58, 0.16] |
