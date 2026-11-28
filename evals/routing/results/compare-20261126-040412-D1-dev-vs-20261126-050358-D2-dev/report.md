# D2 vs D1: paired comparison

A = D1 (run 20261126-040412-D1-dev, anthropic/claude-haiku-5.5); B = D2 (run 20261126-050358-D2-dev, anthropic/claude-haiku-5.5).

Decisions pair on (case, size, repeat). Fixed: A wrong, B correct; broken: the reverse. McNemar p is the exact two-sided test on fixed vs broken; it treats every pair as independent, but one case's repeats and sizes are not, so p is too small (most of all in the "all" row). Judge differences by the cost interval. Cost difference is B - A (negative: B is cheaper), with a bootstrap 95% interval over cases (10000 resamples, seed 0). Pairs with an error on either side are left out of the counts and the costs. "all" pools sizes; the same cases appear at every size, so it is not a larger independent sample.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `fb265c3f28113bc1cf6ff83705f45230f2bdb81583b9812508ed0289902747fc`; decisions without a partner: 72

| size | pairs | errors | fixed | broken | McNemar p | mean cost A | mean cost B | B - A [95% CI] |
|---|---|---|---|---|---|---|---|---|
| 25 | 72 | 0 | 3 | 0 | 0.250 | 0.49 | 0.10 | -0.39 [-1.25, 0.08] |
| 400 | 72 | 0 | 8 | 1 | 0.039 | 0.83 | 0.12 | -0.71 [-1.81, 0.03] |
| all | 144 | 0 | 11 | 1 | 0.006 | 0.66 | 0.11 | -0.55 [-1.53, 0.03] |
