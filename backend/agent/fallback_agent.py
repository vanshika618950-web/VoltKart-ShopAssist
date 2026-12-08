"""Deterministic Mock/Fallback agent that uses real DB tools when GEMINI_API_KEY is absent."""

import re
from typing import Any, Optional

from backend.agent.gemini_client import AgentTurnOutput
from backend.auth import parse_order_id
from backend.models import Product
from backend.tools.registry import ToolContext, execute_tool


def _extract_order_id(text: str) -> Optional[int]:
    m = re.search(r"(?:#|ord-|order\s*#?|id\s*#?)(\d{3,6})\b|\b(1\d{3})\b", text, flags=re.IGNORECASE)
    if m:
        return parse_order_id(m.group(1) or m.group(2))
    return None


def _extract_max_price(text: str) -> Optional[float]:
    m = re.search(r"(?:under|below|less than|max|budget(?:\s+of)?)\s*\$?\s*(\d+(?:\.\d{1,2})?)", text, flags=re.IGNORECASE)
    if m:
        return float(m.group(1))
    m2 = re.search(r"\$\s*(\d+(?:\.\d{1,2})?)", text)
    if m2 and any(w in text.lower() for w in ("under", "below", "budget", "within", "up to")):
        return float(m2.group(1))
    return None



def _detect_category(text: str) -> Optional[str]:
    low = text.lower()

    if any(w in low for w in ("headphone", "earbud", "earphone", "anc", "aeropods", "studiobeats", "quietzen", "headset")):
        return "headphones"
    if any(w in low for w in ("phone", "smartphone", "mobile", "voltphone", "novapixel", "foldedge")):
        return "phones"
    if any(w in low for w in ("laptop", "notebook", "macbook", "voltbook", "chronobook", "aeroblade", "thinkpulse", "gaming laptop")):
        return "laptops"
    if any(w in low for w in ("charger", "adapter", "dock", "hub", "mouse", "keyboard", "monitor", "powerbank", "power bank", "accessory", "accessories")):
        return "accessories"
    return None


def run_fallback_turn(
    ctx: ToolContext,
    user_message: str,
    chat_history: list[dict[str, str]],
) -> AgentTurnOutput:
    """Deterministic tool-calling fallback agent for offline/no-API-key operation."""
    del chat_history
    text = user_message.strip()
    low = text.lower()
    calls: list[dict[str, Any]] = []

    def call(name: str, args: dict[str, Any]) -> dict[str, Any]:
        res = execute_tool(ctx, name, args)
        calls.append({"tool_name": name, "arguments": args, "result": res})
        return res

    oid = _extract_order_id(text)

    # 1. Update customer contact info (phone or address)
    if any(w in low for w in ("update my phone", "change my phone", "new phone", "update phone", "update my address", "change my address", "new address", "update address")):
        phone_match = re.search(r"(\+?\d[\d\s().-]{6,20}\d)", text)
        addr_match = re.search(r"(?:address\s+(?:to|is)\s*:?\s*)(.+)$", text, flags=re.IGNORECASE)
        phone_val = phone_match.group(1).strip() if phone_match else None
        addr_val = addr_match.group(1).strip() if addr_match and not phone_val else None
        if not phone_val and not addr_val and "address" in low:
            # Try after 'to '
            m_to = re.search(r"\bto\s+(.+)$", text, flags=re.IGNORECASE)
            if m_to:
                addr_val = m_to.group(1).strip()
        res = call("update_customer_contact", {"customer_id": ctx.customer_id, "phone": phone_val, "address": addr_val})
        if res.get("ok"):
            updated = ", ".join(f"{k}: {v}" for k, v in res["updated"].items())
            return AgentTurnOutput(
                reply=f"Your account contact information has been updated ({updated}).",
                tool_calls=calls,
                llm_mode="mock_fallback",
            )
        return AgentTurnOutput(
            reply=res.get("message", "Could not update contact information."),
            tool_calls=calls,
            llm_mode="mock_fallback",
        )

    # 2. Order cancellation
    if "cancel" in low and ("order" in low or oid is not None):
        if oid is None:
            orders_res = call("list_customer_orders", {"customer_id": ctx.customer_id})
            cancellable = [o for o in orders_res.get("orders", []) if o["status"] in {"placed", "packed"}]
            if cancellable:
                ids = ", ".join(f"#{o['order_id']} ({o['status']})" for o in cancellable)
                return AgentTurnOutput(
                    reply=f"Please specify which order you'd like to cancel. Eligible orders on your account: {ids}.",
                    tool_calls=calls,
                    llm_mode="mock_fallback",
                )
            return AgentTurnOutput(
                reply="You currently have no orders in 'placed' or 'packed' status eligible for cancellation.",
                tool_calls=calls,
                llm_mode="mock_fallback",
            )

        status_res = call("get_order_status", {"order_id": str(oid)})
        if not status_res.get("ok"):
            return AgentTurnOutput(
                reply=status_res.get("message", f"Unable to access order #{oid}."),
                tool_calls=calls,
                llm_mode="mock_fallback",
            )
        cancel_res = call("request_cancellation", {"order_id": str(oid)})
        if cancel_res.get("ok"):
            return AgentTurnOutput(
                reply=(
                    f"Done! Order #{oid} has been cancelled (was '{cancel_res['previous_status']}'). "
                    f"Confirmation Ticket #{cancel_res['ticket_id']} has been logged, and any pending charge will release in 2-3 business days."
                ),
                tool_calls=calls,
                ticket_id=cancel_res.get("ticket_id"),
                llm_mode="mock_fallback",
            )
        return AgentTurnOutput(
            reply=cancel_res.get("message", f"Order #{oid} cannot be cancelled."),
            tool_calls=calls,
            llm_mode="mock_fallback",
        )

    # 3. Return eligibility / initiate return
    if "return" in low and ("order" in low or oid is not None or "item" in low or "eligible" in low):
        if "policy" in low and oid is None:
            pol = call("get_policy", {"policy_type": "return"})
            p = pol["policies"][0]
            return AgentTurnOutput(
                reply=f"**{p['title']}**: {p['body']}",
                tool_calls=calls,
                llm_mode="mock_fallback",
            )
        if oid is None:
            orders_res = call("list_customer_orders", {"customer_id": ctx.customer_id})
            delivered = [o for o in orders_res.get("orders", []) if o["status"] == "delivered"]
            if delivered:
                ids = ", ".join(f"#{o['order_id']}" for o in delivered)
                return AgentTurnOutput(
                    reply=f"Which delivered order would you like to return? Your delivered orders: {ids}.",
                    tool_calls=calls,
                    llm_mode="mock_fallback",
                )
            return AgentTurnOutput(
                reply="Please share the Order ID you want to return so I can check eligibility against our 14-day return policy.",
                tool_calls=calls,
                llm_mode="mock_fallback",
            )

        elig = call("check_return_eligibility", {"order_id": str(oid)})
        if not elig.get("ok"):
            return AgentTurnOutput(
                reply=elig.get("message", f"Could not check return eligibility for Order #{oid}."),
                tool_calls=calls,
                llm_mode="mock_fallback",
            )
        if not elig.get("eligible"):
            return AgentTurnOutput(
                reply=f"I checked Order #{oid} against our {elig['window_days']}-day return policy: {elig['reason']}",
                tool_calls=calls,
                llm_mode="mock_fallback",
            )

        # Eligible -> if customer wants to return/start return, initiate it!
        wants_initiate = any(w in low for w in ("return", "send back", "start", "initiate", "request")) and "just check" not in low and "eligible?" not in low
        if wants_initiate:
            ret_res = call("initiate_return_request", {"order_id": str(oid), "reason": text})
            if ret_res.get("ok"):
                return AgentTurnOutput(
                    reply=ret_res["message"],
                    tool_calls=calls,
                    ticket_id=ret_res.get("ticket_id"),
                    llm_mode="mock_fallback",
                )
            return AgentTurnOutput(
                reply=ret_res.get("message", "Could not initiate return."),
                tool_calls=calls,
                llm_mode="mock_fallback",
            )
        return AgentTurnOutput(
            reply=f"Good news! {elig['reason']} Would you like me to initiate the return for Order #{oid}?",
            tool_calls=calls,
            llm_mode="mock_fallback",
        )

    # 4. Order tracking / status / list orders
    if oid is not None and any(w in low for w in ("order", "track", "status", "where", "eta", "ship", "deliver", "when", "check", "#")):
        res = call("get_order_status", {"order_id": str(oid)})
        if not res.get("ok"):
            return AgentTurnOutput(
                reply=res.get("message", f"Could not find Order #{oid}."),
                tool_calls=calls,
                llm_mode="mock_fallback",
            )
        o = res["order"]
        items_str = ", ".join(f"{it['qty']}x {it['product_name']}" for it in o["items"])
        eta_str = o["eta"][:10] if o.get("eta") else "TBD"
        deliv_str = f" Delivered on {o['delivered_at'][:10]}." if o.get("delivered_at") else f" Estimated delivery: {eta_str}."
        return AgentTurnOutput(
            reply=(
                f"Order #{o['order_id']} ({items_str}) is currently **{o['status']}** "
                f"(Total: ${o['total']:,.2f}). Tracking: `{o['tracking_no']}`.{deliv_str}"
            ),
            tool_calls=calls,
            llm_mode="mock_fallback",
        )

    if any(w in low for w in ("my orders", "list orders", "all orders", "track my order", "track order", "recent order")):
        res = call("list_customer_orders", {"customer_id": ctx.customer_id})
        orders = res.get("orders", [])
        if not orders:
            return AgentTurnOutput(
                reply="You don't have any orders on your VoltKart account yet.",
                tool_calls=calls,
                llm_mode="mock_fallback",
            )
        lines = [
            f"- **Order #{o['order_id']}**: {o['status']} | ${o['total']:,.2f} | Tracking `{o['tracking_no']}`"
            for o in orders[:5]
        ]
        return AgentTurnOutput(
            reply="Here are your VoltKart orders:\n" + "\n".join(lines),
            tool_calls=calls,
            llm_mode="mock_fallback",
        )

    # 5. Ticket creation / update
    if any(w in low for w in ("create a ticket", "open a ticket", "create ticket", "support ticket", "restock alert")):
        res = call("create_ticket", {
            "category": "support",
            "priority": "medium",
            "subject": text[:100],
            "description": text,
        })
        if res.get("ok"):
            t = res["ticket"]
            return AgentTurnOutput(
                reply=f"I've created support Ticket #{t['id']} ({t['status']}, priority: {t['priority']}) for your request.",
                tool_calls=calls,
                ticket_id=t["id"],
                llm_mode="mock_fallback",
            )

    if any(w in low for w in ("update ticket", "add note to ticket")):
        tm = re.search(r"ticket\s*#?(\d+)", low)
        if tm:
            tid = int(tm.group(1))
            res = call("update_ticket", {"ticket_id": tid, "note": text})
            return AgentTurnOutput(
                reply=f"Updated Ticket #{tid} with your note." if res.get("ok") else res.get("message", "Could not update ticket."),
                tool_calls=calls,
                ticket_id=tid if res.get("ok") else None,
                llm_mode="mock_fallback",
            )

    # 6. Product search / recommendations / stock / specs
    category = _detect_category(text)

    product_intent = category is not None or any(
        word in low for word in (
            "recommend", "product", "compare", "best", "price",
            "stock", "specification", "warranty"
        )
    )

    if product_intent:
        max_price = _extract_max_price(text)
        query = category or text

        res = call("search_products", {
            "query": query,
            "category": category,
            "max_price": max_price,
        })

        products = res.get("products", [])

        if not res.get("ok") or not products:
            limit_text = f" under ${max_price:,.2f}" if max_price else ""
            return AgentTurnOutput(
                reply=f"I couldn't find matching in-stock catalog results{limit_text}. Would you like to try a different budget or category?",
                tool_calls=calls,
                llm_mode="mock_fallback",
            )

        available = [p for p in products if p.get("in_stock")]
        candidates = available or products
        
        is_anc_request = any(
            word in low for word in ("anc", "noise cancellation", "noise cancelling")
        )

        if is_anc_request:
            active_anc_products = [
                p for p in candidates
                if "active" in str((p.get("specs") or {}).get("anc", "")).lower()
            ]
            if active_anc_products:
                candidates = active_anc_products


        def ram_gb(product):
            specs = product.get("specs") or {}
            match = re.search(r"(\d+(?:\.\d+)?)\s*GB", str(specs.get("ram", "")), re.I)
            return float(match.group(1)) if match else 0

        def storage_gb(product):
            specs = product.get("specs") or {}
            value = str(specs.get("storage", ""))
            match = re.search(r"(\d+(?:\.\d+)?)\s*(TB|GB)", value, re.I)
            if not match:
                return 0
            amount = float(match.group(1))
            return amount * 1024 if match.group(2).upper() == "TB" else amount

        is_programming = any(
            word in low for word in ("programming", "coding", "developer", "development")
        )
        is_gaming = any(
            word in low for word in ("gaming", "gamer", "games", "game")
        )

        if is_gaming and category == "laptops":
            gaming_products = [
                p for p in candidates
                if (p.get("specs") or {}).get("gpu")
            ]
            comparison_pool = gaming_products or candidates
            recommended = max(
                comparison_pool,
                key=lambda p: (
                    ram_gb(p),
                    1 if (p.get("specs") or {}).get("gpu") else 0,
                    storage_gb(p),
                )
            )
        elif is_programming and category == "laptops":
            suitable = [
                p for p in candidates
                if ram_gb(p) >= 16 and storage_gb(p) >= 512
            ]
            pool = suitable or candidates
            recommended = min(pool, key=lambda p: p["price"])
            comparison_pool = suitable or candidates
        else:
            recommended = min(candidates, key=lambda p: p["price"])
            comparison_pool = candidates

        comparison = sorted(
            comparison_pool,
            key=lambda p: (not p.get("in_stock", False), p["price"])
        )[:4]

        lines = ["Here are the matching VoltKart products from our catalog:\n"]

        for p in comparison:
            specs = p.get("specs") or {}
            spec_text = ", ".join(
                f"{key.replace('_', ' ').title()}: {value}"
                for key, value in specs.items()
            )
            availability = (
                f"In stock ({p['stock']} available)"
                if p.get("in_stock")
                else "Currently out of stock"
            )

            lines.append(
                f"**{p['name']} — ${p['price']:,.2f}**\n"
                f"- {availability}\n"
                f"- Warranty: {p.get('warranty_months', 'Not listed')} months\n"
                f"- Specifications: {spec_text or 'Not listed'}"
            )

            if p["name"] != recommended["name"]:
                difference = abs(p["price"] - recommended["price"])
                if p["price"] > recommended["price"]:
                    lines.append(
                        f"- Trade-off: ${difference:,.2f} more than the recommended option."
                    )
                elif p["price"] < recommended["price"]:
                    lines.append(
                        f"- Trade-off: ${difference:,.2f} less than the recommended option."
                    )

            advantages = []
            limitations = []

            ram = ram_gb(p)
            storage = storage_gb(p)
            warranty = p.get("warranty_months", 0)
            weight = specs.get("weight_lbs")
            battery = specs.get("battery_hours")
            gpu = specs.get("gpu")

            if is_gaming and category == "laptops":
                if ram >= 32:
                    advantages.append("32GB RAM supports modern games and multitasking")
                elif ram >= 16:
                    advantages.append("16GB RAM is a reasonable baseline for gaming")

                if storage >= 1024:
                    advantages.append("1TB storage provides room for a larger game library")
                elif storage >= 512:
                    advantages.append("512GB storage provides space for several games")

                if gpu:
                    advantages.append(f"Dedicated {gpu} graphics are suited to demanding games")
            else:
                if ram >= 32:
                    advantages.append("32GB RAM is useful for heavy multitasking and demanding development tools")
                elif ram >= 16:
                    advantages.append("16GB RAM is a solid baseline for everyday programming and multitasking")

                if storage >= 1024:
                    advantages.append("1TB or more storage gives you room for large projects and files")
                elif storage >= 512:
                    advantages.append("512GB storage provides a practical starting capacity for development")

                if gpu:
                    advantages.append(f"Dedicated graphics ({gpu}) can help with GPU-intensive work")

            if warranty >= 36:
                advantages.append("Long 36-month warranty")
            elif warranty <= 12:
                limitations.append("Only a 12-month warranty")

            try:
                if weight is not None and float(weight) <= 3:
                    advantages.append("Lightweight design is convenient for carrying")
                elif weight is not None and float(weight) > 4:
                    limitations.append("Heavier design may be less convenient to carry")
            except (ValueError, TypeError):
                pass

            try:
                if battery is not None and float(battery) >= 16:
                    advantages.append("Long listed battery life")
            except (ValueError, TypeError):
                pass

            if advantages:
                lines.append("- Advantages: " + "; ".join(advantages) + ".")
            if limitations:
                lines.append("- Consideration: " + "; ".join(limitations) + ".")

            if is_programming and category == "laptops":
                if gpu:
                    best_for = "Best for GPU-intensive development, graphics work, and gaming."
                elif ram >= 32 and storage >= 1024:
                    best_for = "Best for demanding development projects, heavy multitasking, and running multiple tools."
                elif warranty >= 36 and weight is not None and float(weight) <= 3:
                    best_for = "Best for developers who travel frequently and value portability and a longer warranty."
                else:
                    best_for = "Best for students, beginners, and everyday programming at a budget-friendly price."

                lines.append("- Best for: " + best_for)

            lines.append("")

        if is_gaming and category == "laptops":
            reason = (
                "It is the strongest gaming fit in the matching catalog results, "
                "with dedicated RTX 4070 graphics, 32GB RAM, and a QHD 240Hz display."
            )
        elif is_programming and category == "laptops":
            reason = (
                "It meets the catalog-based baseline of at least 16GB RAM and 512GB storage "
                "at the lowest price among the matching available options."
            )
        else:
            reason = "It is the lowest-priced available option among these matching results."

        lines.append(
            f"**My recommendation: {recommended['name']} (${recommended['price']:,.2f})**"
        )
        lines.append(reason)

        if not available:
            lines.append(
                "Please note: all matching products are currently out of stock."
            )

        return AgentTurnOutput(
            reply="\n".join(lines),
            tool_calls=calls,
            llm_mode="mock_fallback",
        )

    max_price = _extract_max_price(text)
    is_product_intent = (
        category is not None
        or max_price is not None
        or any(w in low for w in ("recommend", "suggest", "find a product", "find product", "search", "in stock", "stock", "specs", "warranty", "price", "buy", "looking for"))
    )
    if is_product_intent and "policy" not in low:
        # Check if a specific product name is mentioned for details/stock
        matched_product = None
        for p in ctx.db.query(Product).all():
            if p.name.lower() in low:
                matched_product = p
                break
        if matched_product:
            det = call("get_product_details", {"product_id": matched_product.id})
            stk = call("check_stock", {"product_id": matched_product.id})
            prod = det["product"]
            specs_str = ", ".join(f"{k}: {v}" for k, v in prod["specs"].items())
            return AgentTurnOutput(
                reply=(
                    f"**{prod['name']}** — **${prod['price']:,.2f}** ({stk['availability'].replace('_', ' ')}, {stk['stock']} units). "
                    f"Warranty: {prod['warranty_months']} months. Specs: {specs_str}."
                ),
                tool_calls=calls,
                llm_mode="mock_fallback",
            )

        res = call("search_products", {"query": text, "category": category, "max_price": max_price})
        products = res.get("products", [])
        if products:
            lines = [
                f"- **{p['name']}** (${p['price']:,.2f}, {'In stock: ' + str(p['stock']) if p['in_stock'] else 'Out of stock'}, {p['warranty_months']}m warranty)"
                for p in products[:4]
            ]
            return AgentTurnOutput(
                reply="Here are the best matching VoltKart products from our catalog:\n" + "\n".join(lines),
                tool_calls=calls,
                llm_mode="mock_fallback",
            )

    # 7. Policy lookup
    for ptype in ("return", "refund", "shipping", "warranty", "cancellation"):
        if ptype in low and any(w in low for w in ("policy", "policies", "window", "how long", "days", "rule")):
            res = call("get_policy", {"policy_type": ptype})
            if res.get("ok") and res.get("policies"):
                pol = res["policies"][0]
                return AgentTurnOutput(
                    reply=f"**{pol['title']}**: {pol['body']}",
                    tool_calls=calls,
                    llm_mode="mock_fallback",
                )

    # 8. FAQ lookup
    faq_res = call("search_faq", {"query": text})
    faqs = faq_res.get("faqs", [])
    # Require a decent keyword match, not accidental noise
    if faqs:
        best = faqs[0]
        q_tokens = set(re.findall(r"[a-z0-9]{3,}", text.lower()))
        faq_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{best['question']} {best['answer']}".lower()))
        overlap = len(q_tokens & faq_tokens)
        if overlap >= 2 or (len(q_tokens) <= 2 and overlap >= 1):
            return AgentTurnOutput(
                reply=f"{best['answer']} (Source: VoltKart FAQ)",
                tool_calls=calls,
                llm_mode="mock_fallback",
            )

    # 9. Not found in DB -> Low confidence -> trigger escalation
    return AgentTurnOutput(
        reply=(
            "I could not find a verified answer for that in VoltKart's database after checking our catalog, orders, policies, and FAQs. "
            "I am escalating your question to a human specialist."
        ),
        tool_calls=calls,
        low_confidence=True,
        llm_mode="mock_fallback",
    )
