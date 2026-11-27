# D2 vs D1: paired comparison

A = D1 (run 20261127-185835-D1-test2, anthropic/claude-haiku-5.5); B = D2 (run 20261127-174306-D2-test2, anthropic/claude-haiku-5.5).

Decisions pair on (case, size, repeat). Fixed: A wrong, B correct; broken: the reverse. McNemar p is the exact two-sided test on fixed vs broken; it treats every pair as independent, but one case's repeats and sizes are not, so p is too small (most of all in the "all" row). Judge differences by the cost interval. Cost difference is B - A (negative: B is cheaper), with a bootstrap 95% interval over cases (10000 resamples, seed 0). Pairs with an error on either side are left out of the counts and the costs. "all" pools sizes; the same cases appear at every size, so it is not a larger independent sample.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `d5036958842a29b35d30336614ac165156f5df3b83748e08be7cdde2c7137aa0`; decisions without a partner: 240

| size | pairs | errors | fixed | broken | McNemar p | mean cost A | mean cost B | B - A [95% CI] |
|---|---|---|---|---|---|---|---|---|
| 25 | 240 | 0 | 19 | 7 | 0.029 | 1.56 | 1.19 | -0.37 [-0.78, -0.05] |
| 100 | 240 | 0 | 24 | 7 | 0.003 | 1.71 | 1.27 | -0.43 [-0.81, -0.12] |
| 400 | 240 | 0 | 21 | 13 | 0.229 | 1.61 | 1.41 | -0.20 [-0.54, 0.09] |
| all | 720 | 0 | 64 | 27 | 0.000 | 1.62 | 1.29 | -0.33 [-0.63, -0.09] |
