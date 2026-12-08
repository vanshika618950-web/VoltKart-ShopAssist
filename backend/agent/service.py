"""Unified Chat Service: guardrails, history loading, Gemini/fallback execution, escalation, and summary."""

from datetime import datetime, timezone
import json
import logging
import re
from typing import Any, Optional
from sqlalchemy.orm import Session

from backend.agent.fallback_agent import run_fallback_turn
from backend.agent.gemini_client import AgentTurnOutput, run_gemini_turn
from backend.agent.prompts import build_system_prompt
from backend.config import settings
from backend.escalation.engine import (
    EscalationDecision,
    build_handoff_summary,
    evaluate_post_turn_escalation,
    evaluate_pre_turn_escalation,
    extract_mentioned_order,
    format_handoff_text,
)
from backend.models import Conversation, Customer, Message, Ticket
from backend.tools.registry import ToolContext, execute_tool
from backend.tools.write_tools import escalate_to_human

logger = logging.getLogger(__name__)

CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
CVV_RE = re.compile(r"\b(?:cvv|cvc|security code)\s*[:#]?\s*\d{3,4}\b", flags=re.IGNORECASE)
DISALLOWED_ADVICE_RE = re.compile(
    r"\b(?:medical advice|diagnose|prescription|dosage|legal opinion|draft a contract|tax evasion)\b",
    flags=re.IGNORECASE,
)


def _redact_sensitive_input(text: str) -> tuple[str, bool]:
    """Mask payment card numbers / CVVs so raw card details are never persisted or sent to LLMs."""
    has_card = bool(CARD_RE.search(text)) or bool(CVV_RE.search(text))
    if not has_card:
        return text, False
    masked = CARD_RE.sub("[REDACTED-CARD]", text)
    masked = CVV_RE.sub("[REDACTED-CVV]", masked)
    return masked, True


def _load_recent_customer_context(db: Session, customer_id: int, current_conv_id: int) -> str:
    """Summarize past closed/escalated conversations for continuity at start of chat."""
    past = (
        db.query(Conversation)
        .filter(Conversation.customer_id == customer_id, Conversation.id != current_conv_id)
        .order_by(Conversation.started_at.desc())
        .limit(3)
        .all()
    )
    if not past:
        return ""
    lines = []
    for c in past:
        summary = c.summary or f"Conversation #{c.id} ({c.status})"
        lines.append(f"- Conv #{c.id} [{c.status}]: {summary[:180]}")
    return "\n".join(lines)


def _extract_rich_cards(tool_calls: list[dict[str, Any]], handoff_summary: Optional[dict[str, Any]], ticket_id: Optional[int], user_message: str = "") -> list[dict[str, Any]]:
    """Build structured UI cards from verified tool outputs."""
    cards: list[dict[str, Any]] = []
    for tc in tool_calls:
        name = tc.get("tool_name")
        res = tc.get("result", {})
        if not res.get("ok"):
            continue
        if name == "get_order_status" and res.get("order"):
            cards.append({"type": "order", "data": res["order"]})
        elif name == "list_customer_orders" and res.get("orders"):
            for o in res["orders"][:3]:
                cards.append({"type": "order", "data": o})
        elif name == "search_products" and res.get("products"):
            products = res["products"]
            if "gaming" in user_message.lower():
                gaming_products = [
                    p for p in products
                    if (p.get("specs") or {}).get("gpu")
                ]
                products = gaming_products or products
            cards.append({"type": "products", "data": products[:4]})
        elif name == "get_product_details" and res.get("product"):
            cards.append({"type": "products", "data": [res["product"]]})
        elif name == "create_ticket" and res.get("ticket"):
            cards.append({"type": "ticket", "data": res["ticket"]})
        elif name in {"request_cancellation", "initiate_return_request"} and res.get("ticket_id"):
            cards.append({
                "type": "ticket",
                "data": {
                    "id": res["ticket_id"],
                    "status": "resolved" if name == "request_cancellation" else "open",
                    "subject": f"Order #{res.get('order_id')} {name.replace('_', ' ')}",
                },
            })

    if handoff_summary and ticket_id:
        cards.append({
            "type": "escalation",
            "data": {
                "ticket_id": ticket_id,
                "priority": handoff_summary.get("priority", "high"),
                "triggers": handoff_summary.get("triggers", []),
                "recommended_next_action": handoff_summary.get("recommended_next_action"),
            },
        })
    return cards


def _persist_message(
    db: Session,
    conversation_id: int,
    role: str,
    content: str,
    tool_name: Optional[str] = None,
    tool_payload: Optional[dict[str, Any]] = None,
) -> Message:
    msg = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        tool_name=tool_name,
        tool_payload_json=json.dumps(tool_payload) if tool_payload is not None else None,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


def _perform_escalation(
    db: Session,
    customer: Customer,
    conversation: Conversation,
    user_message: str,
    decision: EscalationDecision,
    tool_calls: list[dict[str, Any]],
) -> tuple[int, dict[str, Any], str]:
    """Execute escalation, log tool trace, build structured handoff, and return reply."""
    # Gather order context if customer mentioned one and we haven't fetched it yet
    mentioned_order = extract_mentioned_order(db, customer.id, user_message)
    if mentioned_order and not any(tc["tool_name"] == "get_order_status" for tc in tool_calls):
        ctx = ToolContext(db=db, customer_id=customer.id, conversation_id=conversation.id)
        order_res = execute_tool(ctx, "get_order_status", {"order_id": str(mentioned_order.id)})
        tool_calls.append({
            "tool_name": "get_order_status",
            "arguments": {"order_id": str(mentioned_order.id)},
            "result": order_res,
        })

    handoff = build_handoff_summary(db, customer, conversation.id, user_message, decision, tool_calls)
    handoff_text = format_handoff_text(handoff)

    esc_res = escalate_to_human(
        db=db,
        authenticated_customer_id=customer.id,
        conversation_id=conversation.id,
        reason=decision.reason,
        urgency=decision.urgency,
        summary=handoff_text,
        structured_handoff=handoff,
    )
    tool_calls.append({
        "tool_name": "escalate_to_human",
        "arguments": {"reason": decision.reason, "urgency": decision.urgency},
        "result": esc_res,
    })
    ticket_id = esc_res["ticket_id"]

    reply = (
        f"I want to make sure this gets resolved properly for you. "
        f"I have escalated your request to a VoltKart human specialist under **Ticket #{ticket_id}** "
        f"(Priority: **{decision.urgency}**). A specialist has your full order and conversation context and will follow up shortly."
    )
    return ticket_id, handoff, reply


def handle_chat_turn(
    db: Session,
    customer: Customer,
    user_message: str,
    conversation_id: Optional[int] = None,
) -> dict[str, Any]:
    """Process a single customer chat message end-to-end."""
    # 1. Get or create Conversation owned by customer
    if conversation_id is not None:
        conversation = (
            db.query(Conversation)
            .filter(Conversation.id == conversation_id, Conversation.customer_id == customer.id)
            .first()
        )
        if not conversation:
            raise ValueError("Conversation not found for this verified customer.")
    else:
        conversation = Conversation(customer_id=customer.id, status="active")
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    # 2. Sanitize sensitive payment card details before persistence or LLM
    safe_message, had_card = _redact_sensitive_input(user_message)
    _persist_message(db, conversation.id, "customer", safe_message)

    if had_card:
        reply = (
            "For your security, I have redacted those payment card details. "
            "VoltKart ShopAssist cannot process or store card numbers or CVVs in chat. "
            "If you have a payment or billing issue, please describe it without card digits and I can connect you with our billing specialist."
        )
        _persist_message(db, conversation.id, "agent", reply)
        return {
            "conversation_id": conversation.id,
            "status": conversation.status,
            "reply": reply,
            "escalated": conversation.status == "escalated",
            "ticket_id": None,
            "handoff_summary": None,
            "tool_calls": [],
            "rich_cards": [],
            "llm_mode": "guardrail",
        }

    # 3. Hard-block legal/medical advice requests
    if DISALLOWED_ADVICE_RE.search(safe_message):
        reply = (
            "I'm VoltKart's electronics support assistant, so I cannot provide legal, tax, or medical advice. "
            "Let me know if I can help with a VoltKart order, product, or policy question!"
        )
        _persist_message(db, conversation.id, "agent", reply)
        return {
            "conversation_id": conversation.id,
            "status": conversation.status,
            "reply": reply,
            "escalated": False,
            "ticket_id": None,
            "handoff_summary": None,
            "tool_calls": [],
            "rich_cards": [],
            "llm_mode": "guardrail",
        }

    # 4. Pre-turn escalation evaluation (explicit human, sentiment, frustration, refund/fraud/damage/legal/high-value)
    pre_decision = evaluate_pre_turn_escalation(db, customer.id, conversation.id, safe_message)
    if pre_decision.should_escalate:
        tool_calls: list[dict[str, Any]] = []
        ticket_id, handoff, reply = _perform_escalation(
            db, customer, conversation, safe_message, pre_decision, tool_calls
        )
        for tc in tool_calls:
            _persist_message(db, conversation.id, "tool", f"{tc['tool_name']} result", tc["tool_name"], tc["result"])
        _persist_message(db, conversation.id, "agent", reply)
        return {
            "conversation_id": conversation.id,
            "status": "escalated",
            "reply": reply,
            "escalated": True,
            "ticket_id": ticket_id,
            "handoff_summary": handoff,
            "tool_calls": tool_calls,
            "rich_cards": _extract_rich_cards(tool_calls, handoff, ticket_id, safe_message),
            "llm_mode": "escalation_engine",
        }

    # 5. Load conversation message history for LLM context
    prior_msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id, Message.role.in_(["customer", "agent", "human"]))
        .order_by(Message.created_at.asc())
        .all()
    )
    chat_history = [{"role": m.role, "content": m.content} for m in prior_msgs[:-1]]
    recent_summary = _load_recent_customer_context(db, customer.id, conversation.id)
    system_prompt = build_system_prompt(customer, recent_summary)
    ctx = ToolContext(db=db, customer_id=customer.id, conversation_id=conversation.id)

    # 6. Execute Gemini or Mock Fallback
    if not settings.use_mock_llm:
        try:
            turn_out = run_gemini_turn(ctx, system_prompt, chat_history, safe_message)
        except Exception as exc:
            logger.warning("Gemini API call failed (%s); falling back to deterministic mock agent.", exc)
            turn_out = run_fallback_turn(ctx, safe_message, chat_history)
            turn_out.llm_mode = "mock_fallback (gemini_error)"
    else:
        turn_out = run_fallback_turn(ctx, safe_message, chat_history)

    tool_calls = list(turn_out.tool_calls)
    handoff_summary = None
    ticket_id = turn_out.ticket_id
    escalated = turn_out.escalated
    reply = turn_out.reply

    # 7. Post-turn escalation evaluation (low confidence, repeated tool errors, high-value guardrail)
    if not escalated:
        post_decision = evaluate_post_turn_escalation(tool_calls, reply, turn_out.low_confidence)
        if post_decision and post_decision.should_escalate:
            ticket_id, handoff_summary, reply = _perform_escalation(
                db, customer, conversation, safe_message, post_decision, tool_calls
            )
            escalated = True
    else:
        # Gemini itself invoked escalate_to_human tool
        esc_tc = next((tc for tc in tool_calls if tc["tool_name"] == "escalate_to_human"), None)
        if esc_tc:
            handoff_summary = esc_tc.get("result", {}).get("handoff_summary")
        conversation.status = "escalated"
        conversation.resolution_type = "human_escalated"
        db.commit()

    # 8. Persist tool calls and agent reply
    for tc in tool_calls:
        _persist_message(
            db,
            conversation.id,
            "tool",
            f"{tc['tool_name']} executed",
            tc["tool_name"],
            {"arguments": tc.get("arguments", {}), "result": tc.get("result", {})},
        )
    _persist_message(db, conversation.id, "agent", reply)

    # Refresh conversation state
    db.refresh(conversation)
    return {
        "conversation_id": conversation.id,
        "status": conversation.status,
        "reply": reply,
        "escalated": escalated or conversation.status == "escalated",
        "ticket_id": ticket_id,
        "handoff_summary": handoff_summary,
        "tool_calls": tool_calls,
        "rich_cards": _extract_rich_cards(tool_calls, handoff_summary, ticket_id, safe_message),
        "llm_mode": turn_out.llm_mode,
    }


def generate_conversation_summary(db: Session, conversation: Conversation) -> str:
    """Auto-generate a concise conversation summary from transcript & tools."""
    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    customer_msgs = [m.content for m in msgs if m.role == "customer"]
    tools_used = sorted({m.tool_name for m in msgs if m.role == "tool" and m.tool_name})
    tickets = db.query(Ticket).filter(Ticket.conversation_id == conversation.id).all()

    first_q = customer_msgs[0][:140] if customer_msgs else "Customer inquiry"
    tools_str = f" Tools used: {', '.join(tools_used)}." if tools_used else ""
    ticket_str = f" Tickets: {', '.join(f'#{t.id} ({t.status})' for t in tickets)}." if tickets else ""
    return f"Topic: \"{first_q}\" ({len(customer_msgs)} customer turns). Status: {conversation.status}.{tools_str}{ticket_str}"


def close_conversation(db: Session, conversation: Conversation, final_status: str = "resolved") -> Conversation:
    """Close conversation, set resolution_type, and auto-generate summary."""
    if conversation.status == "escalated":
        conversation.closed_at = datetime.now(timezone.utc)
        if not conversation.summary:
            conversation.summary = generate_conversation_summary(db, conversation)
        db.commit()
        db.refresh(conversation)
        return conversation

    conversation.status = final_status
    conversation.resolution_type = "ai_resolved" if final_status == "resolved" else "customer_abandoned"
    conversation.closed_at = datetime.now(timezone.utc)
    conversation.summary = generate_conversation_summary(db, conversation)
    db.commit()
    db.refresh(conversation)
    return conversation
