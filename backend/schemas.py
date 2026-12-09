"""Pydantic schemas for VoltKart ShopAssist API."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    order_id: Optional[str] = Field(default=None, max_length=40)
    otp: Optional[str] = Field(default=None, max_length=12)
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=8, max_length=128)

class CustomerSummary(BaseModel):
    id: int
    name: str
    email: str
    phone: str
    address: str
    tier: str
    created_at: datetime

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    token: str
    customer: CustomerSummary


class DemoCustomerOption(BaseModel):
    id: int
    name: str
    email: str
    tier: str
    sample_order_id: Optional[int] = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[int] = None


class ToolCallTrace(BaseModel):
    tool_name: str
    arguments: dict[str, Any]
    result: dict[str, Any]


class ChatResponse(BaseModel):
    conversation_id: int
    status: str
    reply: str
    escalated: bool = False
    ticket_id: Optional[int] = None
    handoff_summary: Optional[dict[str, Any]] = None
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)
    rich_cards: list[dict[str, Any]] = Field(default_factory=list)
    llm_mode: str


class CloseConversationRequest(BaseModel):
    status: str = Field(default="resolved", pattern="^(resolved|unresolved)$")


class AdminReplyRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)
    admin_name: str = Field(default="Alex (Senior Support)", max_length=100)
    resolve_conversation: bool = False


class TicketUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(open|in_progress|resolved|escalated)$")
    priority: Optional[str] = Field(default=None, pattern="^(low|medium|high|urgent)$")
    assigned_to: Optional[str] = Field(default=None, max_length=100)
    note: Optional[str] = Field(default=None, max_length=1000)
    actor: str = Field(default="admin:Supervisor", max_length=80)
