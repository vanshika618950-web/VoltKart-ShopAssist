"""Safe read-only agent tools backed by SQLite with strict ownership checks."""

from datetime import datetime, timezone
import json
import re
from typing import Any, Optional
from sqlalchemy.orm import Session

from backend.auth import parse_order_id
from backend.config import settings
from backend.models import Customer, FAQ, Order, OrderItem, Policy, Product


def _to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_order(order: Order) -> dict[str, Any]:
    items = []
    for item in order.items:
        prod_name = item.product.name if item.product else f"Product #{item.product_id}"
        items.append({
            "product_id": item.product_id,
            "product_name": prod_name,
            "qty": item.qty,
            "unit_price": item.price,
            "subtotal": round(item.qty * item.price, 2),
        })
    return {
        "order_id": order.id,
        "customer_id": order.customer_id,
        "status": order.status,
        "total": round(order.total, 2),
        "placed_at": order.placed_at.isoformat() if order.placed_at else None,
        "eta": order.eta.isoformat() if order.eta else None,
        "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
        "tracking_no": order.tracking_no,
        "high_value": order.total > settings.high_value_order_threshold,
        "items": items,
    }


def get_order_status(db: Session, authenticated_customer_id: int, order_id: str | int) -> dict[str, Any]:
    """Fetch order status, ETA, tracking number, and items for an order owned by the customer."""
    oid = parse_order_id(order_id)
    if oid is None:
        return {"ok": False, "error": "INVALID_ORDER_ID", "message": f"'{order_id}' is not a valid order ID."}

    order = db.query(Order).filter(Order.id == oid).first()
    if not order:
        return {"ok": False, "error": "ORDER_NOT_FOUND", "message": f"Order #{oid} was not found."}

    if order.customer_id != authenticated_customer_id:
        return {
            "ok": False,
            "error": "ACCESS_DENIED",
            "message": f"Order #{oid} does not belong to your verified account. I cannot access other customers' orders.",
        }

    return {"ok": True, "order": _format_order(order)}


def list_customer_orders(db: Session, authenticated_customer_id: int, customer_id: Optional[int] = None) -> dict[str, Any]:
    """List all orders belonging to the authenticated customer."""
    if customer_id is not None and int(customer_id) != authenticated_customer_id:
        return {
            "ok": False,
            "error": "ACCESS_DENIED",
            "message": "You can only view orders belonging to your own verified account.",
        }

    orders = (
        db.query(Order)
        .filter(Order.customer_id == authenticated_customer_id)
        .order_by(Order.placed_at.desc())
        .all()
    )
    return {
        "ok": True,
        "customer_id": authenticated_customer_id,
        "count": len(orders),
        "orders": [_format_order(o) for o in orders],
    }


def search_products(
    db: Session,
    authenticated_customer_id: int,
    query: str,
    category: Optional[str] = None,
    max_price: Optional[float] = None,
) -> dict[str, Any]:
    """Search VoltKart product catalog by keyword, optional category, and optional max_price."""
    del authenticated_customer_id  # Public catalog read
    q = (query or "").strip().lower()
    products_q = db.query(Product)

    if category:
        cat_clean = category.strip().lower()
        aliases = {
            "phone": "phones",
            "smartphone": "phones",
            "smartphones": "phones",
            "laptop": "laptops",
            "notebook": "laptops",
            "headphone": "headphones",
            "earbuds": "headphones",
            "earphones": "headphones",
            "accessory": "accessories",
            "charger": "accessories",
        }
        cat_clean = aliases.get(cat_clean, cat_clean)
        products_q = products_q.filter(Product.category == cat_clean)

    if max_price is not None:
        products_q = products_q.filter(Product.price <= float(max_price))

    all_candidates = products_q.all()
    tokens = [t for t in re.split(r"\W+", q) if len(t) >= 2]
    # Generic words that shouldn't fail match when category/max_price is given
    stop_words = {"find", "show", "recommend", "best", "good", "cheap", "under", "below", "with", "for", "need", "want", "looking", "buy", "product", "products", "any", "the", "and"}
    meaningful_tokens = [t for t in tokens if t not in stop_words]

    scored = []
    for p in all_candidates:
        haystack = f"{p.name} {p.category} {p.specs_json}".lower()
        if not meaningful_tokens:
            score = 1
        else:
            score = sum(1 for tok in meaningful_tokens if tok in haystack)
        if score > 0:
            scored.append((score, p.stock > 0, -p.price, p))

    scored.sort(key=lambda x: (-x[0], -int(x[1]), x[2]))
    results = []
    for _, _, _, p in scored[:8]:
        results.append({
            "product_id": p.id,
            "name": p.name,
            "category": p.category,
            "price": round(p.price, 2),
            "stock": p.stock,
            "in_stock": p.stock > 0,
            "specs": json.loads(p.specs_json or "{}"),
            "warranty_months": p.warranty_months,
        })

    return {
        "ok": True,
        "query": query,
        "category": category,
        "max_price": max_price,
        "count": len(results),
        "products": results,
    }


def get_product_details(db: Session, authenticated_customer_id: int, product_id: int) -> dict[str, Any]:
    """Get full specifications, price, stock, and warranty for a specific product."""
    del authenticated_customer_id
    product = db.query(Product).filter(Product.id == int(product_id)).first()
    if not product:
        return {"ok": False, "error": "PRODUCT_NOT_FOUND", "message": f"Product #{product_id} was not found in our catalog."}

    return {
        "ok": True,
        "product": {
            "product_id": product.id,
            "name": product.name,
            "category": product.category,
            "price": round(product.price, 2),
            "stock": product.stock,
            "in_stock": product.stock > 0,
            "specs": json.loads(product.specs_json or "{}"),
            "warranty_months": product.warranty_months,
        },
    }


def check_stock(db: Session, authenticated_customer_id: int, product_id: int) -> dict[str, Any]:
    """Check current inventory level for a specific product."""
    del authenticated_customer_id
    product = db.query(Product).filter(Product.id == int(product_id)).first()
    if not product:
        return {"ok": False, "error": "PRODUCT_NOT_FOUND", "message": f"Product #{product_id} was not found."}

    if product.stock <= 0:
        availability = "out_of_stock"
    elif product.stock <= 10:
        availability = "low_stock"
    else:
        availability = "in_stock"

    return {
        "ok": True,
        "product_id": product.id,
        "name": product.name,
        "stock": product.stock,
        "availability": availability,
    }


def search_faq(db: Session, authenticated_customer_id: int, query: str) -> dict[str, Any]:
    """Search VoltKart FAQ entries by keyword similarity."""
    del authenticated_customer_id
    q = (query or "").strip().lower()
    tokens = [t for t in re.split(r"\W+", q) if len(t) >= 2]
    stop = {"how", "what", "when", "where", "why", "can", "does", "the", "are", "you", "your", "for", "with", "this", "that", "have"}
    keywords = [t for t in tokens if t not in stop]

    faqs = db.query(FAQ).all()
    scored = []
    for f in faqs:
        text = f"{f.question} {f.answer} {f.category}".lower()
        score = sum(2 if kw in f.question.lower() else 1 for kw in keywords if kw in text)
        if score > 0:
            scored.append((score, f))

    scored.sort(key=lambda x: -x[0])
    matches = [
        {
            "faq_id": f.id,
            "category": f.category,
            "question": f.question,
            "answer": f.answer,
        }
        for _, f in scored[:5]
    ]
    return {"ok": True, "query": query, "count": len(matches), "faqs": matches}


def get_policy(db: Session, authenticated_customer_id: int, policy_type: str) -> dict[str, Any]:
    """Retrieve VoltKart store policies by type (return|refund|shipping|warranty|cancellation)."""
    del authenticated_customer_id
    ptype = (policy_type or "").strip().lower()
    aliases = {
        "returns": "return",
        "refunds": "refund",
        "cancellations": "cancellation",
        "cancel": "cancellation",
        "warranties": "warranty",
        "delivery": "shipping",
    }
    ptype = aliases.get(ptype, ptype)

    policies = db.query(Policy).filter(Policy.type == ptype).all()
    if not policies:
        return {
            "ok": False,
            "error": "POLICY_NOT_FOUND",
            "message": f"No policy found for type '{policy_type}'. Valid types: return, refund, shipping, warranty, cancellation.",
        }

    return {
        "ok": True,
        "policy_type": ptype,
        "policies": [
            {
                "id": p.id,
                "type": p.type,
                "title": p.title,
                "body": p.body,
                "window_days": p.window_days,
            }
            for p in policies
        ],
    }


def check_return_eligibility(db: Session, authenticated_customer_id: int, order_id: str | int) -> dict[str, Any]:
    """Check whether an order is eligible for return based on status, delivery date, and return policy window."""
    oid = parse_order_id(order_id)
    if oid is None:
        return {"ok": False, "error": "INVALID_ORDER_ID", "message": f"'{order_id}' is not a valid order ID."}

    order = db.query(Order).filter(Order.id == oid).first()
    if not order:
        return {"ok": False, "error": "ORDER_NOT_FOUND", "message": f"Order #{oid} was not found."}

    if order.customer_id != authenticated_customer_id:
        return {
            "ok": False,
            "error": "ACCESS_DENIED",
            "message": f"Order #{oid} does not belong to your verified account.",
        }

    return_policy = db.query(Policy).filter(Policy.type == "return").order_by(Policy.id.asc()).first()
    window_days = return_policy.window_days if return_policy else 14

    if order.status in ("cancelled", "returned"):
        return {
            "ok": True,
            "order_id": order.id,
            "eligible": False,
            "status": order.status,
            "window_days": window_days,
            "reason": f"Order #{order.id} is already '{order.status}' and cannot be returned.",
        }

    if order.status != "delivered":
        return {
            "ok": True,
            "order_id": order.id,
            "eligible": False,
            "status": order.status,
            "window_days": window_days,
            "reason": f"Order #{order.id} is currently '{order.status}' and has not been delivered yet.",
        }

    delivered_dt = _to_utc(order.delivered_at) or _to_utc(order.eta)
    if not delivered_dt:
        return {
            "ok": True,
            "order_id": order.id,
            "eligible": False,
            "status": order.status,
            "window_days": window_days,
            "reason": "Delivery date is missing on record; specialist review is required.",
        }

    days_since_delivery = (datetime.now(timezone.utc) - delivered_dt).total_seconds() / 86400.0
    days_int = int(days_since_delivery)
    eligible = days_since_delivery <= float(window_days)
    high_value = order.total > settings.high_value_order_threshold

    if eligible:
        reason = (
            f"Eligible for return: delivered {days_int} day(s) ago, within the {window_days}-day return window."
        )
        if high_value:
            reason += f" Note: Order total (${order.total:,.2f}) exceeds ${settings.high_value_order_threshold:,.0f} and requires specialist sign-off."
    else:
        reason = (
            f"Not eligible: delivered {days_int} day(s) ago, which exceeds VoltKart's {window_days}-day return window."
        )

    return {
        "ok": True,
        "order_id": order.id,
        "eligible": eligible,
        "status": order.status,
        "delivered_at": delivered_dt.isoformat(),
        "days_since_delivery": days_int,
        "window_days": window_days,
        "high_value_requires_specialist": high_value,
        "reason": reason,
    }
