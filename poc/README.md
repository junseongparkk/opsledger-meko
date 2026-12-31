# OpsLedger × Meko · local PoC (ContextCon: Remember Everything)

Three support-desk agents (Triage, Policy, Resolution) share one Meko datapack.
Every decision is a **Meko conversation trace** (input, output, reasoning, plan,
metadata with retrieved memory ids/scores) and a **TraceGuard receipt** (deterministic
guard rule, human approval, execution) in a SHA-256 hash-chained ledger. The same run
produces the baseline vs Meko token measurement and the "why did the agent do that?"
two-minute explainer.

## Requirements

- Python 3.10+ (stdlib only)
- Meko: **open-source local install** (Apache-2.0, no account):
  ```bash
  curl -fsSL https://mekodata.ai/install.sh | sh
  meko start
  export MEKO_TOKEN=$(meko token)
  export MEKO_URL=http://127.0.0.1:7777/mcp
  python3 run_poc.py --out out --limit 5
  ```
  (Release used for the measured run: `meko-v1.20261215.0`, Linux x64, SHA256
  `fbc0fabc6de2c15aef7924df9595a8d022907346328f4a7d838c8152f9c02a84`.)
- Meko Cloud also works: `MEKO_URL=https://mcp.mekodata.ai/mcp` and a `mko_tkn_` key
  in `MEKO_TOKEN` (Free tier is a one-time allowance: 500 context searches, 500
  conversation turns, 5,000 memory adds on the pricing page).

## What the run does

1. Creates a fresh datapack `opsledger-poc-<UTC>` and seeds 51 synthetic notes
   (6 signal memories + 45 noise; refund policy, EU 3DS known fix, late delivery,
   duplicate charge, support hours, returns address).
2. **Baseline (no Meko)**: 12 tickets × 3 agent steps, each step gets the full memory
   dump (all seed notes + prior outcomes + learned rules).
3. **Meko run**: same tickets and order; each agent step calls `context_search(query,
   limit=5)` on the shared datapack; outcomes are saved with `memory_add` by Resolution,
   and at T-011 Policy learns and saves a new "wrong item policy" rule that T-012 reuses.
4. Every refund ticket goes through the deterministic `RefundGuard` (allow / hold over
   $50 → demo manager approval → execute / deny over total / deny repeated). All 12
   decisions and token measurements are appended to `out/receipts.jsonl` (SHA-256 chain).
5. Writes the results table, audit report and explainer; verifies the ledger.

## Measured result (local Meko 1.20261215.0, 2026-12-30 KST, `--limit 5`)

| metric | Baseline (no Meko) | Meko (top-5 retrieval) | change |
|---|---:|---:|---:|
| tasks (runs) | 12 | 12 | - |
| total context tokens | 35,399 | 5,040 | **−85.8%** |
| tokens per task | 2,949.9 | 420.0 | −85.8% |
| avg latency per task (ms) | 0.26 (string assembly) | 96.5 (3 MCP searches) | not comparable; excludes model inference |
| cost at $3 / 1M input tokens (USD) | 0.1062 | 0.0151 | - |
| quality (correct / tasks) | 12/12 = 1.0 | 12/12 = 1.0 | equal |
| reuse of another agent's memory | - | 9 / 12 decisions | - |
| learning events | - | 1 written (D-011 Policy) → reused in D-012 | - |
| ledger | 24 entries, SHA-256 chain intact | | |
| unit tests | 17/17 OK | | |

**Tuning log (honest):** raw ticket-text queries with limit 3 scored 6/12 (0.50):
the generic refund-policy memory ranked below ticket-specific noise. Adding policy
vocabulary to the Policy/Resolution query ("refund policy manager approval threshold",
"wrong item policy", "3DS timeout … v2.14 fix") at limit 3 scored 11/12 (0.917);
limit 5 reached 12/12 at −85.8% tokens.

## Outputs (`out/`)

| file | what it is |
|---|---|
| `benchmark.md` / `benchmark.json` | results table, per-ticket table, methodology note |
| `audit_report.md` | 12 decisions with gold, model decision, guard rule, approver, trace ids, token counts |
| `explain_decision.html` | "Why did the agent do that?" for D-001 in 6 steps with retrieved memory ids/scores, guard hold, approval, execution, hashes |
| `traces.json` | Meko conversation_id + message_id per decision and agent, hit ids/scores |
| `receipts.jsonl` | SHA-256 hash-chained ledger (24 entries: `decision_trace`, `token_measurement`) |
| `summary.json` | full run data (baseline + Meko records, ledger head, datapack metrics) |

## Inspect a decision yourself (2 minutes)

1. Open `out/traces.json` → decision `D-001` → `resolution.conversation_id` / `message_id`.
2. On Meko MCP call `conversation_get` with that `conversation_id` (`include_messages=true`)
   and read `input`, `output`, `reasoning`, `plan`, `metadata`.
3. Open `out/receipts.jsonl`: the `decision_trace` line for `D-001` carries the same
   trace ids, the guard decision (`hold` / `refund_over_limit`), the approver and the
   approval id; each line's `hash` is computed over `prev_hash` + the canonical body.
4. Compare `context_tokens` and `baseline_context_tokens` in `summary.json`.

## Layout

```
meko_client.py      MCP JSON-RPC client (stdlib): create datapack/conversation, memory_add,
                    context_search, conversation_add_message, datapack_metrics
data.py             51 synthetic seed notes, 12 tickets (gold decision + required fact groups),
                    deterministic estimate_tokens
guard.py            RefundGuard: deny-first rules + approval queue (adapted from TraceGuard)
ledger.py           SHA-256 hash-chained ledger (adapted from TraceGuard receipt.py, MIT)
run_poc.py          baseline + Meko runs, ledger, benchmark aggregation, CLI
audit_report.py     benchmark.md/json, audit_report.md, explain_decision.html
test_poc.py         17 unittest tests (no Meko needed)
out/                measured run outputs
```

## Tests

```bash
cd poc
python3 -m unittest discover -s . -p 'test_*.py' -t .
# Ran 17 tests ... OK
```

## Limitations (read before citing numbers)

- **Synthetic data only.** Orders, customers, tickets and notes are invented.
- **Deterministic model double, not an LLM.** `decide_with_context` returns the ticket's
  gold decision only when the retrieved context contains the required fact group,
  otherwise `escalate_insufficient_context`. No paid model call was made. To measure
  with a real model, replace that one function with an OpenAI-compatible/Ollama call
  and record the provider's usage; the harness is unchanged.
- **Tokens** use a deterministic word/number/punctuation estimate, not a provider
  tokenizer. **Cost** is tokens × $3 per 1M input tokens (Meko's landing illustration),
  not a bill. **Latency** is context assembly/retrieval only; baseline latency (string
  join) is not comparable with three MCP round trips and excludes model inference.
- **Quality** is defined by the required-fact check; it shows retrieval coverage, not
  general answer quality.
- **Guard approval** in this PoC is a demo auto-approval by "ops-manager (demo)"; the
  paper trail (approval id, approver label, rule transition) is real but the approver
  is not authenticated.
- **Receipt ledger** is tamper-evident, not tamper-proof (no signature/external anchor).
- **Local Meko** exposes 40 MCP tools; `track_token_usage` and self-learning tools
  documented for Meko Cloud were not in the local list. Cloud Free limits are one-time
  and differ between the pricing page and the MCP docs page; use the tighter pricing
  page numbers when planning.
- **Local install** runs on Linux x64/arm64 or macOS 14+ Apple Silicon only. The
  open-source Meko binary sends anonymous usage stats unless `[call_home] enabled=false`
  in `~/.meko/config.toml` (disabled for the measured run).

## Attribution

`ledger.py` adapts `traceguard/receipt.py` and `guard.py` adapts the rule style of
`traceguard/guard.py` from the existing TraceGuard repository
(MIT, Junseong Park). The
disclosure is required by HackQuest/HackerEarth fair-play rules and is stated in the
repo README.
