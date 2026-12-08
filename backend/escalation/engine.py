"""Escalation logic: sentiment scoring, trigger rules, frustration tracking, and structured handoff."""

from dataclasses import dataclass, field
import re
from typing import Any, Optional
from sqlalchemy.orm import Session

from backend.auth import parse_order_id
from backend.config import settings
from backend.models import Conversation, Customer, Message, Order


NEGATIVE_WORDS = {
    "angry": -0.6,
    "furious": -0.8,
    "outraged": -0.8,
    "terrible": -0.6,
    "horrible": -0.7,
    "awful": -0.6,
    "worst": -0.7,
    "useless": -0.6,
    "pathetic": -0.7,
    "ridiculous": -0.5,
    "unacceptable": -0.6,
    "scam": -0.8,
    "fraud": -0.8,
    "ripoff": -0.7,
    "hate": -0.6,
    "frustrated": -0.5,
    "annoyed": -0.4,
    "disappointed": -0.4,
    "stupid": -0.6,
    "incompetent": -0.7,
    "trash": -0.6,
    "garbage": -0.6,
    "lied": -0.7,
    "cheat": -0.7,
}

POSITIVE_WORDS = {
    "thanks": 0.4,
    "thank": 0.4,
    "great": 0.4,
    "awesome": 0.5,
    "helpful": 0.4,
    "love": 0.5,
    "perfect": 0.5,
    "appreciate": 0.4,
    "good": 0.3,
}

HUMAN_REQUEST_PATTERNS = [
    r"\btalk to (?:a |an )?(?:human|person|agent|representative|manager|supervisor)\b",
    r"\bspeak (?:to|with) (?:a |an )?(?:human|person|agent|representative|manager|supervisor)\b",
    r"\bconnect me (?:to|with) (?:a )?(?:human|agent|support|specialist|person)\b",
    r"\breal (?:human|person)\b",
    r"\bhuman (?:agent|support|representative)\b",
    r"\bescalate\b",
    r"\btransfer me\b",
]

REFUND_PATTERNS = [
    r"\brefund\b",
    r"\bmoney back\b",
    r"\breimburse\b",
    r"\bcredit back\b",
]

PAYMENT_DISPUTE_PATTERNS = [
    r"\bpayment fail(?:ed|ure)?\b",
    r"\bcard declined\b",
    r"\bcharged twice\b",
    r"\bdouble charge\b",
    r"\bduplicate charge\b",
    r"\bbilling error\b",
    r"\bovercharged\b",
]

FRAUD_PATTERNS = [
    r"\bfraud\b",
    r"\bchargeback\b",
    r"\bunauthorized charge\b",
    r"\bstolen card\b",
    r"\bscam\b",
]

DAMAGED_WRONG_PATTERNS = [
    r"\bdamaged\b",
    r"\bbroken\b",
    r"\bcracked\b",
    r"\bshattered\b",
    r"\bdented\b",
    r"\bdefective\b",
    r"\bdead on arrival\b",
    r"\bwrong item\b",
    r"\bwrong product\b",
    r"\bmissing item\b",
    r"\bempty box\b",
]

LEGAL_THREAT_PATTERNS = [
    r"\blawyer\b",
    r"\battorney\b",
    r"\bsue\b",
    r"\blawsuit\b",
    r"\bsmall claims\b",
    r"\blegal action\b",
    r"\bftc\b",
    r"\bconsumer protection\b",
]

DISALLOWED_EXCEPTION_PATTERNS = [
    r"\bexception to (?:the )?policy\b",
    r"\boverride (?:the )?policy\b",
    r"\bmake an exception\b",
    r"\bwaive (?:the )?(?:window|policy|fee)\b",
    r"\bdiscount\b",
    r"\blower the price\b",
    r"\bchange the price\b",
    r"\bprice match\b",
]


@dataclass
class EscalationDecision:
    should_escalate: bool
    reason: str = ""
    urgency: str = "medium"
    triggers: list[str] = field(default_factory=list)
    sentiment_score: float = 0.0
    frustration_turns: int = 0


def score_sentiment(text: str) -> float:
    """Compute a deterministic sentiment score in [-1.0, 1.0]."""
    cleaned = (text or "").strip()
    if not cleaned:
        return 0.0

    lower = cleaned.lower()
    tokens = re.findall(r"[a-z']+", lower)
    score = 0.0
    for tok in tokens:
        if tok in NEGATIVE_WORDS:
            score += NEGATIVE_WORDS[tok]
        elif tok in POSITIVE_WORDS:
            score += POSITIVE_WORDS[tok]

    # ALL-CAPS shouting and multiple exclamation marks increase negative intensity
    alpha_chars = [c for c in cleaned if c.isalpha()]
    if len(alpha_chars) >= 10:
        upper_ratio = sum(1 for c in alpha_chars if c.isupper()) / len(alpha_chars)
        if upper_ratio > 0.65:
            score -= 0.35

    if cleaned.count("!") >= 2 and score <= 0:
        score -= 0.2

    return max(-1.0, min(1.0, round(score, 3)))


def _matches_any(text: str, patterns: list[str]) -> bool:
    return any(re.search(p, text, flags=re.IGNORECASE) for p in patterns)


def count_frustration_turns(db: Session, conversation_id: Optional[int], current_message: str) -> int:
    """Count repeated questions or negative/unresolved customer turns in the conversation."""
    if not conversation_id:
        return 0

    past_customer_msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id, Message.role == "customer")
        .order_by(Message.created_at.asc())
        .all()
    )
    if not past_customer_msgs:
        return 0

    frustration = 0
    norm_current = set(re.findall(r"[a-z0-9]{3,}", current_message.lower()))
    for msg in past_customer_msgs:
        s = score_sentiment(msg.content)
        if s <= -0.3:
            frustration += 1
        elif norm_current:
            norm_past = set(re.findall(r"[a-z0-9]{3,}", msg.content.lower()))
            if norm_past and len(norm_current & norm_past) / max(len(norm_current), 1) >= 0.65:
                frustration += 1

    # Also count if there are >= 3 prior turns and customer still expresses dissatisfaction
    if len(past_customer_msgs) >= settings.frustration_turn_threshold - 1 and score_sentiment(current_message) < 0:
        frustration = max(frustration + 1, settings.frustration_turn_threshold)
    elif len(past_customer_msgs) >= settings.frustration_turn_threshold and (
        "still" in current_message.lower() or "again" in current_message.lower() or "not helping" in current_message.lower()
    ):
        frustration = max(frustration + 1, settings.frustration_turn_threshold)

    return frustration


def extract_mentioned_order(db: Session, customer_id: int, text: str) -> Optional[Order]:
    """Find an order owned by customer_id mentioned in text (e.g., #1001)."""
    matches = re.findall(r"(?:#|ord-|order\s*#?)(\d{3,6})\b|\b(1\d{3})\b", text, flags=re.IGNORECASE)
    for g1, g2 in matches:
        raw = g1 or g2
        oid = parse_order_id(raw)
        if oid is not None:
            order = db.query(Order).filter(Order.id == oid, Order.customer_id == customer_id).first()
            if order:
                return order
    return None


def evaluate_pre_turn_escalation(
    db: Session,
    customer_id: int,
    conversation_id: Optional[int],
    user_message: str,
) -> EscalationDecision:
    """Evaluate all rule-based, sentiment, frustration, and policy-boundary escalation triggers."""
    triggers: list[str] = []
    urgency = "medium"
    reasons: list[str] = []

    sentiment = score_sentiment(user_message)
    frustration_turns = count_frustration_turns(db, conversation_id, user_message)

    if _matches_any(user_message, HUMAN_REQUEST_PATTERNS):
        triggers.append("explicit_human_request")
        reasons.append("Customer explicitly requested a human agent")
        urgency = "high"

    if _matches_any(user_message, LEGAL_THREAT_PATTERNS):
        triggers.append("legal_threat")
        reasons.append("Legal action or attorney threat detected")
        urgency = "urgent"

    if _matches_any(user_message, FRAUD_PATTERNS):
        triggers.append("fraud_or_chargeback")
        reasons.append("Fraud or chargeback concern detected")
        urgency = "urgent"

    if _matches_any(user_message, PAYMENT_DISPUTE_PATTERNS):
        triggers.append("payment_failure_or_dispute")
        reasons.append("Payment failure or duplicate charge reported")
        urgency = "high"

    if _matches_any(user_message, DAMAGED_WRONG_PATTERNS):
        triggers.append("damaged_or_wrong_item")
        reasons.append("Damaged, defective, or wrong item reported")
        urgency = "high"

    if _matches_any(user_message, REFUND_PATTERNS):
        triggers.append("refund_request")
        reasons.append("Refund request requires human billing approval")
        if urgency == "medium":
            urgency = "high"

    if _matches_any(user_message, DISALLOWED_EXCEPTION_PATTERNS):
        triggers.append("policy_exception_or_pricing")
        reasons.append("Policy exception or price/discount override requested")
        if urgency == "medium":
            urgency = "high"

    if sentiment <= settings.negative_sentiment_threshold:
        triggers.append("negative_sentiment")
        reasons.append(f"Negative sentiment detected (score {sentiment:.2f})")
        if urgency == "medium":
            urgency = "high"

    if frustration_turns >= settings.frustration_turn_threshold:
        triggers.append("repeated_frustration")
        reasons.append(f"Repeated unresolved turns / frustration ({frustration_turns} turns)")
        if urgency == "medium":
            urgency = "high"

    # High-value order check when requesting return/issue/dispute help (allow read-only tracking & deterministic cancel status check)
    mentioned_order = extract_mentioned_order(db, customer_id, user_message)
    if mentioned_order and mentioned_order.total > settings.high_value_order_threshold:
        is_allowed_routine = bool(
            re.search(r"\b(track|where is|status|eta|when will|cancel)\b", user_message, flags=re.IGNORECASE)
            and not _matches_any(
                user_message,
                REFUND_PATTERNS + DAMAGED_WRONG_PATTERNS + FRAUD_PATTERNS + PAYMENT_DISPUTE_PATTERNS + [r"\breturn\b", r"\bissue\b", r"\bproblem\b"],
            )
        )
        if not is_allowed_routine:
            triggers.append("high_value_order")
            reasons.append(
                f"High-value Order #{mentioned_order.id} (${mentioned_order.total:,.2f} > ${settings.high_value_order_threshold:,.0f} threshold)"
            )
            urgency = "urgent" if urgency == "urgent" else "high"

    if triggers:
        return EscalationDecision(
            should_escalate=True,
            reason="; ".join(reasons),
            urgency=urgency,
            triggers=triggers,
            sentiment_score=sentiment,
            frustration_turns=frustration_turns,
        )

    return EscalationDecision(
        should_escalate=False,
        sentiment_score=sentiment,
        frustration_turns=frustration_turns,
    )


def evaluate_post_turn_escalation(
    tool_calls: list[dict[str, Any]],
    agent_reply: str,
    low_confidence: bool = False,
) -> Optional[EscalationDecision]:
    """Check tool errors or low-confidence responses after agent tool execution."""
    tool_errors = [tc for tc in tool_calls if not tc.get("result", {}).get("ok", True)]
    if len(tool_errors) >= 2:
        return EscalationDecision(
            should_escalate=True,
            reason="Repeated tool execution errors prevented resolving the request.",
            urgency="high",
            triggers=["repeated_tool_errors"],
        )

    # Check if high-value return was blocked by tool guardrail
    for tc in tool_calls:
        if tc.get("result", {}).get("error") == "HIGH_VALUE_REQUIRES_ESCALATION":
            return EscalationDecision(
                should_escalate=True,
                reason=tc["result"].get("message", "High-value order return requires specialist sign-off."),
                urgency="high",
                triggers=["high_value_order"],
            )

    low_conf_phrases = (
        "i cannot find",
        "couldn't find",
        "not found in our database",
        "don't have that information",
        "unable to answer",
        "escalating to a human",
    )
    if low_confidence or any(p in (agent_reply or "").lower() for p in low_conf_phrases):
        return EscalationDecision(
            should_escalate=True,
            reason="Low confidence / answer not available in VoltKart database after tool checks.",
            urgency="medium",
            triggers=["low_confidence_not_in_db"],
        )

    return None


def build_handoff_summary(
    db: Session,
    customer: Customer,
    conversation_id: Optional[int],
    user_message: str,
    decision: EscalationDecision,
    tool_calls: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate a structured handoff summary for the Admin Dashboard and Ticket audit."""
    recent_orders = (
        db.query(Order)
        .filter(Order.customer_id == customer.id)
        .order_by(Order.placed_at.desc())
        .limit(3)
        .all()
    )
    mentioned_order = extract_mentioned_order(db, customer.id, user_message)
    order_context = [
        {
            "order_id": o.id,
            "status": o.status,
            "total": round(o.total, 2),
            "tracking_no": o.tracking_no,
        }
        for o in ([mentioned_order] if mentioned_order else recent_orders)
    ]

    tried = [f"{tc['tool_name']}({tc.get('arguments', {})})" for tc in tool_calls] or ["Pre-turn policy/intent triage"]
    results_brief = [
        {
            "tool": tc["tool_name"],
            "ok": tc.get("result", {}).get("ok", True),
            "error": tc.get("result", {}).get("error"),
        }
        for tc in tool_calls
    ]

    next_action_map = {
        "refund_request": "Review eligibility/payment ledger and process approved refund or store credit.",
        "damaged_or_wrong_item": "Verify damage claim/photo and issue prepaid return + expedited replacement.",
        "fraud_or_chargeback": "Lock/audit billing transaction immediately and coordinate with Fraud & Billing Desk.",
        "legal_threat": "Route immediately to Senior Escalations & Legal Compliance Lead.",
        "payment_failure_or_dispute": "Inspect gateway settlement logs for duplicate/failed charge.",
        "high_value_order": "Perform high-value insured order verification and specialist sign-off.",
        "policy_exception_or_pricing": "Evaluate customer tier/history for discretionary goodwill exception.",
        "explicit_human_request": "Connect with customer directly to resolve inquiry.",
        "low_confidence_not_in_db": "Answer specialized question not covered in FAQ/Catalog DB.",
    }
    recommended_next_action = next_action_map.get(
        decision.triggers[0] if decision.triggers else "",
        "Review transcript and follow up with customer.",
    )

    handoff = {
        "customer": {
            "id": customer.id,
            "name": customer.name,
            "email": customer.email,
            "tier": customer.tier,
        },
        "order_context": order_context,
        "issue": user_message,
        "triggers": decision.triggers,
        "what_agent_tried": tried,
        "tool_results": results_brief,
        "sentiment_score": decision.sentiment_score,
        "frustration_turns": decision.frustration_turns,
        "recommended_next_action": recommended_next_action,
        "priority": decision.urgency,
        "conversation_id": conversation_id,
    }
    return handoff


def format_handoff_text(handoff: dict[str, Any]) -> str:
    """Format structured handoff dict into readable text for ticket description."""
    cust = handoff["customer"]
    orders_str = ", ".join(
        f"#{o['order_id']} ({o['status']}, ${o['total']})" for o in handoff.get("order_context", [])
    ) or "None"
    return (
        f"Customer: {cust['name']} ({cust['email']}, tier={cust['tier']})\n"
        f"Order Context: {orders_str}\n"
        f"Issue: {handoff['issue']}\n"
        f"Triggers: {', '.join(handoff.get('triggers', []))}\n"
        f"Agent Tried: {', '.join(handoff.get('what_agent_tried', []))}\n"
        f"Sentiment: {handoff.get('sentiment_score', 0.0)} | Priority: {handoff.get('priority', 'high')}\n"
        f"Recommended Next Action: {handoff.get('recommended_next_action')}"
    )
