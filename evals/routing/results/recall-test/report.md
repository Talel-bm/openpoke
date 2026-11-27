# Recall of D2's agent view and search, and D3's routing hints (test split)

Each column counts the cases where every gold agent is in that list: the view (HOT_SET_SIZE 3 + VIEW_K 8) or the first 10 search results. Cases whose gold is only a new agent are skipped. The hints column counts the cases where D3's routing hints name exactly the gold agents (ROUTE_MIN_SCORE 0.5, AMBIGUITY_MARGIN 0.15): one likely owner for a route, all of them for an ask. Intervals are Wilson 95%, wide at these sample sizes. No model calls.

What this does and doesn't measure:

- Filler agents share no words with the target agents by construction, so the ranking only has to separate targets from each other. These rates are an upper bound, and flat rates across sizes say little about how recall falls as the roster grows. It is a check that the view and search work, not evidence that they scale.
- Fillers' last activity is spread over the whole period, so with fillers in the roster the hot set is mostly fillers; a target is in it only when the case's history made it active just before the message.
- The search query is the case message, a stand-in for the query the model would write. A message with no searchable words ("Yep, send it.") can only be reached through the hot set.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `fb265c3f28113bc1cf6ff83705f45230f2bdb81583b9812508ed0289902747fc`

| size | cases | in view | in search results | hints exact |
|---|---|---|---|---|
| 25 | 70 | 67 (96% [88%-99%]) | 55 (79% [68%-87%]) | 29 (41% [31%-53%]) |
| 100 | 70 | 67 (96% [88%-99%]) | 52 (74% [63%-83%]) | 29 (41% [31%-53%]) |
| 400 | 70 | 65 (93% [84%-97%]) | 51 (73% [61%-82%]) | 29 (41% [31%-53%]) |
| 1600 | 70 | 62 (89% [79%-94%]) | 51 (73% [61%-82%]) | 29 (41% [31%-53%]) |

## By group (in view | in search results | hints exact)

| group | 25 | 100 | 400 | 1600 |
|---|---|---|---|---|
| A | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 |
| B | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 |
| C | 10/10 \| 2/10 \| 9/10 | 10/10 \| 1/10 \| 9/10 | 10/10 \| 0/10 \| 9/10 | 7/10 \| 0/10 \| 9/10 |
| D | 10/10 \| 9/10 \| 0/10 | 10/10 \| 8/10 \| 0/10 | 8/10 \| 8/10 \| 0/10 | 8/10 \| 8/10 \| 0/10 |
| F | 7/10 \| 7/10 \| 5/10 | 7/10 \| 7/10 \| 5/10 | 7/10 \| 7/10 \| 5/10 | 7/10 \| 7/10 \| 5/10 |
| G | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 |
| H | 10/10 \| 7/10 \| 0/10 | 10/10 \| 6/10 \| 0/10 | 10/10 \| 6/10 \| 0/10 | 10/10 \| 6/10 \| 0/10 |

## Misses

- 25 agents: view TF05, TF08, TF09; search TC01, TC02, TC05, TC06, TC07, TC08, TC09, TC10, TD03, TF05, TF08, TF09, TH03, TH04, TH05; hints TA04, TA05, TA08, TA09, TA10, TB01, TB02, TB04, TB05, TB08, TC10, TD01, TD02, TD03, TD04, TD05, TD06, TD07, TD08, TD09, TD10, TF01, TF05, TF06, TF09, TF10, TG02, TG03, TG05, TG07, TG09, TH01, TH02, TH03, TH04, TH05, TH06, TH07, TH08, TH09, TH10
- 100 agents: view TF05, TF08, TF09; search TC01, TC02, TC04, TC05, TC06, TC07, TC08, TC09, TC10, TD03, TD05, TF05, TF08, TF09, TH03, TH04, TH05, TH08; hints TA04, TA05, TA08, TA09, TA10, TB01, TB02, TB04, TB05, TB08, TC10, TD01, TD02, TD03, TD04, TD05, TD06, TD07, TD08, TD09, TD10, TF01, TF05, TF06, TF09, TF10, TG02, TG03, TG05, TG07, TG09, TH01, TH02, TH03, TH04, TH05, TH06, TH07, TH08, TH09, TH10
- 400 agents: view TD03, TD05, TF05, TF08, TF09; search TC01, TC02, TC03, TC04, TC05, TC06, TC07, TC08, TC09, TC10, TD03, TD05, TF05, TF08, TF09, TH03, TH04, TH05, TH08; hints TA04, TA05, TA08, TA09, TA10, TB01, TB02, TB04, TB05, TB08, TC10, TD01, TD02, TD03, TD04, TD05, TD06, TD07, TD08, TD09, TD10, TF01, TF05, TF06, TF09, TF10, TG02, TG03, TG05, TG07, TG09, TH01, TH02, TH03, TH04, TH05, TH06, TH07, TH08, TH09, TH10
- 1600 agents: view TC04, TC09, TC10, TD03, TD05, TF05, TF08, TF09; search TC01, TC02, TC03, TC04, TC05, TC06, TC07, TC08, TC09, TC10, TD03, TD05, TF05, TF08, TF09, TH03, TH04, TH05, TH08; hints TA04, TA05, TA08, TA09, TA10, TB01, TB02, TB04, TB05, TB08, TC10, TD01, TD02, TD03, TD04, TD05, TD06, TD07, TD08, TD09, TD10, TF01, TF05, TF06, TF09, TF10, TG02, TG03, TG05, TG07, TG09, TH01, TH02, TH03, TH04, TH05, TH06, TH07, TH08, TH09, TH10
