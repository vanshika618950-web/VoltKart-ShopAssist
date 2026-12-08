"""Exact 14-tool registry, Gemini function declarations, and safe tool dispatcher."""

from dataclasses import dataclass
from typing import Any, Callable, Optional
from sqlalchemy.orm import Session

from backend.tools import read_tools, write_tools

ALLOWED_TOOL_NAMES = (
    # READ (8)
    "get_order_status",
    "list_customer_orders",
    "search_products",
    "get_product_details",
    "check_stock",
    "search_faq",
    "get_policy",
    "check_return_eligibility",
    # WRITE (5)
    "create_ticket",
    "update_ticket",
    "update_customer_contact",
    "request_cancellation",
    "initiate_return_request",
    # ESCALATION (1)
    "escalate_to_human",
)


@dataclass
class ToolContext:
    db: Session
    customer_id: int
    conversation_id: Optional[int] = None


TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "get_order_status",
        "description": "Get real-time order status, ETA, tracking number, and items for an order ID belonging to the verified customer.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "order_id": {"type": "STRING", "description": "Order ID such as 1001 or #1001"},
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "list_customer_orders",
        "description": "List all orders placed by the verified customer.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "customer_id": {"type": "INTEGER", "description": "Verified customer ID"},
            },
            "required": ["customer_id"],
        },
    },
    {
        "name": "search_products",
        "description": "Search VoltKart's electronics catalog by query, optional category (phones, laptops, headphones, accessories), and optional max_price.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keywords e.g. 'ANC headphones' or 'VoltBook'"},
                "category": {"type": "STRING", "description": "Optional category: phones, laptops, headphones, or accessories"},
                "max_price": {"type": "NUMBER", "description": "Optional maximum price in USD"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_product_details",
        "description": "Get full technical specs, price, stock, and warranty months for a product_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "product_id": {"type": "INTEGER", "description": "Product ID"},
            },
            "required": ["product_id"],
        },
    },
    {
        "name": "check_stock",
        "description": "Check live inventory quantity and availability for a product_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "product_id": {"type": "INTEGER", "description": "Product ID"},
            },
            "required": ["product_id"],
        },
    },
    {
        "name": "search_faq",
        "description": "Search VoltKart FAQs for answers about shipping, returns, warranty, payments, and products.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Question or topic keywords"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_policy",
        "description": "Fetch official VoltKart policy text and window_days for a policy_type: return, refund, shipping, warranty, or cancellation.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "policy_type": {"type": "STRING", "description": "One of: return, refund, shipping, warranty, cancellation"},
            },
            "required": ["policy_type"],
        },
    },
    {
        "name": "check_return_eligibility",
        "description": "Check whether an order is eligible for return based on delivery status, delivery date, and return policy window_days.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "order_id": {"type": "STRING", "description": "Order ID"},
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "create_ticket",
        "description": "Create a support ticket for the verified customer.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "category": {"type": "STRING", "description": "e.g. order_issue, warranty, stock_inquiry, account, return"},
                "priority": {"type": "STRING", "description": "low, medium, high, or urgent"},
                "subject": {"type": "STRING", "description": "Short summary of the ticket"},
                "description": {"type": "STRING", "description": "Detailed description"},
            },
            "required": ["category", "priority", "subject", "description"],
        },
    },
    {
        "name": "update_ticket",
        "description": "Append a note to an existing support ticket owned by the verified customer.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "ticket_id": {"type": "INTEGER", "description": "Ticket ID"},
                "note": {"type": "STRING", "description": "Note to add"},
            },
            "required": ["ticket_id", "note"],
        },
    },
    {
        "name": "update_customer_contact",
        "description": "Update the verified customer's phone number or shipping address.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "customer_id": {"type": "INTEGER", "description": "Verified customer ID"},
                "phone": {"type": "STRING", "description": "New phone number (optional)"},
                "address": {"type": "STRING", "description": "New shipping address (optional)"},
            },
            "required": ["customer_id"],
        },
    },
    {
        "name": "request_cancellation",
        "description": "Cancel an order belonging to the verified customer. Allowed ONLY if status is placed or packed.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "order_id": {"type": "STRING", "description": "Order ID"},
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "initiate_return_request",
        "description": "Initiate a return for an eligible delivered order within the return window.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "order_id": {"type": "STRING", "description": "Order ID"},
                "reason": {"type": "STRING", "description": "Customer's reason for returning the item"},
            },
            "required": ["order_id", "reason"],
        },
    },
    {
        "name": "escalate_to_human",
        "description": "Escalate the conversation to a human support specialist and create/flag an escalated ticket.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "reason": {"type": "STRING", "description": "Why this requires human escalation"},
                "urgency": {"type": "STRING", "description": "low, medium, high, or urgent"},
                "summary": {"type": "STRING", "description": "Structured handoff summary for the human specialist"},
            },
            "required": ["reason", "urgency", "summary"],
        },
    },
]


def execute_tool(ctx: ToolContext, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute one of the 14 registered tools with strict server-side validation."""
    if tool_name not in ALLOWED_TOOL_NAMES:
        return {
            "ok": False,
            "error": "UNKNOWN_TOOL",
            "message": f"Tool '{tool_name}' is not permitted.",
        }

    args = dict(arguments or {})
    try:
        dispatch: dict[str, Callable[[], dict[str, Any]]] = {
            "get_order_status": lambda: read_tools.get_order_status(
                ctx.db, ctx.customer_id, args.get("order_id", "")
            ),
            "list_customer_orders": lambda: read_tools.list_customer_orders(
                ctx.db, ctx.customer_id, args.get("customer_id")
            ),
            "search_products": lambda: read_tools.search_products(
                ctx.db,
                ctx.customer_id,
                args.get("query", ""),
                args.get("category"),
                args.get("max_price"),
            ),
            "get_product_details": lambda: read_tools.get_product_details(
                ctx.db, ctx.customer_id, int(args["product_id"])
            ),
            "check_stock": lambda: read_tools.check_stock(
                ctx.db, ctx.customer_id, int(args["product_id"])
            ),
            "search_faq": lambda: read_tools.search_faq(
                ctx.db, ctx.customer_id, args.get("query", "")
            ),
            "get_policy": lambda: read_tools.get_policy(
                ctx.db, ctx.customer_id, args.get("policy_type", "")
            ),
            "check_return_eligibility": lambda: read_tools.check_return_eligibility(
                ctx.db, ctx.customer_id, args.get("order_id", "")
            ),
            "create_ticket": lambda: write_tools.create_ticket(
                ctx.db,
                ctx.customer_id,
                ctx.conversation_id,
                args.get("category", "general"),
                args.get("priority", "medium"),
                args.get("subject", "Support Request"),
                args.get("description", ""),
            ),
            "update_ticket": lambda: write_tools.update_ticket(
                ctx.db, ctx.customer_id, int(args["ticket_id"]), args.get("note", "")
            ),
            "update_customer_contact": lambda: write_tools.update_customer_contact(
                ctx.db,
                ctx.customer_id,
                args.get("customer_id"),
                args.get("phone"),
                args.get("address"),
            ),
            "request_cancellation": lambda: write_tools.request_cancellation(
                ctx.db, ctx.customer_id, ctx.conversation_id, args.get("order_id", "")
            ),
            "initiate_return_request": lambda: write_tools.initiate_return_request(
                ctx.db,
                ctx.customer_id,
                ctx.conversation_id,
                args.get("order_id", ""),
                args.get("reason", ""),
            ),
            "escalate_to_human": lambda: write_tools.escalate_to_human(
                ctx.db,
                ctx.customer_id,
                ctx.conversation_id,
                args.get("reason", "Human assistance requested"),
                args.get("urgency", "high"),
                args.get("summary", ""),
            ),
        }
        return dispatch[tool_name]()
    except (KeyError, ValueError, TypeError) as exc:
        return {
            "ok": False,
            "error": "INVALID_TOOL_ARGUMENTS",
            "message": f"Invalid arguments for tool '{tool_name}': {exc}",
        }
    except Exception:
        return {
            "ok": False,
            "error": "TOOL_EXECUTION_ERROR",
            "message": f"An unexpected error occurred while running '{tool_name}'.",
        }
