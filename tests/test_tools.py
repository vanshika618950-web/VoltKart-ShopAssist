"""Tests for the 14 VoltKart agent tools."""

from backend.tools.registry import ALLOWED_TOOL_NAMES, TOOL_DECLARATIONS, ToolContext, execute_tool


def test_exact_14_tools_registered():
    assert len(ALLOWED_TOOL_NAMES) == 14
    assert len(TOOL_DECLARATIONS) == 14
    assert {d["name"] for d in TOOL_DECLARATIONS} == set(ALLOWED_TOOL_NAMES)


def test_read_tools(db_session):
    ctx = ToolContext(db=db_session, customer_id=1, conversation_id=None)

    order_res = execute_tool(ctx, "get_order_status", {"order_id": "#1001"})
    assert order_res["ok"] is True
    assert order_res["order"]["status"] == "shipped"
    assert order_res["order"]["tracking_no"] == "VK-TRK-990101"

    list_res = execute_tool(ctx, "list_customer_orders", {"customer_id": 1})
    assert list_res["ok"] is True
    assert list_res["count"] == 4

    prod_res = execute_tool(ctx, "search_products", {"query": "ANC", "category": "headphones", "max_price": 300})
    assert prod_res["ok"] is True
    assert prod_res["count"] >= 1
    assert all(p["price"] <= 300 for p in prod_res["products"])

    det_res = execute_tool(ctx, "get_product_details", {"product_id": 17})
    assert det_res["ok"] is True
    assert det_res["product"]["name"] == "AeroPods Max ANC"

    stock_res = execute_tool(ctx, "check_stock", {"product_id": 8})
    assert stock_res["ok"] is True
    assert stock_res["availability"] == "out_of_stock"

    faq_res = execute_tool(ctx, "search_faq", {"query": "return window"})
    assert faq_res["ok"] is True
    assert faq_res["count"] >= 1

    pol_res = execute_tool(ctx, "get_policy", {"policy_type": "return"})
    assert pol_res["ok"] is True
    assert pol_res["policies"][0]["window_days"] == 14


def test_write_tools_ticket_and_contact(db_session):
    ctx = ToolContext(db=db_session, customer_id=1, conversation_id=None)

    t_res = execute_tool(ctx, "create_ticket", {
        "category": "warranty",
        "priority": "medium",
        "subject": "Battery check",
        "description": "Battery drains fast.",
    })
    assert t_res["ok"] is True
    tid = t_res["ticket"]["id"]

    u_res = execute_tool(ctx, "update_ticket", {"ticket_id": tid, "note": "Added serial number."})
    assert u_res["ok"] is True

    c_res = execute_tool(ctx, "update_customer_contact", {
        "customer_id": 1,
        "phone": "+1-415-555-9999",
    })
    assert c_res["ok"] is True
    assert c_res["phone"] == "+1-415-555-9999"


def test_cancellation_only_when_placed_or_packed(db_session):
    ctx1 = ToolContext(db=db_session, customer_id=1, conversation_id=None)
    # Order 1004 is 'placed' -> allowed
    ok_cancel = execute_tool(ctx1, "request_cancellation", {"order_id": "1004"})
    assert ok_cancel["ok"] is True
    assert ok_cancel["new_status"] == "cancelled"

    # Order 1001 is 'shipped' -> blocked
    bad_cancel = execute_tool(ctx1, "request_cancellation", {"order_id": "1001"})
    assert bad_cancel["ok"] is False
    assert bad_cancel["error"] == "CANCELLATION_BLOCKED"

    # Order 1005 belongs to customer 2 and is 'packed' -> allowed for customer 2
    ctx2 = ToolContext(db=db_session, customer_id=2, conversation_id=None)
    ok_packed = execute_tool(ctx2, "request_cancellation", {"order_id": "1005"})
    assert ok_packed["ok"] is True
    assert ok_packed["previous_status"] == "packed"
