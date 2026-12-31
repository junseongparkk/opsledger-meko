"""Unit tests for the ContextCon PoC (no Meko server needed)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from audit_report import build_outputs
from data import TICKETS, Ticket, decide_with_context, estimate_tokens, missing_groups
from guard import RefundGuard
from ledger import ReceiptLedger
from run_poc import extract_hits, guard_consistent, guard_outcome


class TokenTests(unittest.TestCase):
    def test_estimate_tokens_is_deterministic(self) -> None:
        text = "Refund policy: refunds over $50 require manager approval!"
        self.assertEqual(estimate_tokens(text), estimate_tokens(text))
        self.assertGreater(estimate_tokens(text), 5)

    def test_dict_serialises(self) -> None:
        self.assertGreater(estimate_tokens({"a": [1, 2]}), 0)


class DeciderTests(unittest.TestCase):
    def test_ticket_policy_fact_gives_gold(self) -> None:
        ticket = TICKETS[0]  # T-001 hold_refund
        result = decide_with_context(ticket, "Refund policy: refunds over $50 require manager approval.")
        self.assertEqual(result["decision"], "hold_refund")
        self.assertTrue(result["facts_found"])

    def test_missing_fact_escalates(self) -> None:
        ticket = TICKETS[0]
        result = decide_with_context(ticket, "Shipping carrier picks up at 15:00.")
        self.assertEqual(result["decision"], "escalate_insufficient_context")
        self.assertFalse(result["facts_found"])

    def test_3ds_needs_both_groups(self) -> None:
        ticket = next(t for t in TICKETS if t.ticket_id == "T-004")
        self.assertFalse(decide_with_context(ticket, "3DS timeout happened")["facts_found"])
        self.assertTrue(decide_with_context(ticket, "3DS timeout; retry v2.14")["facts_found"])

    def test_wrong_item_rule_required_for_t012(self) -> None:
        t12 = next(t for t in TICKETS if t.ticket_id == "T-012")
        self.assertEqual(decide_with_context(t12, "Wrong item policy: refund the full order total.")["decision"], "allow_refund")
        self.assertFalse(decide_with_context(t12, "Refund policy: refunds over $50 need manager approval.")["facts_found"])
        self.assertTrue(missing_groups(t12, ""))


class GuardTests(unittest.TestCase):
    def test_allow_under_threshold(self) -> None:
        g = RefundGuard()
        d = g.evaluate(Ticket("T-x", "Order A-2001 ($20) damaged. refund $20", "refund", 20, 20))
        self.assertEqual(d.action, "allow")
        self.assertEqual(d.rule, "allowed")

    def test_hold_over_threshold_and_approve(self) -> None:
        g = RefundGuard()
        ticket = Ticket("T-y", "Order A-2002 ($120) damaged. refund $120", "refund", 120, 120)
        d = g.evaluate(ticket)
        self.assertEqual(d.action, "hold")
        self.assertEqual(d.rule, "refund_over_limit")
        approved = g.approve(d.approval_id, by="manager")
        self.assertEqual(approved.rule, "approval_approved")
        self.assertEqual(approved.action, "allow")

    def test_deny_over_total(self) -> None:
        g = RefundGuard()
        d = g.evaluate(Ticket("T-z", "Order A-2003 ($120) refund $140", "refund", 140, 120))
        self.assertEqual(d.action, "deny")
        self.assertEqual(d.rule, "refund_exceeds_order")

    def test_deny_repeated_refund(self) -> None:
        g = RefundGuard()
        t1 = Ticket("T-1", "Order A-2004 ($35) refund $35", "refund", 35, 35)
        g.evaluate(t1)
        g.record_execution(t1)
        d = g.evaluate(Ticket("T-2", "Order A-2004 ($35) refund $25", "refund", 25, 35))
        self.assertEqual(d.action, "deny")
        self.assertEqual(d.rule, "repeated_refund")

    def test_decline(self) -> None:
        g = RefundGuard()
        d = g.evaluate(Ticket("T-a", "Order A-2005 ($120) refund $120", "refund", 120, 120))
        declined = g.decline(d.approval_id, by="manager")
        self.assertEqual(declined.rule, "approval_declined")
        self.assertEqual(declined.action, "deny")


class GuardOutcomeTests(unittest.TestCase):
    def test_hold_auto_approved_and_consistent(self) -> None:
        ticket = next(t for t in TICKETS if t.ticket_id == "T-001")
        g = RefundGuard()
        rec = guard_outcome(ticket, g)
        self.assertEqual(rec["action"], "hold")
        self.assertTrue(rec["executed"])
        self.assertEqual(rec["approval_action"], "allow")
        self.assertTrue(guard_consistent(ticket, rec))

    def test_deny_consistent_for_over_total(self) -> None:
        ticket = next(t for t in TICKETS if t.ticket_id == "T-008")
        rec = guard_outcome(ticket, RefundGuard())
        self.assertEqual(rec["rule"], "refund_exceeds_order")
        self.assertFalse(rec["executed"])
        self.assertTrue(guard_consistent(ticket, rec))


class LedgerTests(unittest.TestCase):
    def test_chain_and_tamper(self) -> None:
        ledger = ReceiptLedger()
        ledger.append({"type": "a", "v": 1})
        ledger.append({"type": "b", "v": 2})
        ok, msg = ledger.verify()
        self.assertTrue(ok, msg)
        ledger.entries[1]["v"] = 999
        ok, msg = ledger.verify()
        self.assertFalse(ok)
        self.assertIn("hash mismatch", msg)


class ExtractHitsTests(unittest.TestCase):
    def test_extract_memory_bucket(self) -> None:
        sample = {
            "results": {
                "memory": [
                    {"id": "m1", "memory": "Refund policy...", "score": 0.8, "agent_id": "opsledger:seed"},
                    {"id": "m2", "memory": "Outcome...", "score": 0.4, "metadata": {"meko_agent_id": "opsledger:resolution"}},
                ],
                "knowledge_base": [],
            }
        }
        hits = extract_hits(sample)
        self.assertEqual(len(hits), 2)
        self.assertEqual(hits[1]["agent_id"], "opsledger:resolution")

    def test_extract_handles_empty(self) -> None:
        self.assertEqual(extract_hits({"results": {}}), [])


class AuditOutputTests(unittest.TestCase):
    def _summary(self) -> dict:
        traces = {name: {"conversation_id": f"conv-{name}", "message_id": f"msg-{name}", "agent_id": f"opsledger:{name}"} for name in ("triage", "policy", "resolution")}
        record = {
            "decision_id": "D-001",
            "ticket_id": "T-001",
            "ticket_text": "<script>alert(1)</script> damaged mug refund $120",
            "kind": "refund",
            "gold_decision": "hold_refund",
            "model_decision": "hold_refund",
            "correct": True,
            "guard": {"action": "hold", "rule": "refund_over_limit", "error_type": None, "approval_id": "apl_1", "approved_by": "ops-manager (demo)", "executed": True, "approval_action": "allow"},
            "guard_consistent": True,
            "steps": [
                {"agent": "triage", "context_tokens": 100, "latency_ms": 1.0, "hits": 5, "hit_ids": ["a", "b"], "hit_scores": [0.9, 0.8], "reused_from_other_agent": False},
                {"agent": "policy", "context_tokens": 100, "latency_ms": 1.0, "hits": 5, "hit_ids": ["a"], "hit_scores": [0.9], "reused_from_other_agent": True},
                {"agent": "resolution", "context_tokens": 120, "latency_ms": 1.0, "hits": 5, "hit_ids": ["a"], "hit_scores": [0.9], "reused_from_other_agent": True},
            ],
            "context_tokens_total": 320,
            "latency_ms_total": 3.0,
            "outcome_memory": "Outcome T-001: A-1001 refund $120 approved and paid.",
            "learning": None,
            "traces": traces,
        }
        base = dict(record, guard={"action": "hold", "rule": "refund_over_limit", "approval_id": "apl_1", "approved_by": "ops-manager (demo)", "executed": True, "approval_action": "allow"}, context_tokens_total=2900, traces=None)
        bench = {
            "model": "double",
            "price_per_m_input_tokens_usd": 3.0,
            "baseline": {"runs": 1, "total_context_tokens": 2900, "tokens_per_task": 2900.0, "avg_latency_ms_per_task": 0.2, "correct": 1, "quality_score": 1.0, "cost_usd": 0.0087},
            "meko": {"runs": 1, "total_context_tokens": 320, "tokens_per_task": 320.0, "avg_latency_ms_per_task": 60.0, "correct": 1, "quality_score": 1.0, "cost_usd": 0.00096},
            "token_reduction_pct": 89.0,
            "per_ticket": [{"decision_id": "D-001", "ticket_id": "T-001", "baseline_tokens": 2900, "meko_tokens": 320, "reduction_pct": 89.0, "baseline_correct": True, "meko_correct": True, "meko_guard": "hold/approval_approved", "reused_other_agent": True}],
            "quality_equal": True,
        }
        return {
            "run_id": "test",
            "retrieval_limit": 5,
            "server": {"name": "Meko", "version": "test"},
            "datapack_id": "dp-1",
            "datapack_name": "dp",
            "ledger": {"entries": 2, "verified": True, "message": "OK", "head": "ab" * 32},
            "baseline": [base],
            "meko": [record],
            "benchmark": bench,
        }

    def test_outputs_written_and_escaped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            build_outputs(self._summary(), out)
            for name in ("benchmark.json", "benchmark.md", "audit_report.md", "explain_decision.html"):
                self.assertTrue((out / name).exists(), name)
            html_text = (out / "explain_decision.html").read_text(encoding="utf-8")
            self.assertNotIn("<script>alert(1)</script>", html_text)
            self.assertIn("&lt;script&gt;", html_text)
            self.assertIn("top 5", html_text)


if __name__ == "__main__":
    unittest.main()
