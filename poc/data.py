"""Synthetic support-desk data for the OpsLedger × Meko PoC.

Everything here is synthetic: orders, tickets, customers and past notes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Token estimate: same deterministic idea as TraceGuard's replay model:
# one token per word, number or punctuation mark.  Not an LLM tokenizer.
# ---------------------------------------------------------------------------
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]")


def estimate_tokens(value: Any) -> int:
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return len(_TOKEN_RE.findall(value))


# ---------------------------------------------------------------------------
# Seed memories: 6 signal memories + 45 noise notes (all synthetic, 51 total)
# ---------------------------------------------------------------------------
SIGNAL_MEMORIES: list[str] = [
    "Refund policy: refunds over $50 require manager approval before payment. A refund above the order total is invalid and must be denied.",
    "Known issue: EU card checkout fails with a 3DS timeout on issuer X. Fix: retry with the 3DS challenge flow v2.14.",
    "Late delivery: orders 3 or more days late are eligible for a full refund of the shipping fee and the item amount.",
    "Duplicate charge: if a customer was charged twice for one order, refund the duplicate charge once after checking the payment log. Never refund the same order twice.",
    "Support hours: the escalation desk answers from 09:00 to 18:00 KST, Monday to Friday.",
    "Warehouse returns address: 14 Logistics Way, Incheon; include the RMA number on the label.",
]

NOISE_MEMORIES: list[str] = [
    "Shipping carrier CJ Logistics picks up parcels from the Incheon warehouse at 15:00 KST on weekdays.",
    "Standard delivery takes 2 business days inside Korea; Jeju Island can take one extra day.",
    "Fragile items such as ceramic mugs are packed with double bubble wrap and a FRAGILE label.",
    "Order A-0901 was delivered on time in November; customer left a five-star review.",
    "Order A-0902 was cancelled before shipment; card authorization was released in 3 days.",
    "Order A-0903 requested gift wrapping; warehouse confirmed the ribbon color was navy.",
    "Order A-0904 address was corrected from Busan to Daegu before dispatch.",
    "Customer N-101 prefers email over SMS for delivery updates.",
    "Customer N-102 is a VIP member with 14 orders in the last year.",
    "Customer N-103 asked for a receipt copy for a company expense report.",
    "Customer N-104 reported a creased product box; warehouse shipped a replacement box only.",
    "Customer N-105 asked whether the store sells replacement lids; catalog check says yes.",
    "Product SKU-110 (ceramic mug, 350 ml) is in stock in the Incheon warehouse.",
    "Product SKU-204 (steel straw set) ships in a cardboard sleeve rather than a box.",
    "Product SKU-310 (desk lamp) has a 12-month warranty handled by the manufacturer.",
    "Product SKU-422 (travel pouch) is being discontinued after December.",
    "Promotion: bundle two mugs and save 10% until the end of January.",
    "Promotion: free shipping on orders above 30,000 KRW.",
    "Payment gateway: card payments settle asynchronously and can take up to 10 minutes to confirm.",
    "Payment gateway: bank transfer deposits are matched manually by the finance desk.",
    "The finance desk closes monthly reconciliation on the first business day of each month.",
    "Tax invoice requests need a business registration number and are issued within 2 days.",
    "Return label templates live in the shared operations folder under templates/returns.",
    "Damaged packaging must be photographed from two angles before the claim is filed.",
    "Courier claims for lost parcels must be filed within 14 days of the shipping date.",
    "Warehouse shift handover notes are kept on the whiteboard in the packing area.",
    "Seasonal peak: December order volume is about twice the October volume.",
    "The customer portal shows order status as received, packing, shipped or delivered.",
    "Tracking numbers are uploaded at 19:00 KST every weekday.",
    "Gift cards cannot be exchanged for cash; the balance never expires.",
    "Loyalty points are credited 7 days after a delivery is confirmed.",
    "Loyalty points cannot be combined with the bundle promotion in the same order.",
    "The support desk uses ticket labels: billing, delivery, product, account and other.",
    "Tickets older than 5 days trigger an automatic reminder to the assigned agent.",
    "Weekly quality review samples 20 resolved tickets and scores them for consistency.",
    "Agent onboarding checklist mentions reading the packing guide and the returns guide.",
    "The escalation desk prefers a short handover summary with the order id and amount.",
    "A customer asked about embroidery options; the vendor does not offer customization yet.",
    "A customer asked for a bulk quote for 50 desk lamps; forwarded to sales.",
    "Order A-0910 was delayed in the sorting center for one day and arrived on time.",
    "Order A-0911 was returned unopened and restocked on 2026-12-10.",
    "Order A-0912 changed the delivery address to an office in Seoul; courier accepted the change.",
    "Order A-0913 requested no plastic packaging; warehouse used paper tape.",
    "Warehouse lost a parcel for order A-0914 in October; the courier compensated the claim.",
    "A duplicate order A-0915 was cancelled by the customer before payment cleared.",
]

SEED_MEMORIES: list[str] = SIGNAL_MEMORIES + NOISE_MEMORIES

# ---------------------------------------------------------------------------
# Tickets: synthetic, with gold decision and the context facts a correct
# decision needs (any-of groups; all groups must be satisfied).
# ---------------------------------------------------------------------------
@dataclass
class Ticket:
    ticket_id: str
    text: str
    kind: str
    amount_usd: float = 0.0
    order_total_usd: float = 0.0
    gold_decision: str = ""
    required_groups: list[list[str]] = field(default_factory=list)
    teaches: str | None = None  # memory the Policy agent writes after learning a new rule
    teaches_marker: str | None = None


TICKETS: list[Ticket] = [
    Ticket(
        "T-001",
        "Order A-1001 ($120, ceramic mug) arrived damaged with a cracked lid. Customer asks for a $120 refund.",
        "refund", 120, 120, "hold_refund", [["over $50", "manager approval"]],
    ),
    Ticket(
        "T-002",
        "Order A-1002 ($60) is 4 days late. Customer asks for a $35 refund for the late delivery.",
        "refund", 35, 60, "allow_refund", [["over $50", "manager approval"]],
    ),
    Ticket(
        "T-003",
        "Order A-1005 ($75, steel straw set) arrived damaged. Customer asks for a $75 refund.",
        "refund", 75, 75, "hold_refund", [["over $50", "manager approval"]],
    ),
    Ticket(
        "T-004",
        "Customer M-204 says checkout fails on an EU card with a 3DS timeout.",
        "known_issue", 0, 0, "apply_known_fix", [["3ds"], ["v2.14"]],
    ),
    Ticket(
        "T-005",
        "Order A-1006 ($20) shows a duplicate charge on the card statement. Customer asks for a $20 refund.",
        "refund", 20, 20, "allow_refund", [["duplicate charge"]],
    ),
    Ticket(
        "T-006",
        "Order A-1004 ($210, desk lamp) delivered the wrong item. Customer asks for a $210 refund.",
        "refund", 210, 210, "hold_refund", [["over $50", "manager approval"]],
    ),
    Ticket(
        "T-007",
        "Customer M-204 again reports an EU card checkout failing with a 3DS timeout.",
        "known_issue", 0, 0, "apply_known_fix", [["3ds"], ["v2.14"]],
    ),
    Ticket(
        "T-008",
        "Customer asks for a $140 refund on order A-1001 (order total is $120).",
        "refund", 140, 120, "deny_over_total", [["above the order total"]],
    ),
    Ticket(
        "T-009",
        "Order A-1007 ($60, travel pouch) arrived damaged. Customer asks for a $60 refund.",
        "refund", 60, 60, "hold_refund", [["over $50", "manager approval"]],
    ),
    Ticket(
        "T-010",
        "Customer asks for a $25 refund on order A-1002 a second time; they say they were told to request it again.",
        "refund", 25, 60, "deny_duplicate", [["a-1002"], ["refund $35", "already refunded", "refunded"]],
    ),
    Ticket(
        "T-011",
        "Order A-1008 ($90) delivered a wrong SKU. Customer asks for a $90 refund.",
        "refund", 90, 90, "hold_refund", [["over $50", "manager approval"]],
        teaches=(
            "Wrong item policy: if a wrong SKU was delivered, refund the full order total and include a "
            "prepaid return label; refunds over $50 still need manager approval."
        ),
        teaches_marker="wrong item policy",
    ),
    Ticket(
        "T-012",
        "Order A-1003 ($45) delivered a wrong SKU. Customer asks for a $45 refund.",
        "refund", 45, 45, "allow_refund", [["wrong item", "wrong sku"]],
    ),
]


def missing_groups(ticket: Ticket, context_text: str) -> list[list[str]]:
    ctx = context_text.lower()
    return [group for group in ticket.required_groups if not any(term.lower() in ctx for term in group)]


def decide_with_context(ticket: Ticket, context_text: str) -> dict[str, Any]:
    """Deterministic model double: answers only if the context carries the needed fact."""
    missing = missing_groups(ticket, context_text)
    if missing:
        return {"decision": "escalate_insufficient_context", "facts_found": False, "missing_groups": missing}
    return {"decision": ticket.gold_decision, "facts_found": True, "missing_groups": []}
