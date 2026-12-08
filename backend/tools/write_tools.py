"""Allowed low-risk write tools and escalation tool with server-side guardrails."""

from datetime import datetime, timezone
import re
from typing import Any, Optional
from sqlalchemy.orm import Session

from backend.auth import parse_order_id
from backend.config import settings
from backend.models import Conversation, Customer, Order, Ticket, TicketEvent
from backend.tools.read_tools import check_return_eligibility


CARD_NUMBER_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")


def _contains_payment_card(text: str) -> bool:
    return bool(CARD_NUMBER_RE.search(text or ""))


def create_ticket(
    db: Session,
    authenticated_customer_id: int,
    conversation_id: Optional[int],
    category: str,
    priority: str,
    subject: str,
    description: str,
    status: str = "open",
    assigned_to: Optional[str] = None,
    actor: str = "ai_agent",
) -> dict[str, Any]:
    """Create a support ticket and write an audit TicketEvent."""
    clean_priority = (priority or "medium").strip().lower()
    if clean_priority not in {"low", "medium", "high", "urgent"}:
        clean_priority = "medium"

    clean_status = (status or "open").strip().lower()
    if clean_status not in {"open", "in_progress", "resolved", "escalated"}:
        clean_status = "open"

    clean_subject = (subject or "Support Request").strip()[:200]
    clean_desc = (description or "").strip()
    if _contains_payment_card(clean_subject) or _contains_payment_card(clean_desc):
        return {
            "ok": False,
            "error": "GUARDRAIL_BLOCKED",
            "message": "Cannot store payment card numbers in support tickets.",
        }

    ticket = Ticket(
        customer_id=authenticated_customer_id,
        conversation_id=conversation_id,
        category=(category or "general").strip().lower()[:60],
        priority=clean_priority,
        status=clean_status,
        subject=clean_subject,
        description=clean_desc,
        assigned_to=assigned_to,
    )
    db.add(ticket)
    db.flush()

    db.add(TicketEvent(
        ticket_id=ticket.id,
        event_type="created",
        note=f"Ticket #{ticket.id} created ({clean_status}, {clean_priority}): {clean_subject}",
        actor=actor,
    ))
    db.commit()
    db.refresh(ticket)

    return {
        "ok": True,
        "ticket": {
            "id": ticket.id,
            "customer_id": ticket.customer_id,
            "conversation_id": ticket.conversation_id,
            "category": ticket.category,
            "priority": ticket.priority,
            "status": ticket.status,
            "subject": ticket.subject,
            "description": ticket.description,
            "assigned_to": ticket.assigned_to,
            "created_at": ticket.created_at.isoformat(),
        },
    }


def update_ticket(
    db: Session,
    authenticated_customer_id: int,
    ticket_id: int,
    note: str,
) -> dict[str, Any]:
    """Add a customer/agent note to an owned ticket and record an audit event."""
    ticket = db.query(Ticket).filter(Ticket.id == int(ticket_id)).first()
    if not ticket:
        return {"ok": False, "error": "TICKET_NOT_FOUND", "message": f"Ticket #{ticket_id} was not found."}

    if ticket.customer_id != authenticated_customer_id:
        return {
            "ok": False,
            "error": "ACCESS_DENIED",
            "message": f"Ticket #{ticket_id} does not belong to your verified account.",
        }

    clean_note = (note or "").strip()
    if not clean_note:
        return {"ok": False, "error": "INVALID_INPUT", "message": "Note cannot be empty."}

    if _contains_payment_card(clean_note):
        return {
            "ok": False,
            "error": "GUARDRAIL_BLOCKED",
            "message": "Cannot store payment card details in ticket notes.",
        }

    ticket.description = f"{ticket.description}\n\n[Update] {clean_note}".strip()
    ticket.updated_at = datetime.now(timezone.utc)
    db.add(TicketEvent(
        ticket_id=ticket.id,
        event_type="note_added",
        note=clean_note,
        actor="ai_agent",
    ))
    db.commit()
    db.refresh(ticket)

    return {
        "ok": True,
        "ticket_id": ticket.id,
        "status": ticket.status,
        "note_added": clean_note,
    }


def update_customer_contact(
    db: Session,
    authenticated_customer_id: int,
    customer_id: Optional[int] = None,
    phone: Optional[str] = None,
    address: Optional[str] = None,
) -> dict[str, Any]:
    """Update verified customer's phone or address."""
    if customer_id is not None and int(customer_id) != authenticated_customer_id:
        return {
            "ok": False,
            "error": "ACCESS_DENIED",
            "message": "You can only update contact details for your own verified account.",
        }

    customer = db.query(Customer).filter(Customer.id == authenticated_customer_id).first()
    if not customer:
        return {"ok": False, "error": "CUSTOMER_NOT_FOUND", "message": "Customer account not found."}

    updated_fields = {}
    if phone is not None and phone.strip():
        clean_phone = phone.strip()
        if not re.match(r"^[+\d\s().-]{7,25}$", clean_phone):
            return {
                "ok": False,
                "error": "INVALID_PHONE",
                "message": "Please provide a valid phone number (7-25 characters).",
            }
        customer.phone = clean_phone
        updated_fields["phone"] = clean_phone

    if address is not None and address.strip():
        clean_addr = address.strip()
        if len(clean_addr) < 8 or _contains_payment_card(clean_addr):
            return {
                "ok": False,
                "error": "INVALID_ADDRESS",
                "message": "Please provide a valid street address.",
            }
        customer.address = clean_addr[:300]
        updated_fields["address"] = customer.address

    if not updated_fields:
        return {
            "ok": False,
            "error": "NO_CHANGES",
            "message": "Provide a new phone number or shipping address to update.",
        }

    db.commit()
    db.refresh(customer)
    return {
        "ok": True,
        "customer_id": customer.id,
        "updated": updated_fields,
        "phone": customer.phone,
        "address": customer.address,
    }


def request_cancellation(
    db: Session,
    authenticated_customer_id: int,
    conversation_id: Optional[int],
    order_id: str | int,
) -> dict[str, Any]:
    """Cancel an owned order ONLY if status is 'placed' or 'packed'."""
    oid = parse_order_id(order_id)
    if oid is None:
        return {"ok": False, "error": "INVALID_ORDER_ID", "message": f"'{order_id}' is not a valid order ID."}

    order = db.query(Order).filter(Order.id == oid).first()
    if not order:
        return {"ok": False, "error": "ORDER_NOT_FOUND", "message": f"Order #{oid} was not found."}

    if order.customer_id != authenticated_customer_id:
        return {
            "ok": False,
            "error": "ACCESS_DENIED",
            "message": f"Order #{oid} does not belong to your verified account.",
        }

    if order.status not in {"placed", "packed"}:
        return {
            "ok": False,
            "error": "CANCELLATION_BLOCKED",
            "order_id": order.id,
            "current_status": order.status,
            "message": (
                f"Order #{order.id} cannot be cancelled because its status is '{order.status}'. "
                "Per VoltKart policy, cancellation is only allowed while status is 'placed' or 'packed'."
            ),
        }

    previous_status = order.status
    order.status = "cancelled"
    db.flush()

    ticket_res = create_ticket(
        db=db,
        authenticated_customer_id=authenticated_customer_id,
        conversation_id=conversation_id,
        category="cancellation",
        priority="low",
        subject=f"Order #{order.id} cancelled",
        description=f"Customer cancelled Order #{order.id} (previous status: {previous_status}, total: ${order.total:.2f}).",
        status="resolved",
        assigned_to="ShopAssist AI",
        actor="ai_agent",
    )

    return {
        "ok": True,
        "order_id": order.id,
        "previous_status": previous_status,
        "new_status": "cancelled",
        "ticket_id": ticket_res["ticket"]["id"] if ticket_res.get("ok") else None,
        "message": f"Order #{order.id} has been cancelled. Any pending authorization will be released within 2-3 business days.",
    }


def initiate_return_request(
    db: Session,
    authenticated_customer_id: int,
    conversation_id: Optional[int],
    order_id: str | int,
    reason: str,
) -> dict[str, Any]:
    """Initiate a return for an owned order ONLY if eligible per VoltKart return policy."""
    eligibility = check_return_eligibility(db, authenticated_customer_id, order_id)
    if not eligibility.get("ok"):
        return eligibility

    if not eligibility.get("eligible"):
        return {
            "ok": False,
            "error": "RETURN_INELIGIBLE",
            "order_id": eligibility.get("order_id"),
            "status": eligibility.get("status"),
            "window_days": eligibility.get("window_days"),
            "message": eligibility.get("reason"),
        }

    oid = eligibility["order_id"]
    order = db.query(Order).filter(Order.id == oid).first()

    if order.total > settings.high_value_order_threshold:
        return {
            "ok": False,
            "error": "HIGH_VALUE_REQUIRES_ESCALATION",
            "order_id": order.id,
            "total": order.total,
            "threshold": settings.high_value_order_threshold,
            "message": (
                f"Order #{order.id} (${order.total:,.2f}) exceeds the ${settings.high_value_order_threshold:,.0f} "
                "high-value threshold and requires human specialist sign-off for insured return pickup."
            ),
        }

    clean_reason = (reason or "Customer requested return").strip()[:500]
    order.status = "returned"
    db.flush()

    ticket_res = create_ticket(
        db=db,
        authenticated_customer_id=authenticated_customer_id,
        conversation_id=conversation_id,
        category="return",
        priority="medium",
        subject=f"Return initiated for Order #{order.id}",
        description=f"Return approved under {eligibility['window_days']}-day policy. Reason: {clean_reason}",
        status="open",
        assigned_to="Returns Desk",
        actor="ai_agent",
    )

    return {
        "ok": True,
        "order_id": order.id,
        "new_status": "returned",
        "reason": clean_reason,
        "days_since_delivery": eligibility.get("days_since_delivery"),
        "window_days": eligibility.get("window_days"),
        "ticket_id": ticket_res["ticket"]["id"] if ticket_res.get("ok") else None,
        "message": (
            f"Return request approved for Order #{order.id} (delivered {eligibility.get('days_since_delivery')} days ago, "
            f"within {eligibility.get('window_days')}-day window). Ticket #{ticket_res['ticket']['id']} created with return instructions."
        ),
    }


def escalate_to_human(
    db: Session,
    authenticated_customer_id: int,
    conversation_id: Optional[int],
    reason: str,
    urgency: str,
    summary: str,
    structured_handoff: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Escalate conversation to a human agent, flag/create escalated ticket, and log audit event."""
    clean_urgency = (urgency or "high").strip().lower()
    if clean_urgency not in {"low", "medium", "high", "urgent"}:
        clean_urgency = "high"

    # Check if an open/escalated ticket already exists for this conversation
    ticket = None
    if conversation_id is not None:
        ticket = (
            db.query(Ticket)
            .filter(Ticket.conversation_id == conversation_id, Ticket.customer_id == authenticated_customer_id)
            .order_by(Ticket.id.desc())
            .first()
        )

    handoff_note = summary or reason
    if ticket:
        ticket.status = "escalated"
        ticket.priority = "urgent" if clean_urgency == "urgent" else ("high" if ticket.priority in ("low", "medium") else ticket.priority)
        ticket.assigned_to = ticket.assigned_to or "Senior Support Queue"
        ticket.description = f"{ticket.description}\n\n[Escalation Summary]\n{handoff_note}".strip()
        ticket.updated_at = datetime.now(timezone.utc)
        db.add(TicketEvent(
            ticket_id=ticket.id,
            event_type="escalated",
            note=f"Escalated ({clean_urgency}): {reason}",
            actor="escalation_engine",
        ))
        db.commit()
        db.refresh(ticket)
    else:
        res = create_ticket(
            db=db,
            authenticated_customer_id=authenticated_customer_id,
            conversation_id=conversation_id,
            category="escalation",
            priority=clean_urgency,
            subject=f"Human Escalation: {reason[:120]}",
            description=handoff_note,
            status="escalated",
            assigned_to="Senior Support Queue",
            actor="escalation_engine",
        )
        ticket_id = res["ticket"]["id"]
        ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
        db.add(TicketEvent(
            ticket_id=ticket.id,
            event_type="escalated",
            note=f"Escalated ({clean_urgency}): {reason}",
            actor="escalation_engine",
        ))
        db.commit()

    if conversation_id is not None:
        conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
        if conv:
            conv.status = "escalated"
            conv.resolution_type = "human_escalated"
            conv.summary = handoff_note[:1000]
            db.commit()

    return {
        "ok": True,
        "escalated": True,
        "ticket_id": ticket.id,
        "urgency": clean_urgency,
        "reason": reason,
        "handoff_summary": structured_handoff or {"summary": handoff_note},
        "message": f"Escalated to human support under Ticket #{ticket.id}.",
    }
