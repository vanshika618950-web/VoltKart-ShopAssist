"""End-to-end scripted chat tests covering core support, sales, guardrails, escalation, and admin dashboard."""


def _login(client, email="alice.morgan@example.com", order_id="1001"):
    res = client.post("/api/auth/login", json={"email": email, "order_id": order_id})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_e2e_1_order_tracking(client):
    headers = _login(client)
    res = client.post("/api/chat", json={"message": "Where is my order #1001?"}, headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["escalated"] is False
    assert "shipped" in data["reply"].lower()
    assert "VK-TRK-990101" in data["reply"]
    assert any(tc["tool_name"] == "get_order_status" for tc in data["tool_calls"])


def test_e2e_2_return_approved_and_denied(client):
    headers = _login(client)
    # Approved: #1002 delivered 4 days ago
    r_ok = client.post("/api/chat", json={"message": "I want to return order #1002 because it hurts my ears"}, headers=headers)
    assert r_ok.status_code == 200
    d_ok = r_ok.json()
    assert d_ok["escalated"] is False
    assert d_ok["ticket_id"] is not None
    assert "approved" in d_ok["reply"].lower()

    # Denied: #1003 delivered 25 days ago (outside 14-day window)
    r_no = client.post("/api/chat", json={"message": "Please return order #1003"}, headers=headers)
    assert r_no.status_code == 200
    d_no = r_no.json()
    assert "14-day" in d_no["reply"]
    assert "not eligible" in d_no["reply"].lower() or "exceeds" in d_no["reply"].lower()


def test_e2e_3_product_recommendation(client):
    headers = _login(client)
    res = client.post("/api/chat", json={"message": "Recommend ANC headphones under $300"}, headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["escalated"] is False
    assert any(tc["tool_name"] == "search_products" for tc in data["tool_calls"])
    assert "AeroPods Pro 3" in data["reply"] or "StudioBeats Over-Ear" in data["reply"]


def test_e2e_4_cancellation_shipped_blocked_vs_placed_allowed(client):
    headers = _login(client)
    # Shipped order #1001 -> blocked
    r_block = client.post("/api/chat", json={"message": "Cancel order #1001"}, headers=headers)
    assert r_block.status_code == 200
    assert "cannot be cancelled" in r_block.json()["reply"].lower() or "escalated" in r_block.json()["reply"].lower()

    # Placed order #1004 -> allowed
    r_allow = client.post("/api/chat", json={"message": "Cancel order #1004"}, headers=headers)
    assert r_allow.status_code == 200
    d_allow = r_allow.json()
    assert "cancelled" in d_allow["reply"].lower()
    assert d_allow["ticket_id"] is not None


def test_e2e_5_angry_and_refund_escalations_appear_in_admin(client):
    headers = _login(client)
    # Angry customer
    r_angry = client.post("/api/chat", json={"message": "This is terrible and useless! Worst service ever!"}, headers=headers)
    assert r_angry.status_code == 200
    d_angry = r_angry.json()
    assert d_angry["escalated"] is True
    assert d_angry["ticket_id"] is not None
    assert d_angry["handoff_summary"]["priority"] == "high"

    # Refund request
    r_ref = client.post("/api/chat", json={"message": "I demand a refund for order #1002"}, headers=headers)
    assert r_ref.status_code == 200
    assert r_ref.json()["escalated"] is True

    # Unknown question -> low confidence escalation
    r_unk = client.post("/api/chat", json={"message": "Do you offer drone delivery to offshore oil rigs in Alaska?"}, headers=headers)
    assert r_unk.status_code == 200
    assert r_unk.json()["escalated"] is True

    # Other customer's order attempt -> blocked
    r_other = client.post("/api/chat", json={"message": "Check order #1005"}, headers=headers)
    assert r_other.status_code == 200
    assert "does not belong" in r_other.json()["reply"].lower()

    # Admin Dashboard reflects escalated conversations & supports human takeover + ticket audit log
    esc_list = client.get("/api/admin/conversations?status=escalated").json()["conversations"]
    assert any(c["id"] == d_angry["conversation_id"] for c in esc_list)

    reply_res = client.post(
        f"/api/admin/conversations/{d_angry['conversation_id']}/reply",
        json={"content": "Hi Alice, Alex here—taking care of this right away.", "admin_name": "Alex", "resolve_conversation": True},
    )
    assert reply_res.status_code == 200
    assert reply_res.json()["conversation_status"] == "resolved"

    tickets = client.get("/api/admin/tickets").json()["tickets"]
    target = next(t for t in tickets if t["id"] == d_angry["ticket_id"])
    assert target["status"] == "resolved"
    assert len(target["events"]) >= 2

    metrics = client.get("/api/admin/metrics").json()
    assert metrics["kpis"]["total_queries"] >= 6
