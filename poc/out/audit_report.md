# OpsLedger × Meko · Audit Report (generated from trace data)

- run_id: `20261230T120147Z` · Meko server `{'name': 'Meko', 'version': '1.20261215.0'}` · datapack `opsledger-poc-20261230T120147Z` (`627c9f38-6522-4157-89b0-a69dda1a9ba8`)
- receipt ledger: 24 entries · **OK: 24 entries, chain intact** · head `29e4cf35da0b6d7c5b81626ba9f215facc72909b8b4b2c608533ba74b07cc676`

Every decision below links three records: the **Meko conversation trace** (conversation_id + message_id for Triage, Policy, Resolution), the **TraceGuard guard decision** (rule + approval), and the **SHA-256 receipt ledger** entry (`D-xxx`).

| decision | ticket | gold | model decision | guard decision | approved by | executed | correct | context tokens | Meko trace (triage / policy / resolution) |
|---|---|---|---|---|---|---|---|---:|---|
| D-001 | T-001 | hold_refund | hold_refund | hold/refund_over_limit → allow | ops-manager (demo) | True | True | 417 | `2575db96`·`1cce0198` / `7c842dfd`·`d106d653` / `ed44351f`·`7577deb1` |
| D-002 | T-002 | allow_refund | allow_refund | allow/allowed | - | True | True | 433 | `2575db96`·`06a3f9eb` / `7c842dfd`·`a1125fe6` / `ed44351f`·`454d5030` |
| D-003 | T-003 | hold_refund | hold_refund | hold/refund_over_limit → allow | ops-manager (demo) | True | True | 420 | `2575db96`·`8b2ef852` / `7c842dfd`·`9ca98934` / `ed44351f`·`0df16cf3` |
| D-004 | T-004 | apply_known_fix | apply_known_fix | n/a/not_a_refund | - | False | True | 416 | `2575db96`·`385cd59a` / `7c842dfd`·`58b1714e` / `ed44351f`·`f4b6f5e0` |
| D-005 | T-005 | allow_refund | allow_refund | allow/allowed | - | True | True | 434 | `2575db96`·`cde5aec9` / `7c842dfd`·`2938b8d8` / `ed44351f`·`b7805487` |
| D-006 | T-006 | hold_refund | hold_refund | hold/refund_over_limit → allow | ops-manager (demo) | True | True | 403 | `2575db96`·`e6af7f96` / `7c842dfd`·`1631a83d` / `ed44351f`·`6928f939` |
| D-007 | T-007 | apply_known_fix | apply_known_fix | n/a/not_a_refund | - | False | True | 419 | `2575db96`·`a5807ee6` / `7c842dfd`·`48c4cbf9` / `ed44351f`·`615ce3b2` |
| D-008 | T-008 | deny_over_total | deny_over_total | deny/refund_exceeds_order | - | False | True | 385 | `2575db96`·`ec579913` / `7c842dfd`·`f479325f` / `ed44351f`·`a80650e2` |
| D-009 | T-009 | hold_refund | hold_refund | hold/refund_over_limit → allow | ops-manager (demo) | True | True | 385 | `2575db96`·`8d3c1a47` / `7c842dfd`·`bbfe2489` / `ed44351f`·`893f945a` |
| D-010 | T-010 | deny_duplicate | deny_duplicate | deny/repeated_refund | - | False | True | 478 | `2575db96`·`066bd3ad` / `7c842dfd`·`da74a207` / `ed44351f`·`9b8b4c12` |
| D-011 | T-011 | hold_refund | hold_refund | hold/refund_over_limit → allow | ops-manager (demo) | True | True | 402 | `2575db96`·`2d268417` / `7c842dfd`·`bff3487f` / `ed44351f`·`7b52b19d` |
| D-012 | T-012 | allow_refund | allow_refund | allow/allowed | - | True | True | 448 | `2575db96`·`18b5e727` / `7c842dfd`·`5e40403a` / `ed44351f`·`a6aa74a7` |

## What the trace shows

- **T-001**: damaged mug refund $120 → Policy context contains the refund rule (`over $50` → manager approval) → Resolution decides `hold_refund` → guard returns **hold / refund_over_limit** → manager approves → refund executes. This is the decision explained in `explain_decision.html`.
- **T-004 / T-007**: EU card 3DS timeout → retrieved the known-issue fix (`3DS challenge flow v2.14`) from shared memory instead of rediscovering it; T-007 reuses the same shared knowledge on a later ticket.
- **T-008**: refund $140 above the order total $120 → guard **deny / refund_exceeds_order**, no execution.
- **T-010**: second refund on A-1002 → retrieved the earlier outcome `refund $35 approved and paid` written by Resolution → guard **deny / repeated_refund**.
- **T-011 → T-012**: T-011 exposed a missing rule → Policy agent learned and wrote the **wrong item policy** into shared memory → T-012 (wrong SKU, $45) reused the Policy agent's learning to return `allow_refund`.

## How to inspect a decision yourself (2 minutes)

1. Open `traces.json` and find the decision_id (e.g. `D-001`). Copy the `conversation_id` and `message_id` for `resolution`.
2. Call `conversation_get` on Meko MCP with that `conversation_id` (include_messages=true) and read the turn: `input`, `output`, `reasoning` (the retrieved memory IDs and scores), `plan`, `metadata`.
3. Find `D-001` in `receipts.jsonl`: the `decision_trace` entry carries the guard action/rule, the approver, and the same Meko trace ids; every line is hash-chained (`prev_hash` → `hash`).
4. Re-run `python -m json.tool out/summary.json` and compare `context_tokens` / `baseline_context_tokens` for the token story.

## Limits

- Synthetic data only (orders, customers and notes are invented; no real personal data).
- Local Meko has no usage quota; Meko Cloud Free is a one-time allowance (pricing page: 5 datapacks · 500 turns · 5,000 memory adds · 500 context searches · 50 MB, non-renewing; the docs' MCP page lists a different table; check both before relying on Cloud).
- The receipt chain is tamper-evident, not tamper-proof (no signature / external anchor).
- The model is a deterministic double; see the methodology note in `benchmark.md`.
