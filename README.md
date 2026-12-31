# OpsLedger × Meko

**ContextCon: Remember Everything ($10,000) submission · Theme 07 Show Your Work (Best auditability)**

An agent support desk of three agents (Triage, Policy, Resolution) that shares one Meko datapack. Meko's shared memory and decision traces record **what the agent knew**. A deterministic refund guard and a SHA-256 receipt ledger record **what it was allowed to do**. One `decision_id` joins both chains for each of the 12 decisions, so a reader who has never seen the system can explain any decision from its trace in under two minutes.

| | |
|---|---|
| Measured run | `20261230T120147Z` (2026-12-30, KST) |
| Live demo | https://junseongparkk.github.io/opsledger-meko/ (static page generated from the measured run) |
| Meko | open-source local install, 1.20261215.0 (Apache-2.0, no account) |
| Datapack | `opsledger-poc-20261230T120147Z` (`627c9f38-6522-4157-89b0-a69dda1a9ba8`) |
| Tickets | 12 synthetic support tickets, 3 agents, 36 decision-trace turns |
| Headline result | **35,399 → 5,040 context tokens (-85.8%)**, quality **12/12 = 12/12** |
| Shared memory | **9 / 12 decisions** reused a memory another agent wrote during the run |
| Audit chain | 24 hash-chained receipts, `verify()` → `OK: 24 entries, chain intact` |
| Tests | 17 / 17 unit tests OK (standard library only, no server needed) |
| Package | `README.md` (this file, at the repository root) + `submission_pack/` (deck PDF, demo script) + `docs/` (static demo page, GitHub Pages) + `poc/` (code and measured outputs) |

---

## 1. The problem (Theme 07: Show Your Work)

The Theme 07 brief names one question: *can a judge who has never seen the system explain one decision from its trace within two minutes?* Plain logs answer a different question.

1. **What happened, not why.** Logs list events. They do not show the reason, the retrieved context, or the memory that changed the decision.
2. **The thread breaks between agents.** A decision that crosses Triage, Policy and Resolution has no single join key.
3. **Solved twice.** When a customer asks a second refund on the same order, nothing carries the earlier outcome to the next agent.
4. **Policy can be crossed.** A helpful agent can refund more than the order total, or pay the same order twice, unless a deterministic guard stops it.

## 2. The solution in one line

> Every decision is **3 Meko traces + 1 deterministic guard decision + 1 receipt ledger entry**, joined by `decision_id`. The two-minute walkthrough (`poc/out/explain_decision.html`) and the audit report (`poc/out/audit_report.md`) are generated from that trace data, not typed by hand.

## 3. How OpsLedger × Meko works

A run resolves 12 synthetic support tickets in order (T-001 to T-012) with three agents that share one Meko datapack.

1. **Seed.** A fresh datapack is created and 51 synthetic notes are written with `memory_add`: 6 signal memories (refund policy, a known 3DS timeout fix, late delivery, duplicate charge, support hours, returns address) and 45 noise notes. Nothing is deleted; noise is what makes retrieval a real choice.
2. **Triage.** For each ticket, Triage calls `context_search(query = ticket text, limit = 5)` and classifies the ticket (`refund` or `known_issue`).
3. **Policy.** Policy rewrites the query with the policy vocabulary of the issue type (for example `refund policy manager approval threshold`) and retrieves the governing rule. If no rule exists (ticket T-011, a wrong SKU), Policy decides a standing rule is needed and writes it with `memory_add`.
4. **Resolution.** Resolution receives only the top-5 retrieved snippets, decides (`decide_with_context`), and then hands any refund to the deterministic RefundGuard.
5. **RefundGuard.** Deny-first rules: `refund_exceeds_order` (deny), `repeated_refund` (deny), `refund_over_limit` (hold above $50 and issue an approval id), then `approval_approved` / `approval_declined`, else `allowed`. A held refund is approved by a person (`ops-manager (demo)`) and then resumed.
6. **Remember.** Resolution writes the outcome with `memory_add` (`Outcome T-001: A-1001 refund $120 approved and paid.`), so a later ticket can retrieve it. Policy's learned rule is retrievable by the other agents too.
7. **Receipt.** Each turn is written as a Meko conversation message (input, output, reasoning, plan, metadata with `decision_id`, `hit_ids`, `hit_scores`, `hit_agents`). Each decision is appended to the SHA-256 receipt ledger together with its token measurement, then the ledger is verified.

The same run also executes a **baseline** without Meko: the same 12 tickets in the same order, where every agent step receives the full memory dump (seed notes + every prior outcome + learned rules). Baseline and Meko are compared on the same inputs.

## 4. Architecture

```
                        OpsLedger (3 agents, one Meko datapack)
 12 synthetic           Triage  -->  Policy  -->  Resolution
 tickets T-001..T-012       |            |              |
                            v            v              v
   context_search(query, limit=5)   [Meko datapack opsledger-poc-20261230T120147Z]
                            ^            ^              ^
   memory_add(outcome, learned rule)  |              |
                        memory: 51 seed (6 signal + 45 noise) + 12 outcomes + 1 learned rule = 64
                        conversations: seed + triage + policy + resolution, 36 turns
                        decision traces: input, output, reasoning, plan, metadata{decision_id, hit_ids, hit_scores}
                        datapack_metrics: 36 searches, 64 memories, 1 day
                            |
                            v
                 deterministic model double (decide_with_context)
                 answers only if the retrieved context holds the required fact group
                            |
                            v
                 RefundGuard: allow / hold (> $50, approval id) / deny (over total, repeated refund)
                            |
                            v
                 SHA-256 receipt ledger (receipts.jsonl, append + fsync)
                            |
                            v
                 benchmark.md/.json · audit_report.md · explain_decision.html · traces.json · summary.json
```

## 5. What Meko provides (and how it is used)

| Meko feature | How this project uses it |
|---|---|
| Datapack (shared workspace) | One datapack per run holds all three agents' knowledge; created with `datapack_create`, measured with `datapack_metrics` |
| Memory | 51 seed notes, 12 outcome memories written by Resolution, 1 learned rule written by Policy; written with `memory_add`, searched with `context_search` (limit 5) |
| Conversations and decision traces | A seed conversation plus one per agent; every turn is recorded with `conversation_add_message` (input, output, reasoning, plan, metadata) and can be read back with `conversation_get(include_messages=true)` |
| Cross-agent retrieval | Agent namespaces are separate (`opsledger:triage`, `opsledger:policy`, `opsledger:resolution`) and all share the datapack; a step can retrieve another agent's memory (9 of 12 decisions did) |
| Local embeddings and reranking | MiniLM-L6 embeddings and an ms-marco MiniLM-L-6 reranker, ONNX on device; MCP JSON-RPC at `127.0.0.1:7777/mcp`; 40 MCP tools exposed |
| Track token usage | Cloud-only; not present in the local tool list. Token counts in this run are measured by the harness (`estimate_tokens`) and recorded per decision in the receipt ledger |

## 6. The 12 decisions (measured run)

| decision | ticket | gold = model decision | guard decision | approval | executed | correct | Meko tokens | baseline tokens |
|---|---|---|---|---|---:|---|---|---:|---:|
| D-001 | T-001 | hold_refund | hold / refund_over_limit → allow | apl_53687f88ba · ops-manager (demo) | yes | yes | 417 | 2,677 |
| D-002 | T-002 | allow_refund | allow / allowed | - | yes | yes | 433 | 2,719 |
| D-003 | T-003 | hold_refund | hold / refund_over_limit → allow | ops-manager (demo) | yes | yes | 420 | 2,758 |
| D-004 | T-004 | apply_known_fix | n/a / not_a_refund | - | no | yes | 416 | 2,792 |
| D-005 | T-005 | allow_refund | allow / allowed | - | yes | yes | 434 | 2,872 |
| D-006 | T-006 | hold_refund | hold / refund_over_limit → allow | ops-manager (demo) | yes | yes | 403 | 2,914 |
| D-007 | T-007 | apply_known_fix | n/a / not_a_refund | - | no | yes | 419 | 2,945 |
| D-008 | T-008 | deny_over_total | deny / refund_exceeds_order | - | no | yes | 385 | 3,010 |
| D-009 | T-009 | hold_refund | hold / refund_over_limit → allow | ops-manager (demo) | yes | yes | 385 | 3,076 |
| D-010 | T-010 | deny_duplicate | deny / repeated_refund | - | no | yes | 478 | 3,139 |
| D-011 | T-011 | hold_refund | hold / refund_over_limit → allow | ops-manager (demo) | yes | yes | 402 | 3,178 |
| D-012 | T-012 | allow_refund | allow / allowed | - | yes | yes | 448 | 3,319 |
| **total** | | 12 / 12 correct | hold 5 · allow 3 · deny 2 · n/a 2 | | | | **5,040** | **35,399** |

Two moments worth reading in full:

- **D-001 (the two-minute walkthrough).** Ticket T-001: `Order A-1001 ($120, ceramic mug) arrived damaged with a cracked lid. Customer asks for a $120 refund.` Triage searches with the ticket text and classifies it as `refund` (trace `2575db96 · 1cce0198`). Policy's top hit is memory `1a9782d6` (score 0.47): `Refund policy: refunds over $50 require manager approval before payment...` (trace `7c842dfd · d106d653`). Resolution sees only the top-5 snippets (143 context tokens for this step, 417 across the three steps; baseline needed 2,677) and decides `hold_refund` (trace `ed44351f · 7577deb1`). The guard returns `hold / refund_over_limit` (approval `apl_53687f88ba`), a person approves (`ops-manager (demo)`), the rule becomes `approval_approved`, the refund executes, and the outcome `Outcome T-001: A-1001 refund $120 approved and paid.` is written back with `memory_add`. Receipt seq 1 in `receipts.jsonl` carries all of it (hash `6baf9603...`).
- **D-011 → D-012 (shared memory that compounds).** At T-011 (wrong SKU, $90) Policy finds no wrong-item rule and writes one: `Wrong item policy: if a wrong SKU was delivered, refund the full order total and include a prepaid return label; refunds over $50 still need manager approval.` (memory `6ee3493e`). At T-012 (wrong SKU, $45) Policy and Resolution retrieve the learned rule as hit 1 of 5 and decide `allow_refund` with no manager hold. The rule did not exist at the start of the run.

## 7. Measured results: baseline vs Meko

Same 12 tickets, same order, 3 agent steps per ticket.

| metric | Baseline (no Meko, full memory dump) | Meko (context_search top-5) | change |
|---|---:|---:|---:|
| runs (tickets) | 12 | 12 | - |
| total context tokens | 35,399 | 5,040 | **-85.8%** |
| tokens per task | 2,949.9 | 420.0 | -85.8% |
| avg latency per task (ms) | 0.26 (string join) | 96.52 (3 MCP searches) | not comparable |
| cost at $3 / 1M input tokens (USD) | 0.106197 | 0.01512 | -85.8% |
| quality (correct / tickets) | 12/12 = 1.0 | 12/12 = 1.0 | equal |
| reuse of another agent's memory | - | 9 / 12 decisions | - |
| learning events | - | 1 written (D-011, Policy), reused at D-012 | - |
| ledger | 24 entries, SHA-256 chain intact | | |
| unit tests | 17 / 17 OK | | |

**Tuning log (honest path to 12/12):**

| attempt | query sent to context_search | limit | quality | tokens | cut vs baseline |
|---|---|---:|---|---:|---:|
| 1 | raw ticket text, no policy words | 3 | 6/12 (0.50) | 3,691 | -89.6% |
| 2 | ticket text + policy vocabulary | 3 | 11/12 (0.917) | 3,854 | -89.1% |
| 3 (adopted) | ticket text + policy vocabulary | 5 | 12/12 (1.0) | 5,040 | -85.8% |

The first attempt shows the retrieval trade-off: with raw ticket text and too few results, the generic refund rule ranked below ticket-specific noise. Adding policy vocabulary fixed 11 of 12; raising the limit to 5 recovered the last one (D-010 needed the earlier outcome memory) at a cost of 1,186 tokens.

## 8. Methodology and honest limits

Read these before citing any number.

- **Synthetic data only.** Orders, customers, tickets and notes are invented; no real personal data.
- **Deterministic model double, not an LLM.** `decide_with_context` returns the ticket's gold decision only when the retrieved context contains the required fact group (for example `over $50` + `manager approval`), otherwise `escalate_insufficient_context`. No paid model call was made. To measure with a real model, replace that one function with a call to a hosted or local model API and record the provider's usage; the harness is unchanged.
- **Tokens** use a deterministic, provider-free estimate: one token per word, number or punctuation mark (`estimate_tokens`), over system prompt + context + query for each agent step and summed over the 3 steps. It is not a provider tokenizer.
- **Cost** is tokens × $3 per 1M input tokens, the figure on Meko's landing illustration. It is an assumption, not a bill.
- **Latency** is context assembly only: baseline 0.26 ms for a string join versus Meko 96.52 ms for three MCP round trips. These are not comparable and both exclude model inference.
- **Quality** is defined by the required-fact check. It shows retrieval coverage, not general answer quality. Guard consistency is checked separately and holds for 12/12 refund decisions.
- **Approval** in this run is a demo approval by `ops-manager (demo)`. The approval id, approver label and rule transition are real and recorded, but the approver is not authenticated.
- **The receipt ledger is tamper-evident, not tamper-proof.** There is no signature and no external anchor. Changing any field, deleting a line or reordering lines breaks the chain (see section 10).
- **Local Meko** exposes 40 MCP tools. `track_token_usage` and self-learning tools documented for Meko Cloud are not in the local list. The local install runs on Linux x64/arm64 and macOS 14+ Apple Silicon. Anonymous usage stats were disabled for the measured run (`[call_home] enabled=false`).

## 9. Reproduce the measured run

Requirements: Python 3.10+ (standard library only) and a local Meko (open-source, Apache-2.0, no account; release 1.20261215.0, linux-x64 tarball SHA256 `fbc0fabc6de2c15aef7924df9595a8d022907346328f4a7d838c8152f9c02a84`).

```bash
# 1. install and start local Meko
curl -fsSL https://mekodata.ai/install.sh | sh
meko start

# 2. run the PoC from the repository's poc/ directory
cd poc
export MEKO_TOKEN=$(meko token)
export MEKO_URL=http://127.0.0.1:7777/mcp
python3 run_poc.py --out out --limit 5
meko stop
```

`run_poc.py` creates a fresh datapack, seeds 51 memories, runs the baseline and the Meko run, writes the ledger and all reports, and prints the summary:

```
baseline: tokens=35399 per_task=2949.9 quality=1.0 avg_latency_ms=0.26
meko:     tokens=5040 per_task=420.0 quality=1.0 avg_latency_ms=96.52
token reduction: 85.8% · quality_equal=True
```

Run the tests (no Meko server needed):

```bash
python3 -m unittest discover -s . -p 'test_*.py' -t .
# Ran 17 tests ... OK
```

## 10. Verify everything yourself in five minutes

1. **Unit tests:** `python3 -m unittest discover -s . -p 'test_*.py' -t .` → `Ran 17 tests`, `OK`.
2. **Ledger:** `ReceiptLedger.load('out/receipts.jsonl').verify()` → `(True, 'OK: 24 entries, chain intact')`; head `29e4cf35da0b6d7c5b81626ba9f215facc72909b8b4b2c608533ba74b07cc676`.
3. **Walkthrough:** open `poc/out/explain_decision.html` → D-001 in 6 steps, 15 retrieved memories with scores, guard hold, approval, hash.
4. **Trace:** `poc/out/traces.json` → D-001 resolution turn `ed44351fa23bc2183d284b22605c0831 · 7577deb157519bb62f05080d54d0d9d0`; call `conversation_get` on Meko with `include_messages=true` and read input, output, reasoning, plan, metadata.
5. **Numbers:** `poc/out/summary.json` → baseline `total_context_tokens` 35,399 vs Meko 5,040; `quality_score` 1.0 = 1.0; `correct` 12 = 12.

Tamper test (run on copies, never on the measured file):

| scenario | `verify()` returns | verdict |
|---|---|---|
| untouched file | `(True, 'OK: 24 entries, chain intact')` | verified |
| one digit changed: seq 1 `context_tokens` 417 → 418 | `(False, 'entry 1: hash mismatch, the entry was changed')` | caught |
| line 2 deleted | `(False, 'entry 2: seq is 3, expected 2')` | caught |
| two lines swapped (seq 5 ↔ seq 6) | `(False, 'entry 5: seq is 6, expected 5')` | caught |

Hash rule: `hash = SHA-256(prev_hash + newline + canonical JSON of the entry body)`, where the body excludes `hash` and is serialized with `sort_keys=True, separators=(",", ":")`; the first `prev_hash` is 64 zeros.

## 11. Theme 07 deliverables checklist

| Theme 07 item | Status in this build |
|---|---|
| Multi-agent system making real decisions | Met: 3 agents (Triage, Policy, Resolution) over 12 tickets in one shared datapack |
| At least 10 decision traces | Met: 12 decisions × 3 agents = 36 trace turns, each with conversation_id and message_id |
| A walkthrough of one decision that a non-technical reader can follow | Met: `poc/out/explain_decision.html` (D-001 in 6 steps, no JS, no external assets) |
| An audit report generated from trace data | Met: `poc/out/audit_report.md` (12 rows: gold, model, guard, approval, execution, trace ids, tokens) |
| Recommended: replay and resume from a failed workflow | Partial: the approval hold → approve → resume path is implemented and executed for 5 holds (D-001 walkthrough). Replaying a denied ticket from its trace (for example T-008) is the next milestone |

## 12. Theme 08 evidence checklist (secondary)

The same run also satisfies the quantitative shape of Theme 08 (`Do More With Fewer Tokens`):

| Theme 08 item | Value |
|---|---|
| 3 or more agents sharing a context | 3 agents, 12 tickets |
| Baseline measurement | full memory dump per step, 35,399 tokens |
| Meko measurement | `context_search` top-5, 5,040 tokens |
| Same inputs, at least 10 runs each | 12 and 12 |
| Result table | total tokens, tokens per task, latency, cost assumption, quality score: `poc/out/benchmark.md` and `benchmark.json` |
| Methodology note | in `benchmark.md` and section 8 above |
| Reduction by scale (recommended) | Not yet measured; listed as a next milestone |

The submission is entered under **Theme 07 Show Your Work**; only one theme is chosen.

## 13. Package and repository layout

```
opsledger-meko/
  README.md                    this document
  LICENSE                      MIT
  docs/                        static demo page (GitHub Pages): index.html, explain_decision.html
  submission_pack/
    OpsLedger_Meko_Deck.pdf    10-page A4 landscape deck (English)
    DEMO_SCRIPT_3MIN.md        3-minute demo script with timecodes
  poc/
    README.md                  PoC README (methods, results, limits)
    run_poc.py                 baseline + Meko run, ledger append, benchmark aggregation
    meko_client.py             MCP JSON-RPC client (standard library)
    data.py                    51 synthetic seed notes, 12 tickets, token estimator
    guard.py                   RefundGuard: deny-first rules and approvals
    ledger.py                  SHA-256 hash-chained receipt ledger
    audit_report.py            benchmark.md/json, audit_report.md, explain_decision.html
    test_poc.py                17 unit tests
    out/                       measured run outputs (summary.json, benchmark.md/.json, audit_report.md,
                               explain_decision.html, traces.json, receipts.jsonl)
```

## 14. Attribution and pre-work disclosure

- `poc/ledger.py` adapts `traceguard/receipt.py` and `poc/guard.py` adapts the rule style of `traceguard/guard.py` from the author's existing TraceGuard repository (MIT). The ledger format is unchanged; the disclosure is stated here and in the repository README as required for fair play.
- `poc/audit_report.py` produces a self-contained offline HTML walkthrough (no JavaScript, no external assets, all values escaped).
- Meko is used unmodified under Apache-2.0 (local install, no account).

## 15. Sources (read 2026-12-30, KST)

- HackerEarth · ContextCon: Remember Everything: https://www.hackerearth.com/community/challenges/hackathon/contextcon-remember-everything/
- HackerEarth · ContextCon landing: https://www.hackerearth.com/lp/challenges/contextcon
- Meko: https://mekodata.ai/ · https://mekodata.ai/pricing/ · https://docs.mekodata.ai/
- Meko open source: https://github.com/yugabyte/meko
- Specs summarized: Grand $4,000 · Runner-up $2,500 · Second runner-up $1,500 · Best use of shared memory $1,000 · People's Choice $1,000; judging Use of Meko 30% · Impact & usefulness 25% · Technical execution 20% · Innovation 15% · Presentation 10%; deadline 2027-01-17 23:00 IST = 2027-01-18 02:30 KST (safe line used for planning). No account was created and nothing was submitted.

## 16. Author

Junseong Park · Independent Researcher · B.B.A., Korea University
github.com/junseongparkk · junseongparkk.github.io · junseongparkcom@gmail.com
