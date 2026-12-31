# OpsLedger × Meko · 3-minute demo script (English)

ContextCon: Remember Everything · Theme 07 Show Your Work · submission video script.
Target runtime: **3:10** (the submission limit is under 5 minutes). Spoken narration: 402 words, about 130 words per minute (measured per segment below).
Format: screen recording only. No face, no voiceover required; if captions are added, use English only (one language).

## Before you record (5 minutes)

1. Start local Meko and confirm the measured outputs exist:
   `cd poc` then `ls out` (summary.json, benchmark.md, audit_report.md, explain_decision.html, traces.json, receipts.jsonl).
2. Open in a browser, in this order (three tabs):
   - Tab 1: `poc/out/explain_decision.html` (the 2-minute walkthrough, D-001)
   - Tab 2: `poc/out/benchmark.md` (token table and tuning log)
   - Tab 3: `poc/out/audit_report.md` (12 decisions, trace ids)
3. Terminal window ready in `poc/`, font large (16 pt or more), clear screen.
4. Recording size 1920x1080 or higher; hide notification banners; turn off the mouse trail; move the cursor slowly and only when it points at something.

## The script

### 0:00 - 0:15 · Hook
**Screen:** Title card (or the cover of OpsLedger_Meko_Deck.pdf, page 1) for 5 seconds, then cut to `explain_decision.html` at the top.

**Voice:**
> Logs tell you what an agent did. They don't tell a judge why. OpsLedger is a support desk of three agents that shares one Meko datapack, and can prove in two minutes why it made each decision.

### 0:15 - 0:40 · The system in one breath
**Screen:** Deck page 3 (architecture diagram). Slowly point at: the three agent boxes, the datapack block, RefundGuard, the SHA-256 ledger.

**Voice:**
> Three agents work one ticket. Triage classifies, Policy finds or learns the rule, Resolution decides and runs the guard. Meko gives them one shared datapack: fifty-one seed memories, then twelve outcomes and one learned rule, recorded as thirty-six decision-trace turns. A deterministic refund guard and a SHA-256 receipt ledger join every decision by one decision id.

### 0:40 - 0:55 · The ticket
**Screen:** Cut back to `explain_decision.html`. Highlight the ticket line, then the answer line.

**Voice:**
> Here is ticket T-001. Order A-1001, a $120 ceramic mug, arrived damaged. The customer asks for $120 back. This is the page a judge opens: explain underscore decision dot html.

### 0:55 - 1:25 · Retrieval and the decision
**Screen:** Scroll to "What the agent looked up". Point at the 0.47 row (memory 1a9782d6) and at the 417 vs 2,677 token line in step 3 of the 6-step list.

**Voice:**
> Triage searches with the ticket text and classifies it as a refund. Policy asks with the policy words, and its top hit is memory 1a9782d6, score 0.47: refunds over fifty dollars require manager approval. Resolution sees only the top five snippets. One hundred forty-three tokens for this step, four hundred seventeen for all three, where the baseline needed two thousand six hundred seventy-seven. It decides hold refund.

### 1:25 - 1:50 · Guard, person, execution
**Screen:** Steps 4 and 5 on the same page. Then cut to `audit_report.md` row D-001 (guard decision, approved by, trace cells).

**Voice:**
> The guard is not a suggestion. RefundGuard evaluates deny-first: refund above the order total, denied. This order already refunded, denied. Above fifty dollars, held with an approval id. Here it returns hold, refund underscore over underscore limit. A person approves apl 53687f88ba, the refund executes, and the outcome is written back to shared memory.

### 1:50 - 2:15 · Shared memory that compounds
**Screen:** Deck page 5 (D-011 to D-012), or `audit_report.md` lines for T-011 and T-012.

**Voice:**
> That write-back is the point. At T-011, Policy found no wrong-item rule and wrote one: memory 6ee3493e. At T-012, Policy and Resolution retrieved it as their top hit and allowed a forty-five dollar refund. Nine of twelve decisions reused a memory another agent wrote during the same run.

### 2:15 - 2:40 · The numbers
**Screen:** `benchmark.md` (or deck page 6): the two bars 35,399 and 5,040, the quality row, then the tuning table.

**Voice:**
> Now the numbers. Same twelve tickets, same order. Baseline, full memory dump: thirty-five thousand three hundred ninety-nine tokens, twelve of twelve correct. Meko, top-five retrieval: five thousand forty tokens, minus eighty-five point eight percent, and still twelve of twelve. We keep the tuning log too: six of twelve, then eleven, then twelve, and why.

### 2:40 - 2:55 · The audit chain
**Screen:** Cut to the terminal. Run:
`python3 -c "from ledger import ReceiptLedger; print(ReceiptLedger.load('out/receipts.jsonl').verify())"`
Then run the tamper line on a temporary copy (optional, 3 seconds) or simply show the result printed.

**Voice:**
> Last, the audit chain. Twenty-four hash-chained receipts. Verify prints true, OK, chain intact. Change one digit and it names the first broken entry.

### 2:55 - 3:10 · Limits and close
**Screen:** Deck page 10 (limits) for 4 seconds, then the end card: repository path, `github.com/junseongparkk`, and the line "Pick any decision. Read it in two minutes."

**Voice:**
> Honest limits: synthetic data, a deterministic model double, no paid model call. Every trace, hit score, guard rule and hash is in the repository. Pick any decision, and read it in two minutes.

## Pacing checks

| segment | timecode | words | words per minute |
|---|---|---:|---:|
| Hook | 0:00 - 0:15 | 37 | 148 |
| System | 0:15 - 0:40 | 56 | 134 |
| Ticket | 0:40 - 0:55 | 30 | 120 |
| Retrieval and decision | 0:55 - 1:25 | 67 | 134 |
| Guard, person, execution | 1:25 - 1:50 | 54 | 130 |
| Shared memory | 1:50 - 2:15 | 48 | 115 |
| Numbers | 2:15 - 2:40 | 54 | 130 |
| Audit chain | 2:40 - 2:55 | 23 | 92 |
| Limits and close | 2:55 - 3:10 | 33 | 132 |

Total: 3:10, 402 spoken words. If the delivery runs long, drop the tuning sentence in the "Numbers" segment (saves 5 seconds) and the tamper sentence in "Audit chain" (saves 3 seconds). Do not add new claims: every number in this script is from run 20261230T120147Z.

## Facts quoted in this script (for caption QA)

- Ticket T-001: Order A-1001 ($120, ceramic mug), damaged, $120 refund requested.
- Top retrieved memory for Policy and Resolution: 1a9782d6, score 0.47, "refunds over $50 require manager approval".
- Context tokens: D-001 resolution step 143, three steps 417, baseline 2,677; run totals 5,040 vs 35,399 (-85.8%).
- Guard decision: hold / refund_over_limit; approval apl_53687f88ba by ops-manager (demo); executed; outcome memory written.
- Learned rule: wrong item policy, memory 6ee3493e, written by Policy at D-011, retrieved as hit 1 at D-012 ($45, allow_refund).
- Reuse: 9 of 12 decisions; quality 12/12 = 12/12; tuning log 6/12 → 11/12 → 12/12.
- Ledger: 24 entries, chain intact; a single changed digit returns (False, 'entry 1: hash mismatch, the entry was changed').
- Limits: synthetic data; deterministic model double; tokens from a deterministic estimator; no paid model call.
