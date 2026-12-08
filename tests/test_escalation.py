"""Tests for the dedicated escalation engine triggers and handoff generation."""

from backend.escalation.engine import evaluate_pre_turn_escalation, score_sentiment
from backend.models import Conversation, Message


def test_escalation_triggers(db_session):
    # Explicit human request
    d1 = evaluate_pre_turn_escalation(db_session, 1, None, "I want to talk to a human agent now")
    assert d1.should_escalate is True
    assert "explicit_human_request" in d1.triggers

    # Negative sentiment / anger
    assert score_sentiment("THIS IS TERRIBLE AND USELESS WORST SERVICE!!") < -0.5
    d2 = evaluate_pre_turn_escalation(db_session, 1, None, "THIS IS TERRIBLE AND USELESS WORST SERVICE!!")
    assert d2.should_escalate is True
    assert "negative_sentiment" in d2.triggers

    # Refund request
    d3 = evaluate_pre_turn_escalation(db_session, 1, None, "Please give me a refund for order #1002")
    assert d3.should_escalate is True
    assert "refund_request" in d3.triggers

    # Damaged item
    d4 = evaluate_pre_turn_escalation(db_session, 1, None, "My headphones arrived cracked and broken")
    assert d4.should_escalate is True
    assert "damaged_or_wrong_item" in d4.triggers

    # Legal threat
    d5 = evaluate_pre_turn_escalation(db_session, 1, None, "I will contact my lawyer and file a lawsuit")
    assert d5.should_escalate is True
    assert d5.urgency == "urgent"

    # Fraud / chargeback
    d6 = evaluate_pre_turn_escalation(db_session, 1, None, "There is an unauthorized charge, I am filing a chargeback")
    assert d6.should_escalate is True
    assert "fraud_or_chargeback" in d6.triggers

    # High value order issue (> $1500)
    d7 = evaluate_pre_turn_escalation(db_session, 1, None, "I have a problem with order #1001")
    assert d7.should_escalate is True
    assert "high_value_order" in d7.triggers

    # Simple read-only tracking on high-value order should NOT auto-escalate
    d8 = evaluate_pre_turn_escalation(db_session, 1, None, "Where is my order #1001?")
    assert d8.should_escalate is False


def test_repeated_frustration_escalation(db_session):
    conv = Conversation(customer_id=1, status="active")
    db_session.add(conv)
    db_session.commit()
    db_session.refresh(conv)

    for msg in ("Where is order 1001?", "Where is order 1001?", "Still not helping, where is order 1001?"):
        db_session.add(Message(conversation_id=conv.id, role="customer", content=msg))
    db_session.commit()

    d = evaluate_pre_turn_escalation(db_session, 1, conv.id, "Still waiting on order 1001 again!")
    assert d.should_escalate is True
    assert "repeated_frustration" in d.triggers
