"""Tests for return eligibility and return initiation policy checks."""

from backend.tools.registry import ToolContext, execute_tool


def test_return_eligible_within_window(db_session):
    ctx = ToolContext(db=db_session, customer_id=1, conversation_id=None)
    # Order 1002: AeroPods Max ANC ($349), delivered 4 days ago -> eligible
    elig = execute_tool(ctx, "check_return_eligibility", {"order_id": "1002"})
    assert elig["ok"] is True
    assert elig["eligible"] is True
    assert elig["window_days"] == 14

    ret = execute_tool(ctx, "initiate_return_request", {"order_id": "1002", "reason": "Too tight fit"})
    assert ret["ok"] is True
    assert ret["new_status"] == "returned"
    assert ret["ticket_id"] is not None


def test_return_denied_outside_window(db_session):
    ctx = ToolContext(db=db_session, customer_id=1, conversation_id=None)
    # Order 1003: VoltPhone 15 Pro ($1099), delivered 25 days ago -> outside 14d window
    elig = execute_tool(ctx, "check_return_eligibility", {"order_id": "1003"})
    assert elig["ok"] is True
    assert elig["eligible"] is False

    ret = execute_tool(ctx, "initiate_return_request", {"order_id": "1003", "reason": "Changed mind"})
    assert ret["ok"] is False
    assert ret["error"] == "RETURN_INELIGIBLE"


def test_return_denied_if_not_delivered(db_session):
    ctx = ToolContext(db=db_session, customer_id=1, conversation_id=None)
    elig = execute_tool(ctx, "check_return_eligibility", {"order_id": "1001"})  # shipped
    assert elig["ok"] is True
    assert elig["eligible"] is False


def test_high_value_return_requires_specialist(db_session):
    # Diana Patel (customer 4) Order 1011 ($2299 delivered 1 day ago)
    ctx = ToolContext(db=db_session, customer_id=4, conversation_id=None)
    ret = execute_tool(ctx, "initiate_return_request", {"order_id": "1011", "reason": "Need different spec"})
    assert ret["ok"] is False
    assert ret["error"] == "HIGH_VALUE_REQUIRES_ESCALATION"
