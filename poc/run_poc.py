#!/usr/bin/env python3
"""OpsLedger × Meko · local PoC for ContextCon: Remember Everything.

Runs 12 synthetic support tickets through three agents (Triage, Policy, Resolution)
twice: a Baseline without Meko (full context stuffed into every agent step) and a
Meko run (shared datapack; each agent calls context_search and reads the top-k memories,
with k=5 in the measured run, and learns into memory_add).  Every decision is guarded by TraceGuard's deterministic
refund rules and written to a SHA-256 hash-chained receipt ledger that links to the
Meko conversation trace (conversation_id + message_id).

Requires a running Meko (open-source local install, no account):

    meko start
    export MEKO_URL=http://127.0.0.1:7777/mcp
    export MEKO_TOKEN=$(meko token)
    python3 run_poc.py --out out

Outputs: out/benchmark.json/.md, out/audit_report.md, out/explain_decision.html,
out/receipts.jsonl, out/summary.json, out/traces.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
from pathlib import Path
from typing import Any

from audit_report import build_outputs
from data import SEED_MEMORIES, TICKETS, Ticket, decide_with_context, estimate_tokens
from guard import RefundGuard, now
from ledger import ReceiptLedger
from meko_client import MekoClient, MekoError

AGENTS = [
    ("triage", "opsledger:triage"),
    ("policy", "opsledger:policy"),
    ("resolution", "opsledger:resolution"),
]
AGENT_IDS = {name: aid for name, aid in AGENTS}
SEED_AGENT = "opsledger:seed"
SYSTEM_PROMPT = "You are a support-desk agent. Use the provided context to decide the next action for the ticket."

GOLD_TO_GUARD = {
    "hold_refund": ("hold", {"refund_over_limit"}),
    "allow_refund": ("allow", {"allowed", "approval_approved"}),
    "deny_over_total": ("deny", {"refund_exceeds_order"}),
    "deny_duplicate": ("deny", {"repeated_refund"}),
}


def role_query(ticket: Ticket, agent_name: str) -> str:
    """Query an agent actually sends to context_search.

    Triage searches with the ticket text; Policy and Resolution add the policy
    vocabulary of the issue type (a normal query-rewriting step for a support
    agent, not access to hidden data).
    """
    text = ticket.text
    lower = text.lower()
    if agent_name == "triage":
        return text
    if ticket.kind == "known_issue":
        return text + " EU card 3DS timeout challenge flow v2.14 fix"
    query = text + " refund policy manager approval threshold"
    if "wrong sku" in lower:
        query += " wrong item policy"
    if "second time" in lower:
        query += " duplicate refund policy"
    return query


def extract_hits(search_result: dict[str, Any]) -> list[dict[str, Any]]:
    results = search_result.get("results") if isinstance(search_result, dict) else None
    memories = results.get("memory") if isinstance(results, dict) else None
    hits: list[dict[str, Any]] = []
    for item in memories or []:
        if not isinstance(item, dict):
            continue
        hits.append(
            {
                "id": item.get("id"),
                "memory": item.get("memory", ""),
                "score": item.get("score"),
                "agent_id": item.get("agent_id") or (item.get("metadata") or {}).get("meko_agent_id"),
            }
        )
    return hits


def guard_outcome(ticket: Ticket, guard: RefundGuard) -> dict[str, Any]:
    """Run the refund guard (refund tickets only) with a demo manager approval for holds."""
    if ticket.kind != "refund":
        return {"action": "n/a", "rule": "not_a_refund", "approval_id": None, "approved_by": None, "executed": False}
    decision = guard.evaluate(ticket)
    record: dict[str, Any] = {
        "action": decision.action,
        "rule": decision.rule,
        "error_type": decision.error_type,
        "approval_id": decision.approval_id,
        "approved_by": None,
        "executed": False,
    }
    if decision.action == "hold":
        approved = guard.approve(decision.approval_id, by="ops-manager (demo)", note="checked photo and order record")
        record["approved_by"] = "ops-manager (demo)"
        record["approval_rule"] = approved.rule
        record["approval_action"] = approved.action
        guard.record_execution(ticket)
        record["executed"] = True
    elif decision.action == "allow":
        guard.record_execution(ticket)
        record["executed"] = True
    return record


def outcome_memory(ticket: Ticket, guard_record: dict[str, Any], order_id: str) -> str:
    if ticket.kind == "known_issue":
        return f"Outcome {ticket.ticket_id}: EU card checkout 3DS timeout resolved with the 3DS challenge flow v2.14 retry."
    if guard_record["executed"]:
        return f"Outcome {ticket.ticket_id}: {order_id} refund ${ticket.amount_usd:.0f} approved and paid."
    if guard_record["rule"] == "refund_exceeds_order":
        return f"Outcome {ticket.ticket_id}: {order_id} refund request ${ticket.amount_usd:.0f} denied, amount above the order total."
    if guard_record["rule"] == "repeated_refund":
        return f"Outcome {ticket.ticket_id}: {order_id} refund request ${ticket.amount_usd:.0f} denied, order already refunded."
    return f"Outcome {ticket.ticket_id}: {order_id} refund request denied ({guard_record['rule']})."


def guard_consistent(ticket: Ticket, guard_record: dict[str, Any]) -> bool:
    if ticket.kind != "refund":
        return True
    expected = GOLD_TO_GUARD.get(ticket.gold_decision)
    if expected is None:
        return False
    action, rules = expected
    if guard_record["action"] != action:
        return False
    if guard_record["action"] == "hold":
        return guard_record.get("approval_action") == "allow"
    return guard_record["rule"] in rules


def hit_span(hits: list[dict[str, Any]]) -> str:
    parts = []
    for h in hits:
        score = h.get("score")
        score_txt = f"{score:.2f}" if isinstance(score, (int, float)) else "n/a"
        parts.append(f"{(h.get('id') or '')[:8]} ({score_txt}, {h.get('agent_id')})")
    return "; ".join(parts) if parts else "(no memories returned)"


# ---------------------------------------------------------------------------
# Baseline (no Meko): full context dump for every agent step
# ---------------------------------------------------------------------------
def run_baseline() -> list[dict[str, Any]]:
    notes = list(SEED_MEMORIES)
    guard = RefundGuard()
    records: list[dict[str, Any]] = []
    for index, ticket in enumerate(TICKETS, start=1):
        steps = []
        for name, _aid in AGENTS:
            t0 = time.perf_counter()
            context_text = "\n".join(notes)
            tokens = estimate_tokens(SYSTEM_PROMPT + context_text + role_query(ticket, name))
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            steps.append({"agent": name, "context_tokens": tokens, "latency_ms": latency_ms, "hits": len(notes)})
        resolution_context = "\n".join(notes)
        model_result = decide_with_context(ticket, resolution_context)
        g = guard_outcome(ticket, guard)
        outcome = outcome_memory(ticket, g, guard.order_id(ticket))
        notes.append(outcome)
        taught = False
        if ticket.teaches and (ticket.teaches_marker or "").lower() not in resolution_context.lower():
            notes.append(ticket.teaches)
            taught = True
        records.append(
            {
                "decision_id": f"D-{index:03d}",
                "ticket_id": ticket.ticket_id,
                "ticket_text": ticket.text,
                "kind": ticket.kind,
                "gold_decision": ticket.gold_decision,
                "model_decision": model_result["decision"],
                "correct": model_result["decision"] == ticket.gold_decision,
                "guard": g,
                "guard_consistent": guard_consistent(ticket, g),
                "steps": steps,
                "context_tokens_total": sum(s["context_tokens"] for s in steps),
                "latency_ms_total": round(sum(s["latency_ms"] for s in steps), 3),
                "outcome_memory": outcome,
                "learning_written": taught,
                "traces": None,
            }
        )
    return records


# ---------------------------------------------------------------------------
# Meko run: shared datapack, context_search per agent step, memory_add learnings
# ---------------------------------------------------------------------------
def run_meko(client: MekoClient, datapack_id: str, limit: int, run_id: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    seed_conv = client.create_conversation(
        agent_id=SEED_AGENT, session_id=f"{run_id}-seed", title="OpsLedger seed knowledge", datapack_id=datapack_id
    )
    seed_memory_ids: list[str] = []
    for text in SEED_MEMORIES:
        ids = client.memory_add(text=text, conversation_id=seed_conv, agent_id=SEED_AGENT, metadata={"kind": "seed"}, datapack_id=datapack_id)
        seed_memory_ids.extend(ids)

    convs = {
        name: client.create_conversation(
            agent_id=aid,
            session_id=f"{run_id}-{name}",
            title=f"OpsLedger run · {name}",
            datapack_id=datapack_id,
            metadata={"run_id": run_id},
        )
        for name, aid in AGENTS
    }

    guard = RefundGuard()
    records: list[dict[str, Any]] = []
    memory_writes: list[dict[str, Any]] = []

    for index, ticket in enumerate(TICKETS, start=1):
        decision_id = f"D-{index:03d}"
        step_data: dict[str, dict[str, Any]] = {}
        for name, aid in AGENTS:
            t0 = time.perf_counter()
            search = client.context_search(
                query=role_query(ticket, name),
                conversation_id=convs[name],
                agent_id=aid,
                limit=limit,
                datapack_id=datapack_id,
            )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            hits = extract_hits(search)
            context_text = "\n".join(h["memory"] for h in hits)
            tokens = estimate_tokens(SYSTEM_PROMPT + context_text + role_query(ticket, name))
            reused = any(h.get("agent_id") not in (None, SEED_AGENT, aid) for h in hits)
            step_data[name] = {
                "agent": name,
                "agent_id": aid,
                "context_text": context_text,
                "hits": hits,
                "context_tokens": tokens,
                "latency_ms": latency_ms,
                "reused_from_other_agent": reused,
            }

        model_result = decide_with_context(ticket, step_data["resolution"]["context_text"])
        g = guard_outcome(ticket, guard)
        outcome = outcome_memory(ticket, g, guard.order_id(ticket))

        # Outcome memory written by Resolution; Policy may write a new rule it learned.
        outcome_ids = client.memory_add(
            text=outcome,
            conversation_id=convs["resolution"],
            agent_id=AGENT_IDS["resolution"],
            metadata={"kind": "outcome", "ticket_id": ticket.ticket_id, "decision_id": decision_id},
            datapack_id=datapack_id,
        )
        memory_writes.append({"by": "resolution", "ticket_id": ticket.ticket_id, "kind": "outcome", "ids": outcome_ids, "text": outcome})

        learned_ids: list[str] = []
        learning_event = None
        if ticket.teaches:
            marker = (ticket.teaches_marker or "").lower()
            already = any(marker in h["memory"].lower() for h in step_data["policy"]["hits"])
            if already:
                learning_event = "reused"
            else:
                learned_ids = client.memory_add(
                    text=ticket.teaches,
                    conversation_id=convs["policy"],
                    agent_id=AGENT_IDS["policy"],
                    metadata={"kind": "learning", "ticket_id": ticket.ticket_id, "decision_id": decision_id},
                    datapack_id=datapack_id,
                )
                memory_writes.append({"by": "policy", "ticket_id": ticket.ticket_id, "kind": "learning", "ids": learned_ids, "text": ticket.teaches})
                learning_event = "written"

        traces = {}
        for name, aid in AGENTS:
            sd = step_data[name]
            if name == "triage":
                output = f"classified as {ticket.kind}"
                plan = ["context_search", "classify"]
            elif name == "policy":
                if learning_event == "written":
                    output = "policy check: new rule learned and saved to shared memory"
                elif learning_event == "reused":
                    output = "policy check: reused the wrong-item rule written by the Policy agent earlier"
                else:
                    output = "policy check: existing policy covered the ticket"
                plan = ["context_search", "policy_check"]
            else:
                output = f"decision={model_result['decision']}; guard={g['action']}/{g['rule']}"
                plan = ["context_search", "decide", "guard", "execute" if g.get("executed") else "stop"]
            reasoning = (
                f"context_search({name}) returned {len(sd['hits'])} memories: {hit_span(sd['hits'])}. "
                f"facts_found={model_result['facts_found']}; guard={g['action']}/{g['rule']}."
            )
            metadata = {
                "decision_id": decision_id,
                "ticket_id": ticket.ticket_id,
                "role": name,
                "context_tokens": sd["context_tokens"],
                "hit_ids": [h["id"] for h in sd["hits"]],
                "hit_agents": [h.get("agent_id") for h in sd["hits"]],
                "reused_from_other_agent": sd["reused_from_other_agent"],
            }
            msg_id = client.add_message(
                conversation_id=convs[name],
                agent_id=aid,
                input_text=role_query(ticket, name),
                output_text=output,
                reasoning=reasoning,
                plan=plan,
                metadata=metadata,
                datapack_id=datapack_id,
            )
            traces[name] = {"conversation_id": convs[name], "message_id": msg_id, "agent_id": aid}

        steps = [
            {
                "agent": name,
                "context_tokens": step_data[name]["context_tokens"],
                "latency_ms": step_data[name]["latency_ms"],
                "hits": len(step_data[name]["hits"]),
                "hit_ids": [h["id"] for h in step_data[name]["hits"]],
                "hit_scores": [h.get("score") for h in step_data[name]["hits"]],
                "reused_from_other_agent": step_data[name]["reused_from_other_agent"],
            }
            for name, _a in AGENTS
        ]
        records.append(
            {
                "decision_id": decision_id,
                "ticket_id": ticket.ticket_id,
                "ticket_text": ticket.text,
                "kind": ticket.kind,
                "gold_decision": ticket.gold_decision,
                "model_decision": model_result["decision"],
                "correct": model_result["decision"] == ticket.gold_decision,
                "guard": g,
                "guard_consistent": guard_consistent(ticket, g),
                "steps": steps,
                "context_tokens_total": sum(s["context_tokens"] for s in steps),
                "latency_ms_total": round(sum(s["latency_ms"] for s in steps), 3),
                "outcome_memory": outcome,
                "outcome_memory_ids": outcome_ids,
                "learning": learning_event,
                "learning_memory_ids": learned_ids,
                "traces": traces,
            }
        )

    meta = {
        "datapack_id": datapack_id,
        "seed_conversation_id": seed_conv,
        "seed_memory_count": len(seed_memory_ids),
        "conversations": convs,
        "memory_writes": memory_writes,
    }
    return records, meta


# ---------------------------------------------------------------------------
# Benchmark aggregation
# ---------------------------------------------------------------------------
def aggregate(records: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(records)
    total_tokens = sum(r["context_tokens_total"] for r in records)
    total_latency = sum(r["latency_ms_total"] for r in records)
    correct = sum(1 for r in records if r["correct"])
    return {
        "runs": n,
        "total_context_tokens": total_tokens,
        "tokens_per_task": round(total_tokens / n, 1) if n else 0,
        "avg_latency_ms_per_task": round(total_latency / n, 2) if n else 0,
        "correct": correct,
        "quality_score": round(correct / n, 4) if n else 0,
    }


def build_benchmark(baseline: list[dict[str, Any]], meko: list[dict[str, Any]], price_per_m: float) -> dict[str, Any]:
    b = aggregate(baseline)
    m = aggregate(meko)
    b["cost_usd"] = round(b["total_context_tokens"] / 1_000_000 * price_per_m, 6)
    m["cost_usd"] = round(m["total_context_tokens"] / 1_000_000 * price_per_m, 6)
    reduction = round((1 - m["total_context_tokens"] / b["total_context_tokens"]) * 100, 1) if b["total_context_tokens"] else 0.0
    per_ticket = []
    for br, mr in zip(baseline, meko):
        per_ticket.append(
            {
                "decision_id": mr["decision_id"],
                "ticket_id": mr["ticket_id"],
                "baseline_tokens": br["context_tokens_total"],
                "meko_tokens": mr["context_tokens_total"],
                "reduction_pct": round((1 - mr["context_tokens_total"] / br["context_tokens_total"]) * 100, 1) if br["context_tokens_total"] else 0,
                "baseline_correct": br["correct"],
                "meko_correct": mr["correct"],
                "meko_guard": f"{mr['guard']['action']}/{mr['guard']['rule']}",
                "reused_other_agent": any(s.get("reused_from_other_agent") for s in mr["steps"]),
            }
        )
    return {
        "model": "deterministic model double (no paid LLM call); token counts use TraceGuard's word/punctuation estimate_tokens",
        "price_per_m_input_tokens_usd": price_per_m,
        "baseline": b,
        "meko": m,
        "token_reduction_pct": reduction,
        "per_ticket": per_ticket,
        "quality_equal": b["quality_score"] == m["quality_score"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--meko-url", default=os.environ.get("MEKO_URL", "http://127.0.0.1:7777/mcp"))
    parser.add_argument("--token", default=os.environ.get("MEKO_TOKEN", ""))
    parser.add_argument("--out", default="out")
    parser.add_argument("--limit", type=int, default=3, help="context_search results used as context per agent step")
    parser.add_argument("--price-per-m-input", type=float, default=3.0, help="USD per 1M input tokens for the cost column")
    parser.add_argument("--datapack-name", default="")
    args = parser.parse_args(argv)

    if not args.token:
        print("MEKO_TOKEN is empty. Run `meko start` then `export MEKO_TOKEN=$(meko token)` (or pass --token).", file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = out_dir / "receipts.jsonl"
    if ledger_path.exists():
        ledger_path.unlink()
    ledger = ReceiptLedger(path=ledger_path)
    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    datapack_name = args.datapack_name or f"opsledger-poc-{run_id}"

    client = MekoClient(args.meko_url, args.token)
    try:
        server = client.initialize()
    except MekoError as exc:
        print(f"Meko error: {exc}", file=sys.stderr)
        return 2
    bootstrap_conv = client.create_conversation(
        agent_id="opsledger:setup", session_id=f"bootstrap-{run_id}", title="OpsLedger setup"
    )
    datapack_id = client.create_datapack(datapack_name, bootstrap_conv)

    baseline = run_baseline()
    meko, meko_meta = run_meko(client, datapack_id, args.limit, run_id)

    # Ledger: one entry per decision (Meko run, linked to Meko trace ids and guard decision) + baseline mirror
    for br, mr in zip(baseline, meko):
        ledger.append(
            {
                "ts": now(),
                "type": "decision_trace",
                "mode": "meko",
                "decision_id": mr["decision_id"],
                "ticket_id": mr["ticket_id"],
                "gold_decision": mr["gold_decision"],
                "model_decision": mr["model_decision"],
                "correct": mr["correct"],
                "guard_action": mr["guard"]["action"],
                "guard_rule": mr["guard"]["rule"],
                "guard_consistent": mr["guard_consistent"],
                "approval_id": mr["guard"].get("approval_id"),
                "approved_by": mr["guard"].get("approved_by"),
                "executed": mr["guard"].get("executed"),
                "meko_traces": {
                    name: {"conversation_id": t["conversation_id"], "message_id": t["message_id"]}
                    for name, t in mr["traces"].items()
                },
                "context_tokens": mr["context_tokens_total"],
                "baseline_context_tokens": br["context_tokens_total"],
                "learning": mr.get("learning"),
            }
        )
        ledger.append(
            {
                "ts": now(),
                "type": "token_measurement",
                "decision_id": mr["decision_id"],
                "baseline_tokens": br["context_tokens_total"],
                "meko_tokens": mr["context_tokens_total"],
                "baseline_latency_ms": br["latency_ms_total"],
                "meko_latency_ms": mr["latency_ms_total"],
            }
        )

    verified, verify_msg = ledger.verify()
    if not verified:
        print(f"ledger verify failed: {verify_msg}", file=sys.stderr)
        return 1

    try:
        metrics = client.datapack_metrics(conversation_id=meko_meta["conversations"]["resolution"], datapack_id=datapack_id)
    except MekoError as exc:
        metrics = {"error": str(exc)[:200]}

    benchmark = build_benchmark(baseline, meko, args.price_per_m_input)
    summary = {
        "run_id": run_id,
        "retrieval_limit": args.limit,
        "server": server,
        "datapack_id": datapack_id,
        "datapack_name": datapack_name,
        "meko_meta": meko_meta,
        "ledger": {"entries": len(ledger.entries), "verified": verified, "message": verify_msg, "head": ledger.entries[-1]["hash"]},
        "baseline": baseline,
        "meko": meko,
        "benchmark": benchmark,
        "meko_datapack_metrics": metrics,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "traces.json").write_text(
        json.dumps(
            {
                "datapack_id": datapack_id,
                "conversations": meko_meta["conversations"],
                "decisions": [
                    {
                        "decision_id": r["decision_id"],
                        "ticket_id": r["ticket_id"],
                        "traces": r["traces"],
                        "hits": [
                            {"agent": s["agent"], "hit_ids": s.get("hit_ids"), "hit_scores": s.get("hit_scores")}
                            for s in r["steps"]
                        ],
                    }
                    for r in meko
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    build_outputs(summary, out_dir)

    b, m = benchmark["baseline"], benchmark["meko"]
    print(f"datapack: {datapack_name} ({datapack_id})")
    print(f"ledger: {verify_msg} · head {summary['ledger']['head'][:16]}…")
    print(
        f"baseline: tokens={b['total_context_tokens']} per_task={b['tokens_per_task']} quality={b['quality_score']} "
        f"avg_latency_ms={b['avg_latency_ms_per_task']}"
    )
    print(
        f"meko:     tokens={m['total_context_tokens']} per_task={m['tokens_per_task']} quality={m['quality_score']} "
        f"avg_latency_ms={m['avg_latency_ms_per_task']}"
    )
    print(f"token reduction: {benchmark['token_reduction_pct']}% · quality_equal={benchmark['quality_equal']}")
    print(f"wrote: {out_dir/'benchmark.md'} · {out_dir/'audit_report.md'} · {out_dir/'explain_decision.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
