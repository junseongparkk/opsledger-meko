# OpsLedger × Meko · Do More With Fewer Tokens: results table

- run_id: `20261230T120147Z` · Meko server: `{'name': 'Meko', 'version': '1.20261215.0'}`
- datapack: `opsledger-poc-20261230T120147Z` (`627c9f38-6522-4157-89b0-a69dda1a9ba8`)
- ledger: 24 entries · OK: 24 entries, chain intact · head `29e4cf35da0b6d7c…`

## Same task, same inputs: baseline (no Meko) vs Meko

| metric | Baseline (no Meko, full context stuffed) | Meko (context_search top-5 + shared memory) | change |
|---|---:|---:|---:|
| runs (tasks) | 12 | 12 | - |
| total context tokens | 35,399 | 5,040 | **−85.8%** |
| tokens per task | 2,949.9 | 420.0 | −85.8% |
| avg latency per task (ms) | 0.26 | 96.52 | - |
| cost at $3.0/1M input tokens (USD) | 0.106197 | 0.01512 | - |
| quality score (correct decisions / tasks) | 12/12 = 1.0 | 12/12 = 1.0 | equal: **True** |

## Per-ticket detail

| decision | ticket | baseline tokens | Meko tokens | reduction | baseline ok | Meko ok | Meko guard decision | reused other agent's memory |
|---|---|---:|---:|---:|---|---|---|---|
| D-001 | T-001 | 2,677 | 417 | 84.4% | True | True | hold/refund_over_limit | False |
| D-002 | T-002 | 2,719 | 433 | 84.1% | True | True | allow/allowed | True |
| D-003 | T-003 | 2,758 | 420 | 84.8% | True | True | hold/refund_over_limit | False |
| D-004 | T-004 | 2,792 | 416 | 85.1% | True | True | n/a/not_a_refund | True |
| D-005 | T-005 | 2,872 | 434 | 84.9% | True | True | allow/allowed | False |
| D-006 | T-006 | 2,914 | 403 | 86.2% | True | True | hold/refund_over_limit | True |
| D-007 | T-007 | 2,945 | 419 | 85.8% | True | True | n/a/not_a_refund | True |
| D-008 | T-008 | 3,010 | 385 | 87.2% | True | True | deny/refund_exceeds_order | True |
| D-009 | T-009 | 3,076 | 385 | 87.5% | True | True | hold/refund_over_limit | True |
| D-010 | T-010 | 3,139 | 478 | 84.8% | True | True | deny/repeated_refund | True |
| D-011 | T-011 | 3,178 | 402 | 87.4% | True | True | hold/refund_over_limit | True |
| D-012 | T-012 | 3,319 | 448 | 86.5% | True | True | allow/allowed | True |

## Methodology note

- **Task**: 12 synthetic support tickets resolved by three agents sharing one memory: Triage (classify), Policy (refund/known-issue rule), Resolution (decide + guarded refund execution).
- **Baseline (no Meko)**: every agent step receives the full memory dump (all seed notes + every prior outcome and learned rule concatenated). No retrieval.
- **Meko run**: every agent step calls `context_search(query, limit=5)` on one Meko datapack and receives only the top-5 memory snippets; outcomes and newly learned rules are written back with `memory_add` by the agent that learned them (Resolution / Policy) and are retrievable by the others. Triage queries with the ticket text; Policy and Resolution add the policy vocabulary of the ticket (query rewriting by the agent, no hidden data).
- **Tokens**: deterministic provider-free estimate (`estimate_tokens`, one token per word/number/punctuation mark, same function style as TraceGuard's replay model) over system prompt + context text + ticket text for each agent step; summed per task (3 steps). Not a provider tokenizer.
- **Latency**: wall-clock time spent assembling/retrieving the context per task (baseline: building the full dump; Meko: three `context_search` calls including MCP round trips). Model inference is a deterministic double and is excluded.
- **Cost**: tokens × price assumption ($3 per 1M input tokens, the figure on Meko's own landing illustration). Not a bill.
- **Quality score**: a decision is correct when the deterministic model double returns the ticket's gold decision. The double answers only if the supplied context contains the required fact group (e.g. the refund threshold, the 3DS fix, the wrong-item rule), otherwise it escalates. Guard consistency is checked separately for every refund ticket.
- **Model**: this is a deterministic model double, not an LLM. To measure with a real model, swap the `decide_with_context` call for an OpenAI-compatible/Ollama call and record the provider's usage numbers; the rest of the harness is unchanged.

- Reuse events (a step retrieved a memory written by another agent): 9 / 12 decisions.
- Learning written during the run: ['D-011:written']
