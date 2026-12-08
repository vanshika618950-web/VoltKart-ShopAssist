"""Chat endpoints for ShopAssist AI."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.agent.service import close_conversation, handle_chat_turn
from backend.auth import get_current_customer
from backend.database import get_db
from backend.models import Conversation, Customer
from backend.schemas import ChatRequest, ChatResponse, CloseConversationRequest

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def post_chat_message(
    req: ChatRequest,
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
):
    """Send a customer message to ShopAssist and receive grounded AI response + tool trace."""
    try:
        result = handle_chat_turn(
            db=db,
            customer=customer,
            user_message=req.message,
            conversation_id=req.conversation_id,
        )
        return ChatResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="ShopAssist encountered an internal issue. Please try again or ask to speak with a human.",
        )


@router.post("/conversations/{conversation_id}/close")
def close_my_conversation(
    conversation_id: int,
    req: CloseConversationRequest,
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
    closed = close_conversation(db, conv, final_status=req.status)
    return {
        "id": closed.id,
        "status": closed.status,
        "resolution_type": closed.resolution_type,
        "summary": closed.summary,
        "closed_at": closed.closed_at.isoformat() if closed.closed_at else None,
    }
