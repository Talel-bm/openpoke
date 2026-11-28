# Execution agent prompt tokens (offline)

One synthetic agent, seed 0; each request = an email search, a draft and a reply.
Tokens: tiktoken cl100k_base (approximates Claude's tokenizer). Limit: AGENT_HISTORY_LIMIT=10; 0 = whole history (upstream).
Older requests still cost one line each, so the limited prompt keeps growing, more slowly.

| requests | prompt tokens, whole history | prompt tokens, limit | change | log KB, full | log KB, cut as upstream |
|---:|---:|---:|---:|---:|---:|
| 10 | 4,850 | 4,850 | +0% | 41 | 17 |
| 25 | 10,941 | 5,999 | -45% | 104 | 41 |
| 50 | 21,128 | 7,930 | -62% | 208 | 83 |
| 100 | 41,507 | 11,759 | -72% | 416 | 165 |
| 200 | 82,212 | 19,388 | -76% | 831 | 331 |
