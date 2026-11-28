# D3 vs D0: paired comparison

A = D0 (run 20261127-045840-D0-test, openai/gpt-6-luna); B = D3 (run 20261127-052040-D3-test, openai/gpt-6-luna).

Decisions pair on (case, size, repeat). Fixed: A wrong, B correct; broken: the reverse. McNemar p is the exact two-sided test on fixed vs broken; it treats every pair as independent, but one case's repeats and sizes are not, so p is too small (most of all in the "all" row). Judge differences by the cost interval. Cost difference is B - A (negative: B is cheaper), with a bootstrap 95% interval over cases (10000 resamples, seed 0). Pairs with an error on either side are left out of the counts and the costs. "all" pools sizes; the same cases appear at every size, so it is not a larger independent sample.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `fb265c3f28113bc1cf6ff83705f45230f2bdb81583b9812508ed0289902747fc`; decisions without a partner: 0

| size | pairs | errors | fixed | broken | McNemar p | mean cost A | mean cost B | B - A [95% CI] |
|---|---|---|---|---|---|---|---|---|
| 400 | 237 | 7 | 56 | 20 | 0.000 | 2.62 | 1.00 | -1.62 [-2.49, -0.87] |
| all | 237 | 7 | 56 | 20 | 0.000 | 2.62 | 1.00 | -1.62 [-2.49, -0.87] |
