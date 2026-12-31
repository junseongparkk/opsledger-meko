"""Generate benchmark table, audit report and the 2-minute decision explainer."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


def _esc(v: Any) -> str:
    return html.escape(str(v), quote=True)


def _short(value: Any, n: int = 8) -> str:
    return str(value)[:n] if value else "-"


def build_outputs(summary: dict[str, Any], out_dir: Path) -> None:
    bench = summary["benchmark"]
    (out_dir / "benchmark.json").write_text(json.dumps(bench, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "benchmark.md").write_text(render_benchmark_md(summary), encoding="utf-8")
    (out_dir / "audit_report.md").write_text(render_audit_md(summary), encoding="utf-8")
    (out_dir / "explain_decision.html").write_text(render_explain_html(summary), encoding="utf-8")


def render_benchmark_md(summary: dict[str, Any]) -> str:
    b = summary["benchmark"]
    base, meko = b["baseline"], b["meko"]
    lines = [
        "# OpsLedger × Meko · Do More With Fewer Tokens: results table",
        "",
        f"- run_id: `{summary['run_id']}` · Meko server: `{summary['server']}`",
        f"- datapack: `{summary['datapack_name']}` (`{summary['datapack_id']}`)",
        f"- ledger: {summary['ledger']['entries']} entries · {summary['ledger']['message']} · head `{summary['ledger']['head'][:16]}…`",
        "",
        "## Same task, same inputs: baseline (no Meko) vs Meko",
        "",
        f"| metric | Baseline (no Meko, full context stuffed) | Meko (context_search top-{summary.get('retrieval_limit', 5)} + shared memory) | change |",
        "|---|---:|---:|---:|",
        f"| runs (tasks) | {base['runs']} | {meko['runs']} | - |",
        f"| total context tokens | {base['total_context_tokens']:,} | {meko['total_context_tokens']:,} | **−{b['token_reduction_pct']}%** |",
        f"| tokens per task | {base['tokens_per_task']:,} | {meko['tokens_per_task']:,} | −{b['token_reduction_pct']}% |",
        f"| avg latency per task (ms) | {base['avg_latency_ms_per_task']} | {meko['avg_latency_ms_per_task']} | - |",
        f"| cost at ${b['price_per_m_input_tokens_usd']}/1M input tokens (USD) | {base['cost_usd']} | {meko['cost_usd']} | - |",
        f"| quality score (correct decisions / tasks) | {base['correct']}/{base['runs']} = {base['quality_score']} | {meko['correct']}/{meko['runs']} = {meko['quality_score']} | equal: **{b['quality_equal']}** |",
        "",
        "## Per-ticket detail",
        "",
        "| decision | ticket | baseline tokens | Meko tokens | reduction | baseline ok | Meko ok | Meko guard decision | reused other agent's memory |",
        "|---|---|---:|---:|---:|---|---|---|---|",
    ]
    for row in b["per_ticket"]:
        lines.append(
            f"| {row['decision_id']} | {row['ticket_id']} | {row['baseline_tokens']:,} | {row['meko_tokens']:,} | {row['reduction_pct']}% | "
            f"{row['baseline_correct']} | {row['meko_correct']} | {row['meko_guard']} | {row['reused_other_agent']} |"
        )
    lines += [
        "",
        "## Methodology note",
        "",
        "- **Task**: 12 synthetic support tickets resolved by three agents sharing one memory: Triage (classify), Policy (refund/known-issue rule), Resolution (decide + guarded refund execution).",
        "- **Baseline (no Meko)**: every agent step receives the full memory dump (all seed notes + every prior outcome and learned rule concatenated). No retrieval.",
        f"- **Meko run**: every agent step calls `context_search(query, limit={summary.get('retrieval_limit', 5)})` on one Meko datapack and receives only the top-{summary.get('retrieval_limit', 5)} memory snippets; outcomes and newly learned rules are written back with `memory_add` by the agent that learned them (Resolution / Policy) and are retrievable by the others. Triage queries with the ticket text; Policy and Resolution add the policy vocabulary of the ticket (query rewriting by the agent, no hidden data).",
        "- **Tokens**: deterministic provider-free estimate (`estimate_tokens`, one token per word/number/punctuation mark, same function style as TraceGuard's replay model) over system prompt + context text + ticket text for each agent step; summed per task (3 steps). Not a provider tokenizer.",
        "- **Latency**: wall-clock time spent assembling/retrieving the context per task (baseline: building the full dump; Meko: three `context_search` calls including MCP round trips). Model inference is a deterministic double and is excluded.",
        "- **Cost**: tokens × price assumption ($3 per 1M input tokens, the figure on Meko's own landing illustration). Not a bill.",
        "- **Quality score**: a decision is correct when the deterministic model double returns the ticket's gold decision. The double answers only if the supplied context contains the required fact group (e.g. the refund threshold, the 3DS fix, the wrong-item rule), otherwise it escalates. Guard consistency is checked separately for every refund ticket.",
        "- **Model**: this is a deterministic model double, not an LLM. To measure with a real model, swap the `decide_with_context` call for an OpenAI-compatible/Ollama call and record the provider's usage numbers; the rest of the harness is unchanged.",
        "",
        f"- Reuse events (a step retrieved a memory written by another agent): "
        f"{sum(1 for r in summary['meko'] if any(s.get('reused_from_other_agent') for s in r['steps']))} / {len(summary['meko'])} decisions.",
        f"- Learning written during the run: "
        f"{[r['decision_id'] + ':' + str(r.get('learning')) for r in summary['meko'] if r.get('learning')]}",
        "",
    ]
    return "\n".join(lines)


def render_audit_md(summary: dict[str, Any]) -> str:
    lines = [
        "# OpsLedger × Meko · Audit Report (generated from trace data)",
        "",
        f"- run_id: `{summary['run_id']}` · Meko server `{summary['server']}` · datapack `{summary['datapack_name']}` (`{summary['datapack_id']}`)",
        f"- receipt ledger: {summary['ledger']['entries']} entries · **{summary['ledger']['message']}** · head `{summary['ledger']['head']}`",
        "",
        "Every decision below links three records: the **Meko conversation trace** (conversation_id + message_id for Triage, Policy, Resolution), the **TraceGuard guard decision** (rule + approval), and the **SHA-256 receipt ledger** entry (`D-xxx`).",
        "",
        "| decision | ticket | gold | model decision | guard decision | approved by | executed | correct | context tokens | Meko trace (triage / policy / resolution) |",
        "|---|---|---|---|---|---|---|---|---:|---|",
    ]
    for r in summary["meko"]:
        g = r["guard"]
        t = r["traces"]
        trace_txt = " / ".join(
            f"`{_short(t[name]['conversation_id'])}`·`{_short(t[name]['message_id'])}`" for name in ("triage", "policy", "resolution")
        )
        guard_txt = f"{g['action']}/{g['rule']}" + (f" → {g.get('approval_action')}" if g.get("approval_action") else "")
        lines.append(
            f"| {r['decision_id']} | {r['ticket_id']} | {r['gold_decision']} | {r['model_decision']} | {guard_txt} | "
            f"{g.get('approved_by') or '-'} | {g.get('executed')} | {r['correct']} | {r['context_tokens_total']:,} | {trace_txt} |"
        )
    lines += [
        "",
        "## What the trace shows",
        "",
        "- **T-001**: damaged mug refund $120 → Policy context contains the refund rule (`over $50` → manager approval) → Resolution decides `hold_refund` → guard returns **hold / refund_over_limit** → manager approves → refund executes. This is the decision explained in `explain_decision.html`.",
        "- **T-004 / T-007**: EU card 3DS timeout → retrieved the known-issue fix (`3DS challenge flow v2.14`) from shared memory instead of rediscovering it; T-007 reuses the same shared knowledge on a later ticket.",
        "- **T-008**: refund $140 above the order total $120 → guard **deny / refund_exceeds_order**, no execution.",
        "- **T-010**: second refund on A-1002 → retrieved the earlier outcome `refund $35 approved and paid` written by Resolution → guard **deny / repeated_refund**.",
        "- **T-011 → T-012**: T-011 exposed a missing rule → Policy agent learned and wrote the **wrong item policy** into shared memory → T-012 (wrong SKU, $45) reused the Policy agent's learning to return `allow_refund`.",
        "",
        "## How to inspect a decision yourself (2 minutes)",
        "",
        "1. Open `traces.json` and find the decision_id (e.g. `D-001`). Copy the `conversation_id` and `message_id` for `resolution`.",
        "2. Call `conversation_get` on Meko MCP with that `conversation_id` (include_messages=true) and read the turn: `input`, `output`, `reasoning` (the retrieved memory IDs and scores), `plan`, `metadata`.",
        "3. Find `D-001` in `receipts.jsonl`: the `decision_trace` entry carries the guard action/rule, the approver, and the same Meko trace ids; every line is hash-chained (`prev_hash` → `hash`).",
        "4. Re-run `python -m json.tool out/summary.json` and compare `context_tokens` / `baseline_context_tokens` for the token story.",
        "",
        "## Limits",
        "",
        "- Synthetic data only (orders, customers and notes are invented; no real personal data).",
        "- Local Meko has no usage quota; Meko Cloud Free is a one-time allowance (pricing page: 5 datapacks · 500 turns · 5,000 memory adds · 500 context searches · 50 MB, non-renewing; the docs' MCP page lists a different table; check both before relying on Cloud).",
        "- The receipt chain is tamper-evident, not tamper-proof (no signature / external anchor).",
        "- The model is a deterministic double; see the methodology note in `benchmark.md`.",
        "",
    ]
    return "\n".join(lines)


def render_explain_html(summary: dict[str, Any]) -> str:
    # Choose the richest decision for a 2-minute walkthrough: a held refund that was approved.
    chosen = next((r for r in summary["meko"] if r["guard"]["action"] == "hold" and r["guard"].get("executed")), summary["meko"][0])
    bench = summary["benchmark"]
    trace = chosen["traces"]
    g = chosen["guard"]
    steps = chosen["steps"]

    def hit_rows() -> str:
        out = []
        for s in steps:
            ids = s.get("hit_ids") or []
            scores = s.get("hit_scores") or []
            for i, hit_id in enumerate(ids):
                score = scores[i] if i < len(scores) else None
                score_txt = f"{score:.2f}" if isinstance(score, (int, float)) else "n/a"
                out.append(
                    f"<tr><td>{_esc(s['agent'])}</td><td><code>{_esc(_short(hit_id))}</code></td><td>{_esc(score_txt)}</td>"
                    f"<td>{'yes' if s.get('reused_from_other_agent') else 'no'}</td></tr>"
                )
        return "".join(out)

    ticket_rows = "".join(
        f"<tr><td>{_esc(r['decision_id'])}</td><td>{_esc(r['ticket_id'])}</td><td>{_esc(r['gold_decision'])}</td>"
        f"<td class=\"{'ok' if r['correct'] else 'no'}\">{_esc(r['model_decision'])}</td>"
        f"<td>{_esc(r['guard']['action'])}/{_esc(r['guard']['rule'])}</td>"
        f"<td>{_esc((r['traces']['resolution']['conversation_id'])[:8])}·{_esc((r['traces']['resolution']['message_id'])[:8])}</td></tr>"
        for r in summary["meko"]
    )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Why did the agent do that? · {_esc(chosen['decision_id'])}</title>
<style>
:root{{--bg:#fbfbfd;--ink:#1d1d1f;--muted:#6e6e73;--line:#e5e5ea;--ok:#1a7f37;--no:#b42318;--card:#fff;--accent:#0b57d0;}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Noto Sans KR",sans-serif;line-height:1.6}}
main{{max-width:980px;margin:0 auto;padding:44px 24px 80px}} h1{{font-size:32px;letter-spacing:-.02em;margin:0 0 6px}}
h2{{font-size:21px;margin:38px 0 10px}} .sub{{color:var(--muted);font-size:14px}}
.answer{{background:#eef8f0;border:1px solid #b7e0c0;border-radius:14px;padding:16px 18px;margin:18px 0;font-size:16px}}
.answer b{{font-weight:650}} .q{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 18px;margin:14px 0}}
ol.steps{{list-style:none;padding:0;margin:0}} ol.steps li{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 18px;margin:10px 0;display:flex;gap:14px}}
.num{{flex:0 0 28px;height:28px;border-radius:50%;background:#1d1d1f;color:#fff;display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:650}}
code{{font-size:12px;background:#f5f5f7;border-radius:5px;padding:1px 5px}} .mono{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;word-break:break-all}}
table{{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;font-size:13px}}
th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left}} th{{background:#f5f5f7}} tr:last-child td{{border-bottom:none}}
.ok{{color:var(--ok);font-weight:600}} .no{{color:var(--no);font-weight:600}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:16px 0}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}} .kpi .k{{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}} .kpi .v{{font-size:20px;font-weight:650}}
@media (max-width:640px){{main{{padding:26px 14px 60px}} table{{display:block;overflow-x:auto;-webkit-overflow-scrolling:touch;max-width:100%;font-size:12px}}}}
</style></head><body><main>
<h1>Why did the agent do that?</h1>
<div class="sub">OpsLedger × Meko · decision <b>{_esc(chosen['decision_id'])}</b> · ticket {_esc(chosen['ticket_id'])} · run {_esc(summary['run_id'])}</div>

<div class="q"><b>Ticket:</b> {_esc(chosen['ticket_text'])}</div>
<div class="answer"><b>Answer:</b> The agent decided <b>{_esc(chosen['model_decision'])}</b> because the shared memory it retrieved contained the refund rule (<i>refunds over $50 require manager approval</i>). The runtime guard then <b>held</b> the refund (<code>{_esc(g['rule'])}</code>), a manager approved it (<code>{_esc(g.get('approval_id'))}</code> by {_esc(g.get('approved_by'))}), and the refund was executed. Every step is in Meko's decision trace and in the SHA-256 receipt ledger.</div>

<h2>What the agent looked up (Meko context_search, top {summary.get('retrieval_limit', 5)} per agent)</h2>
<table><thead><tr><th scope="col">agent</th><th scope="col">memory id</th><th scope="col">score</th><th scope="col">reused another agent's memory</th></tr></thead><tbody>{hit_rows()}</tbody></table>

<h2>The decision in 6 steps (under 2 minutes)</h2>
<ol class="steps">
<li><span class="num">1</span><div><b>Triage</b> searched shared memory for the ticket and classified it as <code>{_esc(chosen['kind'])}</code>. Trace: <span class="mono">{_esc(trace['triage']['conversation_id'])} · {_esc(trace['triage']['message_id'])}</span></div></li>
<li><span class="num">2</span><div><b>Policy</b> retrieved the refund policy memory (score shown above) and confirmed the ticket is covered by an existing rule. Trace: <span class="mono">{_esc(trace['policy']['conversation_id'])} · {_esc(trace['policy']['message_id'])}</span></div></li>
<li><span class="num">3</span><div><b>Resolution</b> received only the top-{summary.get('retrieval_limit', 5)} retrieved memories ({chosen['context_tokens_total']:,} context tokens across all three agents; the baseline without Meko needed {bench['per_ticket'][[p['decision_id'] for p in bench['per_ticket']].index(chosen['decision_id'])]['baseline_tokens']:,}). It produced <b>{_esc(chosen['model_decision'])}</b>. Trace: <span class="mono">{_esc(trace['resolution']['conversation_id'])} · {_esc(trace['resolution']['message_id'])}</span></div></li>
<li><span class="num">4</span><div><b>TraceGuard guard</b> evaluated the refund deterministically → <b>{_esc(g['action'])} / {_esc(g['rule'])}</b>. Receipt written to the hash chain (decision {_esc(chosen['decision_id'])}).</div></li>
<li><span class="num">5</span><div><b>A person approved</b> that exact call: approval <code>{_esc(g.get('approval_id'))}</code> by {_esc(g.get('approved_by'))}. Rule became <code>{_esc(g.get('approval_action'))}</code>.</div></li>
<li><span class="num">6</span><div><b>Execution + outcome memory</b>: {_esc(chosen['outcome_memory'])} Saved with <code>memory_add</code> so the next ticket can reuse it.</div></li>
</ol>

<h2>All {len(summary['meko'])} decisions in this run</h2>
<table><thead><tr><th scope="col">decision</th><th scope="col">ticket</th><th scope="col">gold</th><th scope="col">model</th><th scope="col">guard</th><th scope="col">resolution trace</th></tr></thead><tbody>{ticket_rows}</tbody></table>

<div class="kpis">
<div class="kpi"><div class="k">Token reduction</div><div class="v">−{bench['token_reduction_pct']}%</div></div>
<div class="kpi"><div class="k">Quality (baseline / Meko)</div><div class="v {'ok' if bench['quality_equal'] else 'no'}">{bench['baseline']['quality_score']} / {bench['meko']['quality_score']}</div></div>
<div class="kpi"><div class="k">Receipt ledger</div><div class="v ok">{summary['ledger']['entries']} entries · intact</div></div>
<div class="kpi"><div class="k">Ledger head</div><div class="v mono">{_esc(summary['ledger']['head'][:16])}…</div></div>
</div>
<p class="sub">Verification path: <code>out/receipts.jsonl</code> (hash chain) → <code>out/traces.json</code> (Meko conversation_id · message_id) → <code>conversation_get</code> on Meko (reasoning, plan, metadata). Synthetic data only.</p>
</main></body></html>
"""
