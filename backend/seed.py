"""Deterministic database seeder for VoltKart ShopAssist."""

from datetime import datetime, timedelta, timezone
import json
from sqlalchemy.orm import Session

from backend.models import (
    Conversation,
    Customer,
    FAQ,
    Message,
    Order,
    OrderItem,
    Policy,
    Product,
    Ticket,
    TicketEvent,
)


def _dt(days_ago: float = 0.0, hours_ago: float = 0.0) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days_ago, hours=hours_ago)


def _dt_future(days_ahead: float = 0.0) -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=days_ahead)


def seed_database(db: Session) -> dict:
    """Seed realistic VoltKart data if DB is empty. Returns summary counts."""
    if db.query(Customer).count() > 0:
        return {"seeded": False, "customers": db.query(Customer).count()}

    # 1. Seed 15 Customers
    customers_data = [
        (1, "Alice Morgan", "alice.morgan@example.com", "+1-415-555-0101", "742 Market St, San Francisco, CA 94103", "vip", 180),
        (2, "Bob Chen", "bob.chen@example.com", "+1-206-555-0102", "410 Pine St, Seattle, WA 98101", "standard", 95),
        (3, "Carlos Rivera", "carlos.rivera@example.com", "+1-512-555-0103", "901 Congress Ave, Austin, TX 78701", "plus", 140),
        (4, "Diana Patel", "diana.patel@example.com", "+1-212-555-0104", "350 5th Ave, New York, NY 10118", "vip", 310),
        (5, "Ethan Brooks", "ethan.brooks@example.com", "+1-312-555-0105", "233 S Wacker Dr, Chicago, IL 60606", "standard", 45),
        (6, "Fatima Al-Sayed", "fatima.alsayed@example.com", "+1-617-555-0106", "100 Federal St, Boston, MA 02110", "plus", 210),
        (7, "Grace Kim", "grace.kim@example.com", "+1-408-555-0107", "2855 Stevens Creek Blvd, Santa Clara, CA 95050", "vip", 400),
        (8, "Henry Wilson", "henry.wilson@example.com", "+1-303-555-0108", "1700 Lincoln St, Denver, CO 80203", "standard", 60),
        (9, "Isabella Rossi", "isabella.rossi@example.com", "+1-305-555-0109", "1450 Brickell Ave, Miami, FL 33131", "plus", 120),
        (10, "Jamal Washington", "jamal.washington@example.com", "+1-404-555-0110", "191 Peachtree St, Atlanta, GA 30303", "standard", 75),
        (11, "Kavya Nair", "kavya.nair@example.com", "+1-650-555-0111", "1600 Amphitheatre Pkwy, Mountain View, CA 94043", "vip", 260),
        (12, "Liam O'Connor", "liam.oconnor@example.com", "+1-503-555-0112", "1120 NW Couch St, Portland, OR 97209", "standard", 30),
        (13, "Maya Lin", "maya.lin@example.com", "+1-858-555-0113", "4545 La Jolla Village Dr, San Diego, CA 92122", "plus", 155),
        (14, "Noah Goldstein", "noah.goldstein@example.com", "+1-215-555-0114", "1735 Market St, Philadelphia, PA 19103", "standard", 88),
        (15, "Sophia Martinez", "sophia.martinez@example.com", "+1-602-555-0115", "2 N Central Ave, Phoenix, AZ 85004", "plus", 190),
    ]
    for cid, name, email, phone, address, tier, days_ago in customers_data:
        db.add(Customer(
            id=cid, name=name, email=email, phone=phone,
            address=address, tier=tier, created_at=_dt(days_ago),
        ))

    # 2. Seed 30 Products (phones, laptops, headphones, accessories)
    products_data = [
        # Phones (8)
        (1, "VoltPhone 15 Pro", "phones", 1099.00, 24, {"display": "6.3\" OLED 120Hz", "chip": "V15 Neural", "storage": "256GB", "camera": "48MP Triple", "battery": "4400mAh", "5g": True}, 24),
        (2, "VoltPhone 15", "phones", 799.00, 42, {"display": "6.1\" OLED 90Hz", "chip": "V15", "storage": "128GB", "camera": "48MP Dual", "battery": "4100mAh", "5g": True}, 12),
        (3, "VoltPhone 15 Ultra", "phones", 1299.00, 12, {"display": "6.8\" LTPO AMOLED 120Hz", "chip": "V15 Max", "storage": "512GB", "camera": "200MP Periscope", "battery": "5200mAh", "5g": True}, 24),
        (4, "NovaPixel X8", "phones", 649.00, 31, {"display": "6.2\" OLED 120Hz", "chip": "Tensor G4", "storage": "128GB", "camera": "50MP AI", "battery": "4500mAh", "5g": True}, 12),
        (5, "NovaPixel X8 Pro", "phones", 899.00, 15, {"display": "6.7\" LTPO OLED", "chip": "Tensor G4", "storage": "256GB", "camera": "50MP + 48MP Telephoto", "battery": "5050mAh", "5g": True}, 24),
        (6, "VoltLite A5", "phones", 349.00, 58, {"display": "6.4\" LCD 90Hz", "chip": "SnapCore 7", "storage": "128GB", "battery": "5000mAh", "5g": True}, 12),
        (7, "FoldEdge Z4", "phones", 1599.00, 6, {"display": "7.6\" Foldable AMOLED", "chip": "V15 Max", "storage": "512GB", "stylus_support": True, "5g": True}, 24),
        (8, "VoltMini SE", "phones", 449.00, 0, {"display": "5.8\" OLED 60Hz", "chip": "V14", "storage": "128GB", "compact": True, "5g": True}, 12),

        # Laptops (8)
        (9, "VoltBook Pro 16", "laptops", 1899.00, 14, {"cpu": "M4 Pro 12-Core", "ram": "32GB", "storage": "1TB NVMe", "display": "16.2\" MiniLED 120Hz", "battery_hours": 18, "weight_lbs": 4.3}, 24),
        (10, "VoltBook Air 14", "laptops", 1199.00, 29, {"cpu": "M4 8-Core", "ram": "16GB", "storage": "512GB NVMe", "display": "14.2\" Liquid Retina", "battery_hours": 16, "weight_lbs": 2.7}, 12),
        (11, "AeroBlade Gaming 15", "laptops", 1699.00, 9, {"cpu": "Core Ultra 9", "gpu": "RTX 4070 8GB", "ram": "32GB DDR5", "storage": "1TB SSD", "display": "15.6\" QHD 240Hz"}, 24),
        (12, "ChronoBook Student 13", "laptops", 599.00, 45, {"cpu": "Core i5-14", "ram": "16GB", "storage": "256GB SSD", "display": "13.3\" FHD IPS", "battery_hours": 12, "weight_lbs": 2.9}, 12),
        (13, "VoltBook Studio 16", "laptops", 2299.00, 5, {"cpu": "M4 Max 16-Core", "ram": "64GB", "storage": "2TB NVMe", "display": "16.2\" OLED Touch", "color_accuracy": "100% DCI-P3"}, 36),
        (14, "ThinkPulse X1 Carbon", "laptops", 1449.00, 18, {"cpu": "Core Ultra 7", "ram": "16GB", "storage": "512GB SSD", "display": "14\" Matte 2.8K", "weight_lbs": 2.48, "mil_std": True}, 36),
        (15, "VoltTab S9 Hybrid", "laptops", 649.00, 22, {"cpu": "V15 Tablet", "ram": "12GB", "storage": "256GB", "display": "11\" OLED 120Hz", "includes_keyboard": True}, 12),
        (16, "CloudBook Go 14", "laptops", 379.00, 0, {"cpu": "N305 8-Core", "ram": "8GB", "storage": "128GB UFS", "display": "14\" FHD", "os": "ChromeOS"}, 12),

        # Headphones (7)
        (17, "AeroPods Max ANC", "headphones", 349.00, 36, {"type": "Over-Ear", "anc": "Hybrid Adaptive -45dB", "battery_hours": 38, "codec": "LDAC / AAC", "multipoint": True}, 12),
        (18, "AeroPods Pro 3", "headphones", 229.00, 64, {"type": "In-Ear True Wireless", "anc": "Active Noise Cancellation", "battery_hours": 30, "water_resistance": "IPX5", "spatial_audio": True}, 12),
        (19, "StudioBeats Over-Ear", "headphones", 249.00, 27, {"type": "Over-Ear Studio", "anc": "Active", "battery_hours": 40, "wired_usb_c": True, "driver": "40mm Dynamic"}, 12),
        (20, "PulseRun Sport Buds", "headphones", 129.00, 51, {"type": "Ear-Hook Wireless", "water_resistance": "IP68", "battery_hours": 24, "transparency_mode": True}, 12),
        (21, "QuietZen WH-900", "headphones", 399.00, 19, {"type": "Over-Ear Flagship", "anc": "Dual-Chip Adaptive", "battery_hours": 45, "usb_c_lossless": True}, 24),
        (22, "HyperCast Gaming Headset", "headphones", 159.00, 33, {"type": "Over-Ear Wireless", "latency": "15ms 2.4GHz Dongle", "mic": "Detachable Boom ENC", "battery_hours": 50}, 12),
        (23, "VoltBuds Lite", "headphones", 69.00, 82, {"type": "In-Ear Wireless", "anc": "Passive + Call ENC", "battery_hours": 22, "fast_charge": "10m = 3h"}, 12),

        # Accessories (7)
        (24, "MagCharge 65W GaN Adapter", "accessories", 59.00, 110, {"ports": "2x USB-C + 1x USB-A", "max_wattage": "65W PD 3.1", "foldable_prongs": True}, 24),
        (25, "VoltDock Thunderbolt 4 Hub", "accessories", 199.00, 21, {"ports": "4x TB4, 3x USB-A, 2.5G Ethernet, SD UHS-II", "power_delivery": "96W Host"}, 24),
        (26, "PowerVault 20000mAh PD", "accessories", 79.00, 48, {"capacity": "20000mAh / 74Wh", "output": "100W USB-C", "airline_approved": True, "oled_watt_meter": True}, 18),
        (27, "KeyForge Mechanical 75%", "accessories", 139.00, 26, {"switches": "Hot-Swap Tactile", "connectivity": "Tri-Mode BT/2.4G/USB-C", "frame": "CNC Aluminum"}, 12),
        (28, "GlidePro Ergonomic Mouse", "accessories", 89.00, 44, {"dpi": "26000", "connectivity": "BT + Bolt Receiver", "battery_days": 70, "silent_clicks": True}, 12),
        (29, "ArmorGlass 4K USB-C Monitor 27", "accessories", 429.00, 11, {"resolution": "3840x2160 60Hz IPS", "usb_c_pd": "90W", "hdr": "HDR400"}, 36),
        (30, "MagStand 3-in-1 Qi2 Charger", "accessories", 99.00, 39, {"standard": "Qi2 15W Magnetic", "devices": "Phone + Watch + Earbuds", "includes_adapter": True}, 12),
    ]
    for pid, name, cat, price, stock, specs, warranty in products_data:
        db.add(Product(
            id=pid, name=name, category=cat, price=price, stock=stock,
            specs_json=json.dumps(specs), warranty_months=warranty,
        ))

    # 3. Seed 40 Orders (IDs 1001..1040) across varied statuses & timeframes
    # Format: (order_id, customer_id, status, placed_days_ago, eta_days_delta, delivered_days_ago, tracking_no, [(product_id, qty), ...])
    orders_data = [
        # Alice Morgan (customer 1) - key demo scenarios
        (1001, 1, "shipped", 3, 2, None, "VK-TRK-990101", [(9, 1)]),               # $1899 shipped (cancel blocked + high value)
        (1002, 1, "delivered", 8, -4, 4, "VK-TRK-990102", [(17, 1)]),             # $349 delivered 4 days ago (return eligible!)
        (1003, 1, "delivered", 30, -25, 25, "VK-TRK-990103", [(1, 1)]),           # $1099 delivered 25 days ago (outside 14d return window!)
        (1004, 1, "placed", 0.3, 4, None, "VK-TRK-990104", [(24, 1), (26, 1)]),   # $138 placed (cancel allowed!)

        # Bob Chen (customer 2)
        (1005, 2, "packed", 1, 3, None, "VK-TRK-990105", [(19, 1)]),              # $249 packed (cancel allowed!)
        (1006, 2, "out_for_delivery", 4, 0, None, "VK-TRK-990106", [(15, 1)]),    # $649 out for delivery
        (1007, 2, "delivered", 19, -15, 15, "VK-TRK-990107", [(28, 1)]),          # $89 delivered 15 days ago (just outside 14d!)

        # Carlos Rivera (customer 3)
        (1008, 3, "delivered", 6, -2, 2, "VK-TRK-990108", [(10, 1)]),             # $1199 delivered 2 days ago (eligible!)
        (1009, 3, "shipped", 2, 3, None, "VK-TRK-990109", [(27, 1), (28, 1)]),    # $228 shipped
        (1010, 3, "cancelled", 14, -10, None, "VK-TRK-990110", [(23, 2)]),        # $138 cancelled

        # Diana Patel (customer 4)
        (1011, 4, "delivered", 5, -1, 1, "VK-TRK-990111", [(13, 1)]),             # $2299 high value delivered 1d ago
        (1012, 4, "placed", 0.2, 5, None, "VK-TRK-990112", [(30, 1)]),            # $99 placed
        (1013, 4, "returned", 22, -18, 18, "VK-TRK-990113", [(18, 1)]),           # $229 returned

        # Ethan Brooks (customer 5)
        (1014, 5, "delivered", 10, -6, 6, "VK-TRK-990114", [(4, 1)]),             # $649 delivered 6 days ago
        (1015, 5, "shipped", 2, 2, None, "VK-TRK-990115", [(20, 1), (24, 1)]),    # $188 shipped
        (1016, 5, "delivered", 45, -40, 40, "VK-TRK-990116", [(12, 1)]),          # $599 delivered 40 days ago

        # Fatima Al-Sayed (customer 6)
        (1017, 6, "out_for_delivery", 3, 0, None, "VK-TRK-990117", [(5, 1)]),     # $899 out for delivery
        (1018, 6, "delivered", 12, -9, 9, "VK-TRK-990118", [(25, 1)]),            # $199 delivered 9 days ago
        (1019, 6, "packed", 1, 4, None, "VK-TRK-990119", [(21, 1)]),              # $399 packed

        # Grace Kim (customer 7)
        (1020, 7, "delivered", 7, -3, 3, "VK-TRK-990120", [(7, 1)]),              # $1599 high value delivered 3 days ago
        (1021, 7, "placed", 0.5, 4, None, "VK-TRK-990121", [(29, 1)]),            # $429 placed
        (1022, 7, "delivered", 28, -24, 24, "VK-TRK-990122", [(14, 1)]),          # $1449 delivered 24 days ago

        # Henry Wilson (customer 8)
        (1023, 8, "shipped", 3, 1, None, "VK-TRK-990123", [(6, 1)]),              # $349 shipped
        (1024, 8, "cancelled", 18, -14, None, "VK-TRK-990124", [(22, 1)]),        # $159 cancelled
        (1025, 8, "delivered", 9, -5, 5, "VK-TRK-990125", [(26, 2)]),             # $158 delivered 5 days ago

        # Isabella Rossi (customer 9)
        (1026, 9, "delivered", 11, -7, 7, "VK-TRK-990126", [(2, 1)]),             # $799 delivered 7 days ago
        (1027, 9, "packed", 1, 3, None, "VK-TRK-990127", [(18, 1), (30, 1)]),     # $328 packed

        # Jamal Washington (customer 10)
        (1028, 10, "out_for_delivery", 4, 0, None, "VK-TRK-990128", [(11, 1)]),   # $1699 high value
        (1029, 10, "delivered", 21, -17, 17, "VK-TRK-990129", [(23, 1)]),         # $69 delivered 17 days ago
        (1030, 10, "placed", 0.4, 5, None, "VK-TRK-990130", [(27, 1)]),           # $139 placed

        # Kavya Nair (customer 11)
        (1031, 11, "delivered", 5, -2, 2, "VK-TRK-990131", [(3, 1)]),             # $1299 delivered 2 days ago
        (1032, 11, "shipped", 2, 2, None, "VK-TRK-990132", [(25, 1), (24, 1)]),   # $258 shipped
        (1033, 11, "returned", 35, -30, 30, "VK-TRK-990133", [(17, 1)]),          # $349 returned

        # Liam O'Connor (customer 12)
        (1034, 12, "delivered", 16, -12, 12, "VK-TRK-990134", [(22, 1)]),         # $159 delivered 12 days ago (eligible!)
        (1035, 12, "placed", 0.1, 4, None, "VK-TRK-990135", [(6, 1)]),            # $349 placed

        # Maya Lin (customer 13)
        (1036, 13, "packed", 1, 3, None, "VK-TRK-990136", [(10, 1)]),             # $1199 packed
        (1037, 13, "delivered", 32, -28, 28, "VK-TRK-990137", [(19, 1)]),         # $249 delivered 28 days ago

        # Noah Goldstein (customer 14)
        (1038, 14, "shipped", 3, 2, None, "VK-TRK-990138", [(4, 1)]),             # $649 shipped
        (1039, 14, "delivered", 6, -3, 3, "VK-TRK-990139", [(28, 1), (24, 1)]),   # $148 delivered 3 days ago

        # Sophia Martinez (customer 15)
        (1040, 15, "out_for_delivery", 3, 0, None, "VK-TRK-990140", [(14, 1)]),   # $1449 out for delivery
    ]

    price_map = {p[0]: p[3] for p in products_data}
    for oid, cid, status, placed_ago, eta_delta, deliv_ago, trk, items in orders_data:
        total = round(sum(price_map[pid] * qty for pid, qty in items), 2)
        eta_dt = _dt_future(eta_delta) if eta_delta >= 0 else _dt(abs(eta_delta))
        deliv_dt = _dt(deliv_ago) if deliv_ago is not None else None
        db.add(Order(
            id=oid,
            customer_id=cid,
            status=status,
            total=total,
            placed_at=_dt(placed_ago),
            eta=eta_dt,
            delivered_at=deliv_dt,
            tracking_no=trk,
        ))
        for pid, qty in items:
            db.add(OrderItem(
                order_id=oid,
                product_id=pid,
                qty=qty,
                price=price_map[pid],
            ))

    # 4. Seed 25 FAQs
    faqs_data = [
        ("How do I track my VoltKart order?", "You can track any order in real time by asking ShopAssist with your Order ID (e.g., #1001) or checking the My Orders sidebar.", "shipping"),
        ("How long does standard shipping take?", "Standard shipping takes 3-5 business days across the US. Express 2-day shipping is free for VoltKart VIP members.", "shipping"),
        ("Do you offer free shipping?", "Yes! Orders over $75 qualify for free standard shipping. Orders under $75 have a flat $7.99 shipping fee.", "shipping"),
        ("Can I change my delivery address after placing an order?", "You can update your account address anytime before an order ships. Once status is shipped or out for delivery, contact support for carrier redirect.", "shipping"),
        ("What is VoltKart's return window?", "Most electronics can be returned within 14 days of delivery in original packaging with all accessories.", "returns"),
        ("Are opened headphones eligible for return?", "Yes, headphones and earbuds can be returned within 14 days of delivery provided they are clean, undamaged, and include the original case/cable.", "returns"),
        ("Is there a restocking fee on returns?", "No restocking fee applies for standard 14-day returns in original condition with intact packaging.", "returns"),
        ("How long do refunds take to process?", "Approved refunds are credited to your original payment method within 5-7 business days after the returned item passes inspection.", "refunds"),
        ("Can I get an instant store credit instead of a card refund?", "Yes, VoltKart offers instant store credit upon carrier drop-off scan for eligible returns, handled by our billing specialists.", "refunds"),
        ("Can I cancel an order?", "Orders can be cancelled directly while in 'placed' or 'packed' status. Once shipped, cancellation is blocked and you must initiate a return after delivery.", "cancellation"),
        ("What happens if I cancel an order before it ships?", "The pending authorization is voided immediately and any captured charge is released within 2-3 business days.", "cancellation"),
        ("How long is the warranty on VoltKart laptops and phones?", "Pro-tier laptops and phones include a 24-month or 36-month manufacturer warranty; standard models include 12 months.", "warranty"),
        ("Does warranty cover accidental screen cracks or liquid damage?", "Standard manufacturer warranty covers hardware defects only, not accidental drops or liquid spills.", "warranty"),
        ("How do I claim a warranty repair?", "Create a warranty support ticket with your Order ID and issue description; our hardware desk will issue a prepaid repair label.", "warranty"),
        ("What payment methods does VoltKart accept?", "We accept Visa, Mastercard, Amex, Apple Pay, PayPal, and VoltKart Financing.", "payments"),
        ("Is my payment card data stored in chat?", "Never. For your security, ShopAssist never stores or processes payment card numbers or CVVs in chat.", "payments"),
        ("What are VoltKart VIP benefits?", "VIP members receive free 2-day express shipping, priority support queues, and extended warranty options on select devices.", "account"),
        ("How do I update my phone number or shipping address?", "Just verify your account and tell ShopAssist your new phone number or street address to update your profile.", "account"),
        ("Do you price match after purchase?", "Price-match adjustments require review by a human billing specialist within 7 days of purchase.", "payments"),
        ("What should I do if my package arrived damaged or with the wrong item?", "Do not worry—tell ShopAssist immediately and we will escalate to a priority specialist with your order details for an expedited replacement.", "returns"),
        ("Do VoltPhone devices come carrier-unlocked?", "Yes, all VoltPhone and NovaPixel phones sold on VoltKart are factory unlocked for all major GSM and 5G carriers.", "products"),
        ("Do VoltBook laptops support USB-C charging?", "Yes, all VoltBook Air, Pro, and Studio laptops support USB-C Power Delivery charging (65W+ recommended).", "products"),
        ("Are MagCharge GaN adapters compatible with laptops?", "Yes, the MagCharge 65W GaN Adapter works with VoltBook Air 14, VoltTab S9, phones, and tablets.", "products"),
        ("When will out-of-stock items be restocked?", "Out-of-stock electronics are typically restocked within 5-10 business days. Ask ShopAssist to open a restock alert ticket.", "products"),
        ("How can I speak with a human agent?", "Simply ask to 'talk to a human' at any point and ShopAssist will transfer your full context and create an escalated ticket.", "support"),
    ]
    for q, a, cat in faqs_data:
        db.add(FAQ(question=q, answer=a, category=cat))

    # 5. Seed 6 Policies
    policies_data = [
        ("return", "14-Day Standard Return Policy",
         "Customers may initiate a return within 14 calendar days of the delivery date. Items must include original packaging, chargers, and serial labels. Return shipping is free for defective items or VIP members.", 14),
        ("refund", "Refund Processing & Timeline Policy",
         "Refunds are issued to the original payment method within 5-7 business days after warehouse inspection. Partial refunds, policy exceptions, or damaged-item refunds require human billing specialist approval.", 7),
        ("shipping", "Standard & Express Shipping Policy",
         "Orders ship within 24 business hours. Standard shipping takes 3-5 business days (free over $75). VIP members receive complimentary 2-day express shipping.", 5),
        ("warranty", "VoltKart Electronics Hardware Warranty",
         "Every VoltKart device carries 12 to 36 months of manufacturer defect coverage (listed per product). Physical damage, water submersion, and unauthorized modifications are excluded.", 365),
        ("cancellation", "Pre-Shipment Order Cancellation Policy",
         "Orders may be cancelled at no charge only while in 'placed' or 'packed' status. Once an order reaches 'shipped' or 'out_for_delivery', it cannot be cancelled in transit.", 1),
        ("return", "High-Value Order Inspection & Verification Policy",
         "Orders exceeding $1,500 require specialist sign-off for returns, replacements, or delivery disputes to ensure insured courier pickup.", 14),
    ]
    for ptype, title, body, window_days in policies_data:
        db.add(Policy(type=ptype, title=title, body=body, window_days=window_days))

    # 6. Seed historical Conversations, Messages, Tickets, and TicketEvents for Admin Dashboard
    historical_convos = [
        # Convo 1: Resolved by AI (order tracking)
        (1, 3, "resolved", "ai_resolved", 6.0, 5.9,
         "Customer Carlos Rivera asked for tracking status of order #1008. Agent retrieved order status and shared tracking VK-TRK-990108.",
         [
             ("customer", "Hi, can you check where my order #1008 is?", None, None),
             ("tool", "get_order_status result", "get_order_status", {"order_id": 1008, "status": "delivered", "tracking_no": "VK-TRK-990108"}),
             ("agent", "Your order #1008 (VoltBook Air 14) was delivered 2 days ago under tracking VK-TRK-990108. Let me know if you need anything else!", None, None),
             ("customer", "Got it, thanks!", None, None),
             ("agent", "You're welcome! Enjoy your VoltBook Air 14.", None, None),
         ],
         None),

        # Convo 2: Resolved by AI (product recommendation + ticket)
        (2, 6, "resolved", "ai_resolved", 4.5, 4.4,
         "Customer Fatima Al-Sayed asked for ANC headphones under $300. Agent searched products and recommended AeroPods Pro 3 ($229) and StudioBeats Over-Ear ($249).",
         [
             ("customer", "Looking for noise cancelling headphones under $300.", None, None),
             ("tool", "search_products result", "search_products", {"query": "anc", "category": "headphones", "max_price": 300, "count": 2}),
             ("agent", "Here are two great in-stock ANC options under $300: StudioBeats Over-Ear ($249, 40h battery) and AeroPods Pro 3 ($229, IPX5, 30h battery).", None, None),
         ],
         ("product_inquiry", "low", "resolved", "ANC headphone recommendation inquiry", "Recommended StudioBeats Over-Ear and AeroPods Pro 3 under $300.", "ShopAssist AI")),

        # Convo 3: Escalated (damaged item / refund)
        (3, 4, "escalated", "human_escalated", 2.0, None,
         "VIP customer Diana Patel reported a cracked hinge on high-value VoltBook Studio 16 (Order #1011, $2,299) and requested immediate replacement/refund. Escalated to human specialist.",
         [
             ("customer", "My VoltBook Studio 16 (#1011) arrived with a damaged hinge! I want a replacement or refund immediately.", None, None),
             ("tool", "get_order_status result", "get_order_status", {"order_id": 1011, "status": "delivered", "total": 2299.0}),
             ("tool", "escalate_to_human result", "escalate_to_human", {"reason": "Damaged high-value item & refund request", "urgency": "urgent"}),
             ("agent", "I am so sorry your VoltBook Studio 16 arrived damaged. Because this involves a damaged item and high-value order (#1011), I have escalated this to our senior support team under Ticket #1.", None, None),
         ],
         ("damaged_item", "urgent", "escalated", "Damaged VoltBook Studio 16 on Order #1011", "Hinge arrived damaged on $2,299 high-value order #1011. Customer requested refund/replacement. Handoff ready for senior specialist.", "Senior Hardware Desk")),

        # Convo 4: Escalated (billing / double charge)
        (4, 11, "escalated", "human_escalated", 1.2, None,
         "VIP customer Kavya Nair reported a duplicate charge on Order #1031 ($1,299) and threatened a chargeback. Escalated to billing.",
         [
             ("customer", "I was charged twice for order #1031! Fix this or I am filing a chargeback with my bank.", None, None),
             ("tool", "get_order_status result", "get_order_status", {"order_id": 1031, "status": "delivered", "total": 1299.0}),
             ("tool", "escalate_to_human result", "escalate_to_human", {"reason": "Billing dispute / chargeback mention", "urgency": "urgent"}),
             ("agent", "I understand how frustrating a duplicate charge is. I have escalated your case to our Billing Specialist team under Ticket #2 for priority review.", None, None),
         ],
         ("billing", "urgent", "escalated", "Duplicate charge dispute on Order #1031", "Customer reported duplicate charge and mentioned chargeback on Order #1031 ($1,299). Requires billing ledger check and refund adjustment.", "Billing Specialist")),

        # Convo 5: Unresolved (customer dropped off after out-of-stock query)
        (5, 8, "unresolved", "customer_abandoned", 3.0, None,
         "Customer Henry Wilson inquired about VoltMini SE restock date; product is out of stock (0 units) and no exact restock date was in DB.",
         [
             ("customer", "When exactly will VoltMini SE be back in stock?", None, None),
             ("tool", "search_products result", "search_products", {"query": "VoltMini SE", "count": 1}),
             ("tool", "check_stock result", "check_stock", {"product_id": 8, "stock": 0}),
             ("agent", "The VoltMini SE is currently out of stock (0 units), and I don't have an exact restock date in our catalog. Would you like me to create a restock notification ticket or suggest an in-stock compact phone?", None, None),
         ],
         ("stock_inquiry", "medium", "open", "VoltMini SE restock notification", "Customer asked for exact restock date for out-of-stock VoltMini SE.", None)),

        # Convo 6: Resolved by AI (return initiated within window)
        (6, 13, "resolved", "ai_resolved", 1.5, 1.4,
         "Customer Maya Lin requested return eligibility check for Order #1037 and policy details. Explained 14-day window.",
         [
             ("customer", "What is your return window for headphones?", None, None),
             ("tool", "get_policy result", "get_policy", {"type": "return", "window_days": 14}),
             ("agent", "VoltKart's return window is 14 calendar days from delivery, with original packaging and accessories included.", None, None),
         ],
         None),
    ]

    ticket_counter = 0
    for cid, cust_id, status, res_type, start_days, close_days, summary, msgs, ticket_spec in historical_convos:
        conv = Conversation(
            id=cid,
            customer_id=cust_id,
            started_at=_dt(start_days),
            closed_at=_dt(close_days) if close_days is not None else None,
            status=status,
            resolution_type=res_type,
            summary=summary,
        )
        db.add(conv)
        db.flush()

        for idx, (role, content, tname, tpayload) in enumerate(msgs):
            db.add(Message(
                conversation_id=conv.id,
                role=role,
                content=content,
                tool_name=tname,
                tool_payload_json=json.dumps(tpayload) if tpayload is not None else None,
                created_at=_dt(start_days) + timedelta(seconds=idx * 25),
            ))

        if ticket_spec:
            ticket_counter += 1
            t_cat, t_prio, t_status, t_subj, t_desc, t_assign = ticket_spec
            t = Ticket(
                id=ticket_counter,
                customer_id=cust_id,
                conversation_id=conv.id,
                category=t_cat,
                priority=t_prio,
                status=t_status,
                subject=t_subj,
                description=t_desc,
                assigned_to=t_assign,
                created_at=_dt(start_days),
                updated_at=_dt(close_days if close_days is not None else start_days),
            )
            db.add(t)
            db.flush()
            db.add(TicketEvent(
                ticket_id=t.id,
                event_type="created",
                note=f"Ticket created ({t_status}): {t_subj}",
                actor="ai_agent",
                created_at=_dt(start_days),
            ))
            if t_status == "escalated":
                db.add(TicketEvent(
                    ticket_id=t.id,
                    event_type="escalated",
                    note=f"Escalated and assigned to {t_assign}",
                    actor="escalation_engine",
                    created_at=_dt(start_days) + timedelta(seconds=45),
                ))
            elif t_status == "resolved":
                db.add(TicketEvent(
                    ticket_id=t.id,
                    event_type="resolved",
                    note="Resolved automatically during AI session.",
                    actor="ai_agent",
                    created_at=_dt(close_days),
                ))

    # Add one extra in_progress ticket for admin filtering demo
    ticket_counter += 1
    extra_t = Ticket(
        id=ticket_counter,
        customer_id=5,
        conversation_id=None,
        category="warranty",
        priority="high",
        status="in_progress",
        subject="ChronoBook Student 13 USB-C port loose",
        description="Customer reported intermittent charging on USB-C port after 3 months of use. Covered under 12-month warranty.",
        assigned_to="Hardware Repair Team",
        created_at=_dt(2.5),
        updated_at=_dt(1.0),
    )
    db.add(extra_t)
    db.flush()
    db.add(TicketEvent(
        ticket_id=extra_t.id,
        event_type="created",
        note="Warranty ticket opened for Order #1016.",
        actor="customer",
        created_at=_dt(2.5),
    ))
    db.add(TicketEvent(
        ticket_id=extra_t.id,
        event_type="assigned",
        note="Assigned to Hardware Repair Team; awaiting mail-in label scan.",
        actor="admin:Maya (Lead)",
        created_at=_dt(1.0),
    ))

    db.commit()
    return {
        "seeded": True,
        "customers": 15,
        "products": 30,
        "orders": 40,
        "faqs": 25,
        "policies": 6,
        "conversations": len(historical_convos),
        "tickets": ticket_counter,
    }
