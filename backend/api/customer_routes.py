"""Authenticated customer sidebar data endpoints (orders, tickets, conversations)."""

import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.auth import get_current_customer
from backend.database import get_db
from backend.models import Conversation, Customer, Message, Order, Product, Ticket
from backend.tools.read_tools import _format_order

router = APIRouter(prefix="/api/customer", tags=["customer"])


@router.get("/orders")
def get_my_orders(
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
):
    orders = (
        db.query(Order)
        .filter(Order.customer_id == customer.id)
        .order_by(Order.placed_at.desc())
        .all()
    )
    return {"orders": [_format_order(o) for o in orders]}


@router.get("/tickets")
def get_my_tickets(
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
):
    tickets = (
        db.query(Ticket)
        .filter(Ticket.customer_id == customer.id)
        .order_by(Ticket.updated_at.desc())
        .all()
    )
    return {
        "tickets": [
            {
                "id": t.id,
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
            }
            for t in tickets
        ]
    }


@router.get("/conversations")
def get_my_conversations(
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
):
    convs = (
        db.query(Conversation)
        .filter(Conversation.customer_id == customer.id)
        .order_by(Conversation.started_at.desc())
        .all()
    )
    out = []
    for c in convs:
        last_msg = (
            db.query(Message)
            .filter(Message.conversation_id == c.id, Message.role.in_(["customer", "agent", "human"]))
            .order_by(Message.created_at.desc())
            .first()
        )
        out.append({
            "id": c.id,
            "status": c.status,
            "resolution_type": c.resolution_type,
            "summary": c.summary,
            "started_at": c.started_at.isoformat(),
            "closed_at": c.closed_at.isoformat() if c.closed_at else None,
            "preview": last_msg.content[:100] if last_msg else "",
        })
    return {"conversations": out}


@router.get("/conversations/{conversation_id}")
def get_my_conversation_detail(
    conversation_id: int,
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.customer_id == customer.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    tickets = db.query(Ticket).filter(Ticket.conversation_id == conv.id).all()
    return {
        "conversation": {
            "id": conv.id,
            "status": conv.status,
            "resolution_type": conv.resolution_type,
            "summary": conv.summary,
            "started_at": conv.started_at.isoformat(),
            "closed_at": conv.closed_at.isoformat() if conv.closed_at else None,
        },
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
        "tickets": [
            {
                "id": t.id,
                "status": t.status,
                "priority": t.priority,
                "subject": t.subject,
            }
            for t in tickets
        ],
    }


@router.get("/catalog")
def get_catalog_preview(db: Session = Depends(get_db)):
    products = db.query(Product).order_by(Product.id.asc()).all()
    return {
        "products": [
            {
                "id": p.id,
                "name": p.name,
                "category": p.category,
                "price": p.price,
                "stock": p.stock,
                "warranty_months": p.warranty_months,
                "specs": json.loads(p.specs_json or "{}"),
            }
            for p in products
        ]
    }
