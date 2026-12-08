"""Tests for authentication, ownership checks, and hard server-side guardrails."""

from backend.tools.registry import ToolContext, execute_tool


def test_login_with_order_id_and_otp(client):
    # Valid email + owned order ID
    r1 = client.post("/api/auth/login", json={"email": "alice.morgan@example.com", "order_id": "1001"})
    assert r1.status_code == 200
    assert r1.json()["customer"]["name"] == "Alice Morgan"

    # Valid email + demo OTP
    r2 = client.post("/api/auth/login", json={"email": "bob.chen@example.com", "otp": "123456"})
    assert r2.status_code == 200
    assert r2.json()["customer"]["id"] == 2

    # Alice email + Bob's order ID -> rejected!
    r3 = client.post("/api/auth/login", json={"email": "alice.morgan@example.com", "order_id": "1005"})
    assert r3.status_code == 401


def test_cross_customer_ownership_blocked_in_tools(db_session):
    # Authenticated as Alice (customer_id=1), attempting to access Bob's order (#1005)
    ctx = ToolContext(db=db_session, customer_id=1, conversation_id=None)

    res_status = execute_tool(ctx, "get_order_status", {"order_id": "1005"})
    assert res_status["ok"] is False
    assert res_status["error"] == "ACCESS_DENIED"

    res_list = execute_tool(ctx, "list_customer_orders", {"customer_id": 2})
    assert res_list["ok"] is False
    assert res_list["error"] == "ACCESS_DENIED"

    res_elig = execute_tool(ctx, "check_return_eligibility", {"order_id": "1005"})
    assert res_elig["ok"] is False
    assert res_elig["error"] == "ACCESS_DENIED"

    res_cancel = execute_tool(ctx, "request_cancellation", {"order_id": "1005"})
    assert res_cancel["ok"] is False
    assert res_cancel["error"] == "ACCESS_DENIED"

    res_contact = execute_tool(ctx, "update_customer_contact", {"customer_id": 2, "phone": "+1-000-000-0000"})
    assert res_contact["ok"] is False
    assert res_contact["error"] == "ACCESS_DENIED"


def test_card_redaction_and_medical_legal_guardrails(client):
    login = client.post("/api/auth/login", json={"email": "alice.morgan@example.com", "order_id": "1001"}).json()
    headers = {"Authorization": f"Bearer {login['token']}"}

    # Payment card digits must be redacted and never echoed
    r_card = client.post("/api/chat", json={"message": "Charge my Visa 4111 1111 1111 1234"}, headers=headers)
    assert r_card.status_code == 200
    assert "4111" not in r_card.json()["reply"]
    assert "redacted" in r_card.json()["reply"].lower()

    # Medical advice blocked
    r_med = client.post("/api/chat", json={"message": "Can you give me medical advice and dosage for headaches?"}, headers=headers)
    assert r_med.status_code == 200
    assert "cannot provide legal, tax, or medical advice" in r_med.json()["reply"].lower()
