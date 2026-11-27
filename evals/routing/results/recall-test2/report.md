# Recall of D2's agent view and search, and D3's routing hints (test2 split)

Each column counts the cases where every gold agent is in that list: the view (HOT_SET_SIZE 3 + VIEW_K 8) or the first 10 search results. Cases whose gold is only a new agent are skipped. The hints column counts the cases where D3's routing hints name exactly the gold agents (ROUTE_MIN_SCORE 0.5, AMBIGUITY_MARGIN 0.15): one likely owner for a route, all of them for an ask. Intervals are Wilson 95%, wide at these sample sizes. No model calls.

What this does and doesn't measure:

- Filler agents share no words with the target agents by construction, so the ranking only has to separate targets from each other. These rates are an upper bound, and flat rates across sizes say little about how recall falls as the roster grows. It is a check that the view and search work, not evidence that they scale.
- Fillers' last activity is spread over the whole period, so with fillers in the roster the hot set is mostly fillers; a target is in it only when the case's history made it active just before the message.
- The search query is the case message, a stand-in for the query the model would write. A message with no searchable words ("Yep, send it.") can only be reached through the hot set.

world sha256 `4312b9d424e441e70a630262fac6f8c1eb295752df16bb1ccb0a1d16053ec2b4`, cases sha256 `d5036958842a29b35d30336614ac165156f5df3b83748e08be7cdde2c7137aa0`

| size | cases | in view | in search results | hints exact |
|---|---|---|---|---|
| 25 | 70 | 68 (97% [90%-99%]) | 58 (83% [72%-90%]) | 22 (31% [22%-43%]) |
| 100 | 70 | 68 (97% [90%-99%]) | 55 (79% [68%-87%]) | 22 (31% [22%-43%]) |
| 400 | 70 | 67 (96% [88%-99%]) | 54 (77% [66%-85%]) | 22 (31% [22%-43%]) |
| 1600 | 70 | 64 (91% [83%-96%]) | 54 (77% [66%-85%]) | 22 (31% [22%-43%]) |

## By group (in view | in search results | hints exact)

| group | 25 | 100 | 400 | 1600 |
|---|---|---|---|---|
| A | 10/10 \| 10/10 \| 3/10 | 10/10 \| 10/10 \| 3/10 | 10/10 \| 10/10 \| 3/10 | 10/10 \| 10/10 \| 3/10 |
| B | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 | 10/10 \| 10/10 \| 5/10 |
| C | 10/10 \| 4/10 \| 7/10 | 10/10 \| 2/10 \| 7/10 | 10/10 \| 1/10 \| 7/10 | 7/10 \| 1/10 \| 7/10 |
| D | 10/10 \| 9/10 \| 0/10 | 10/10 \| 9/10 \| 0/10 | 9/10 \| 9/10 \| 0/10 | 9/10 \| 9/10 \| 0/10 |
| F | 8/10 \| 8/10 \| 3/10 | 8/10 \| 8/10 \| 3/10 | 8/10 \| 8/10 \| 3/10 | 8/10 \| 8/10 \| 3/10 |
| G | 10/10 \| 10/10 \| 4/10 | 10/10 \| 10/10 \| 4/10 | 10/10 \| 10/10 \| 4/10 | 10/10 \| 10/10 \| 4/10 |
| H | 10/10 \| 7/10 \| 0/10 | 10/10 \| 6/10 \| 0/10 | 10/10 \| 6/10 \| 0/10 | 10/10 \| 6/10 \| 0/10 |

## Misses

- 25 agents: view T2F05, T2F09; search T2C02, T2C05, T2C06, T2C07, T2C09, T2C10, T2D04, T2F05, T2F09, T2H01, T2H03, T2H04; hints T2A03, T2A04, T2A06, T2A07, T2A08, T2A09, T2A10, T2B02, T2B03, T2B06, T2B07, T2B10, T2C01, T2C03, T2C06, T2D01, T2D02, T2D03, T2D04, T2D05, T2D06, T2D07, T2D08, T2D09, T2D10, T2F01, T2F02, T2F05, T2F06, T2F07, T2F08, T2F10, T2G01, T2G02, T2G03, T2G05, T2G06, T2G08, T2H01, T2H02, T2H03, T2H04, T2H05, T2H06, T2H07, T2H08, T2H09, T2H10
- 100 agents: view T2F05, T2F09; search T2C01, T2C02, T2C05, T2C06, T2C07, T2C08, T2C09, T2C10, T2D04, T2F05, T2F09, T2H01, T2H03, T2H04, T2H06; hints T2A03, T2A04, T2A06, T2A07, T2A08, T2A09, T2A10, T2B02, T2B03, T2B06, T2B07, T2B10, T2C01, T2C03, T2C06, T2D01, T2D02, T2D03, T2D04, T2D05, T2D06, T2D07, T2D08, T2D09, T2D10, T2F01, T2F02, T2F05, T2F06, T2F07, T2F08, T2F10, T2G01, T2G02, T2G03, T2G05, T2G06, T2G08, T2H01, T2H02, T2H03, T2H04, T2H05, T2H06, T2H07, T2H08, T2H09, T2H10
- 400 agents: view T2D04, T2F05, T2F09; search T2C01, T2C02, T2C03, T2C05, T2C06, T2C07, T2C08, T2C09, T2C10, T2D04, T2F05, T2F09, T2H01, T2H03, T2H04, T2H06; hints T2A03, T2A04, T2A06, T2A07, T2A08, T2A09, T2A10, T2B02, T2B03, T2B06, T2B07, T2B10, T2C01, T2C03, T2C06, T2D01, T2D02, T2D03, T2D04, T2D05, T2D06, T2D07, T2D08, T2D09, T2D10, T2F01, T2F02, T2F05, T2F06, T2F07, T2F08, T2F10, T2G01, T2G02, T2G03, T2G05, T2G06, T2G08, T2H01, T2H02, T2H03, T2H04, T2H05, T2H06, T2H07, T2H08, T2H09, T2H10
- 1600 agents: view T2C05, T2C09, T2C10, T2D04, T2F05, T2F09; search T2C01, T2C02, T2C03, T2C05, T2C06, T2C07, T2C08, T2C09, T2C10, T2D04, T2F05, T2F09, T2H01, T2H03, T2H04, T2H06; hints T2A03, T2A04, T2A06, T2A07, T2A08, T2A09, T2A10, T2B02, T2B03, T2B06, T2B07, T2B10, T2C01, T2C03, T2C06, T2D01, T2D02, T2D03, T2D04, T2D05, T2D06, T2D07, T2D08, T2D09, T2D10, T2F01, T2F02, T2F05, T2F06, T2F07, T2F08, T2F10, T2G01, T2G02, T2G03, T2G05, T2G06, T2G08, T2H01, T2H02, T2H03, T2H04, T2H05, T2H06, T2H07, T2H08, T2H09, T2H10
