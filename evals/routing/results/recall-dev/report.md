# Recall of D2's agent view and search (dev split)

Each column counts the cases where every gold agent is in that list: the view (HOT_SET_SIZE 3 + VIEW_K 8) or the first 10 search results. Cases whose gold is only a new agent are skipped. Intervals are Wilson 95%, wide at these sample sizes. No model calls.

What this does and doesn't measure:

- Filler agents share no words with the target agents by construction, so the ranking only has to separate targets from each other. These rates are an upper bound, and flat rates across sizes say little about how recall falls as the roster grows. It is a check that the view and search work, not evidence that they scale.
- Fillers' last activity is spread over the whole period, so with fillers in the roster the hot set is mostly fillers; a target is in it only when the case's history made it active just before the message.
- The search query is the case message, a stand-in for the query the model would write. A message with no searchable words ("Yep, send it.") can only be reached through the hot set.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `fb265c3f28113bc1cf6ff83705f45230f2bdb81583b9812508ed0289902747fc`

| size | cases | in view | in search results |
|---|---|---|---|
| 25 | 21 | 21 (100% [85%-100%]) | 19 (90% [71%-97%]) |
| 100 | 21 | 21 (100% [85%-100%]) | 18 (86% [65%-95%]) |
| 400 | 21 | 21 (100% [85%-100%]) | 18 (86% [65%-95%]) |
| 1600 | 21 | 21 (100% [85%-100%]) | 18 (86% [65%-95%]) |

## By group (in view | in search results)

| group | 25 | 100 | 400 | 1600 |
|---|---|---|---|---|
| A | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 |
| B | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 |
| C | 3/3 \| 1/3 | 3/3 \| 0/3 | 3/3 \| 0/3 | 3/3 \| 0/3 |
| D | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 |
| F | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 |
| G | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 |
| H | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 | 3/3 \| 3/3 |

## Misses

- 25 agents: view -; search C01, C02
- 100 agents: view -; search C01, C02, C03
- 400 agents: view -; search C01, C02, C03
- 1600 agents: view -; search C01, C02, C03
