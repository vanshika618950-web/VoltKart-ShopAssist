"""Admin Dashboard endpoints: KPIs, charts, conversation transcripts, human takeover, and ticket management."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Conversation, Customer, Message, Order, Ticket, TicketEvent
from backend.schemas import AdminReplyRequest, TicketUpdateRequest
from backend.tools.read_tools import _format_order

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _infer_conversation_category(conv: Conversation, tickets: list[Ticket], msgs: list[Message]) -> str:
    if tickets:
        return tickets[0].category
    tool_names = {m.tool_name for m in msgs if m.tool_name}
    if "get_order_status" in tool_names or "list_customer_orders" in tool_names:
        return "order_tracking"
    if "initiate_return_request" in tool_names or "check_return_eligibility" in tool_names:
        return "returns"
    if "request_cancellation" in tool_names:
        return "cancellation"
    if "search_products" in tool_names or "get_product_details" in tool_names:
        return "product_sales"
    if "get_policy" in tool_names or "search_faq" in tool_names:
        return "policy_faq"
    return "general"


@router.get("/metrics")
def get_admin_metrics(db: Session = Depends(get_db)):
    convs = db.query(Conversation).all()
    tickets = db.query(Ticket).all()

    total_queries = len(convs)
    resolved_ai = sum(1 for c in convs if c.status == "resolved")
    escalated = sum(1 for c in convs if c.status == "escalated")
    unresolved = sum(1 for c in convs if c.status == "unresolved")
    active = sum(1 for c in convs if c.status == "active")

    pct_resolved_by_ai = round((resolved_ai / total_queries) * 100, 1) if total_queries else 0.0

    # Average resolution time in minutes for closed conversations
    durations = []
    for c in convs:
        if c.closed_at and c.started_at:
            diff_min = (_to_utc(c.closed_at) - _to_utc(c.started_at)).total_seconds() / 60.0
            if diff_min >= 0:
                durations.append(diff_min)
    avg_resolution_minutes = round(sum(durations) / len(durations), 1) if durations else 0.0

    open_tickets = sum(1 for t in tickets if t.status in {"open", "in_progress", "escalated"})

    # Category breakdown
    category_counts: dict[str, int] = defaultdict(int)
    for c in convs:
        c_tickets = [t for t in tickets if t.conversation_id == c.id]
        c_msgs = db.query(Message).filter(Message.conversation_id == c.id).all()
        cat = _infer_conversation_category(c, c_tickets, c_msgs)
        category_counts[cat] += 1

    queries_by_category = [
        {"category": k.replace("_", " ").title(), "raw_category": k, "count": v}
        for k, v in sorted(category_counts.items(), key=lambda x: -x[1])
    ]

    # Over-time trend (last 7 days)
    today = datetime.now(timezone.utc).date()
    day_buckets = {
        (today - timedelta(days=i)).isoformat(): {"date": (today - timedelta(days=i)).strftime("%b %d"), "resolved": 0, "escalated": 0, "unresolved": 0}
        for i in range(6, -1, -1)
    }
    for c in convs:
        d_key = _to_utc(c.started_at).date().isoformat()
        if d_key in day_buckets:
            if c.status == "resolved":
                day_buckets[d_key]["resolved"] += 1
            elif c.status == "escalated":
                day_buckets[d_key]["escalated"] += 1
            elif c.status == "unresolved":
                day_buckets[d_key]["unresolved"] += 1

    return {
        "kpis": {
            "total_queries": total_queries,
            "resolved_by_ai": resolved_ai,
            "pct_resolved_by_ai": pct_resolved_by_ai,
            "escalated": escalated,
            "unresolved": unresolved,
            "active": active,
            "avg_resolution_minutes": avg_resolution_minutes,
            "open_tickets": open_tickets,
        },
        "queries_by_category": queries_by_category,
        "trend_over_time": list(day_buckets.values()),
    }


@router.get("/conversations")
def list_admin_conversations(
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(Conversation).order_by(Conversation.started_at.desc())
    if status and status != "all":
        q = q.filter(Conversation.status == status)
    convs = q.all()

    results = []
    for c in convs:
        cust = db.query(Customer).filter(Customer.id == c.customer_id).first()
        tickets = db.query(Ticket).filter(Ticket.conversation_id == c.id).order_by(Ticket.id.desc()).all()
        msgs = db.query(Message).filter(Message.conversation_id == c.id).order_by(Message.created_at.asc()).all()
        tool_count = sum(1 for m in msgs if m.role == "tool")
        first_customer_msg = next((m.content for m in msgs if m.role == "customer"), "")
        esc_payload = None
        for m in reversed(msgs):
            if m.tool_name == "escalate_to_human" and m.tool_payload_json:
                parsed = json.loads(m.tool_payload_json)
                esc_payload = parsed.get("result", parsed).get("handoff_summary") or parsed
                break

        results.append({
            "id": c.id,
            "status": c.status,
            "resolution_type": c.resolution_type,
            "summary": c.summary or first_customer_msg[:140],
            "category": _infer_conversation_category(c, tickets, msgs),
            "started_at": c.started_at.isoformat(),
            "closed_at": c.closed_at.isoformat() if c.closed_at else None,
            "message_count": len(msgs),
            "tool_call_count": tool_count,
            "customer": {
                "id": cust.id,
                "name": cust.name,
                "email": cust.email,
                "tier": cust.tier,
            } if cust else None,
            "ticket": {
                "id": tickets[0].id,
                "status": tickets[0].status,
                "priority": tickets[0].priority,
                "subject": tickets[0].subject,
                "assigned_to": tickets[0].assigned_to,
            } if tickets else None,
            "handoff_summary": esc_payload,
        })
    return {"conversations": results}


@router.get("/conversations/{conversation_id}")
def get_admin_conversation_detail(conversation_id: int, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    cust = db.query(Customer).filter(Customer.id == conv.customer_id).first()
    msgs = db.query(Message).filter(Message.conversation_id == conv.id).order_by(Message.created_at.asc()).all()
    tickets = db.query(Ticket).filter(Ticket.conversation_id == conv.id).all()
    orders = (
        db.query(Order)
        .filter(Order.customer_id == conv.customer_id)
        .order_by(Order.placed_at.desc())
        .limit(5)
        .all()
    )

    handoff_summary = None
    for m in reversed(msgs):
        if m.tool_name == "escalate_to_human" and m.tool_payload_json:
            parsed = json.loads(m.tool_payload_json)
            handoff_summary = parsed.get("result", parsed).get("handoff_summary") or parsed
            break

    return {
        "conversation": {
            "id": conv.id,
            "status": conv.status,
            "resolution_type": conv.resolution_type,
            "summary": conv.summary,
            "started_at": conv.started_at.isoformat(),
            "closed_at": conv.closed_at.isoformat() if conv.closed_at else None,
        },
        "customer": {
            "id": cust.id,
            "name": cust.name,
            "email": cust.email,
            "phone": cust.phone,
            "address": cust.address,
            "tier": cust.tier,
        } if cust else None,
        "orders": [_format_order(o) for o in orders],
        "handoff_summary": handoff_summary,
        "tickets": [
            {
                "id": t.id,
                "category": t.category,
                "priority": t.priority,
                "status": t.status,
                "subject": t.subject,
                "description": t.description,
                "assigned_to": t.assigned_to,
                "events": [
                    {
                        "id": e.id,
                        "event_type": e.event_type,
                        "note": e.note,
                        "actor": e.actor,
                        "created_at": e.created_at.isoformat(),
                    }
                    for e in t.events
                ],
            }
            for t in tickets
        ],
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tool_name": m.tool_name,
                "tool_payload": json.loads(m.tool_payload_json) if m.tool_payload_json else None,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ],
    }


@router.post("/conversations/{conversation_id}/reply")
def admin_human_takeover_reply(
    conversation_id: int,
    req: AdminReplyRequest,
    db: Session = Depends(get_db),
):
    """Allow an admin/human specialist to take over and reply directly into the conversation."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    msg = Message(
        conversation_id=conv.id,
        role="human",
        content=f"[{req.admin_name}] {req.content.strip()}",
    )
    db.add(msg)

    tickets = db.query(Ticket).filter(Ticket.conversation_id == conv.id).all()
    for t in tickets:
        t.assigned_to = req.admin_name
        t.updated_at = datetime.now(timezone.utc)
        if req.resolve_conversation:
            t.status = "resolved"
            db.add(TicketEvent(
                ticket_id=t.id,
                event_type="resolved",
                note=f"Human reply sent and ticket resolved: {req.content.strip()[:200]}",
                actor=f"admin:{req.admin_name}",
            ))
        else:
            if t.status == "escalated":
                t.status = "in_progress"
            db.add(TicketEvent(
                ticket_id=t.id,
                event_type="note_added",
                note=f"Human specialist replied: {req.content.strip()[:200]}",
                actor=f"admin:{req.admin_name}",
            ))

    if req.resolve_conversation:
        conv.status = "resolved"
        conv.resolution_type = "human_resolved"
        conv.closed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(msg)
    return {
        "ok": True,
        "message": {
            "id": msg.id,
            "role": msg.role,
            "content": msg.content,
            "created_at": msg.created_at.isoformat(),
        },
        "conversation_status": conv.status,
    }


@router.get("/tickets")
def list_admin_tickets(
    status: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(Ticket).order_by(Ticket.updated_at.desc())
    if status and status != "all":
        q = q.filter(Ticket.status == status)
    if priority and priority != "all":
        q = q.filter(Ticket.priority == priority)
    if category and category != "all":
        q = q.filter(Ticket.category == category)

    tickets = q.all()
    out = []
    for t in tickets:
        cust = db.query(Customer).filter(Customer.id == t.customer_id).first()
        out.append({
            "id": t.id,
            "customer_id": t.customer_id,
            "customer_name": cust.name if cust else f"Customer #{t.customer_id}",
            "customer_email": cust.email if cust else "",
            "conversation_id": t.conversation_id,
            "category": t.category,
            "priority": t.priority,
            "status": t.status,
            "subject": t.subject,
            "description": t.description,
            "assigned_to": t.assigned_to,
            "created_at": t.created_at.isoformat(),
            "updated_at": t.updated_at.isoformat(),
            "events": [
                {
                    "id": e.id,
                    "event_type": e.event_type,
                    "note": e.note,
                    "actor": e.actor,
                    "created_at": e.created_at.isoformat(),
                }
                for e in t.events
            ],
        })
    return {"tickets": out}


@router.patch("/tickets/{ticket_id}")
def update_admin_ticket(
    ticket_id: int,
    req: TicketUpdateRequest,
    db: Session = Depends(get_db),
):
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    events_added = 0
    if req.status and req.status != ticket.status:
        old_status = ticket.status
        ticket.status = req.status
        db.add(TicketEvent(
            ticket_id=ticket.id,
            event_type="resolved" if req.status == "resolved" else "status_changed",
            note=f"Status changed from '{old_status}' to '{req.status}'.",
            actor=req.actor,
        ))
        events_added += 1

    if req.priority and req.priority != ticket.priority:
        old_p = ticket.priority
        ticket.priority = req.priority
        db.add(TicketEvent(
            ticket_id=ticket.id,
            event_type="priority_changed",
            note=f"Priority changed from '{old_p}' to '{req.priority}'.",
            actor=req.actor,
        ))
        events_added += 1

    if req.assigned_to is not None and req.assigned_to.strip() != (ticket.assigned_to or ""):
        ticket.assigned_to = req.assigned_to.strip() or None
        db.add(TicketEvent(
            ticket_id=ticket.id,
            event_type="assigned",
            note=f"Assigned to {ticket.assigned_to or 'Unassigned'}.",
            actor=req.actor,
        ))
        events_added += 1

    if req.note and req.note.strip():
        db.add(TicketEvent(
            ticket_id=ticket.id,
            event_type="note_added",
            note=req.note.strip(),
            actor=req.actor,
        ))
        events_added += 1

    if events_added > 0:
        ticket.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(ticket)
    return {
        "ok": True,
        "ticket": {
            "id": ticket.id,
            "status": ticket.status,
            "priority": ticket.priority,
            "assigned_to": ticket.assigned_to,
            "updated_at": ticket.updated_at.isoformat(),
            "events": [
                {
                    "id": e.id,
                    "event_type": e.event_type,
                    "note": e.note,
                    "actor": e.actor,
                    "created_at": e.created_at.isoformat(),
                }
                for e in ticket.events
            ],
        },
    }
