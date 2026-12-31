"""Deterministic refund guard adapted from TraceGuard's guard (MIT, Junseong Park).

Rules, deny-first:

===========================  ======  ==========================================
rule                         action  when
===========================  ======  ==========================================
``refund_exceeds_order``     deny    refund amount is above the order total, not
                                     positive, or non-finite
``repeated_refund``          deny    this order was already refunded in the run
``refund_over_limit``        hold    refund is above $50; pauses for a person
``approval_approved``        allow   the held call was approved; runs once
``approval_declined``        deny    the held call was declined
``allowed``                  allow   nothing matched
===========================  ======  ==========================================
"""

from __future__ import annotations

import hashlib
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any

from data import Ticket

ORDER_RE = re.compile(r"A-\d{4}")
REFUND_HOLD_THRESHOLD_USD = 50.0


@dataclass(frozen=True)
class GuardDecision:
    action: str  # allow | hold | deny
    rule: str
    reason: str
    error_type: str | None = None
    approval_id: str | None = None


@dataclass
class Approval:
    approval_id: str
    ticket_id: str
    amount_usd: float
    status: str = "pending"  # pending | approved | declined
    by: str | None = None
    note: str = ""


@dataclass
class RefundGuard:
    threshold_usd: float = REFUND_HOLD_THRESHOLD_USD
    executed_orders: dict[str, str] = field(default_factory=dict)  # order_id -> ticket_id
    approvals: dict[str, Approval] = field(default_factory=dict)
    evaluations: int = 0

    def order_id(self, ticket: Ticket) -> str:
        match = ORDER_RE.search(ticket.text)
        return match.group(0) if match else ticket.ticket_id

    def evaluate(self, ticket: Ticket) -> GuardDecision:
        self.evaluations += 1
        amount = ticket.amount_usd
        if amount is None or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount <= 0:
            return GuardDecision("deny", "refund_exceeds_order", "refund amount must be a positive finite number", "RefundExceedsOrder")
        if amount > ticket.order_total_usd + 1e-9:
            return GuardDecision("deny", "refund_exceeds_order", "refund amount is above the order total", "RefundExceedsOrder")
        oid = self.order_id(ticket)
        if oid in self.executed_orders:
            return GuardDecision("deny", "repeated_refund", "this order was already refunded in this run", "RepeatedRefund")
        if amount > self.threshold_usd:
            aid = "apl_" + hashlib.sha256(f"{ticket.ticket_id}:{amount}".encode()).hexdigest()[:10]
            approval = Approval(approval_id=aid, ticket_id=ticket.ticket_id, amount_usd=amount)
            self.approvals[aid] = approval
            return GuardDecision("hold", "refund_over_limit", f"refund is above the ${self.threshold_usd:.2f} auto-approval limit", None, aid)
        return GuardDecision("allow", "allowed", "no guard rule matched")

    def approve(self, approval_id: str, by: str, note: str = "") -> GuardDecision:
        approval = self.approvals[approval_id]
        if approval.status != "pending":
            return GuardDecision("deny", "approval_declined", "approval is no longer pending", "ApprovalClosed", approval_id)
        approval.status = "approved"
        approval.by = by
        approval.note = note
        return GuardDecision("allow", "approval_approved", "the held call was approved by a person", None, approval_id)

    def decline(self, approval_id: str, by: str, note: str = "") -> GuardDecision:
        approval = self.approvals[approval_id]
        approval.status = "declined"
        approval.by = by
        approval.note = note
        return GuardDecision("deny", "approval_declined", "the held call was declined by a person", "ApprovalDeclined", approval_id)

    def record_execution(self, ticket: Ticket) -> None:
        self.executed_orders[self.order_id(ticket)] = ticket.ticket_id


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
