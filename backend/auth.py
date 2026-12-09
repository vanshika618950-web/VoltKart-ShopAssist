"""Customer authentication and session token verification."""

import base64
import hashlib
import hmac
import json
import time
import secrets
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_db
from backend.models import Customer, Order

DEMO_OTP = "123456"
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_session_token(customer_id: int, email: str) -> str:
    """Create an HMAC-SHA256 signed session token for a verified customer."""
    payload = {
        "cid": customer_id,
        "email": email.lower(),
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    payload_b64 = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(
        settings.auth_secret.encode("utf-8"),
        payload_b64.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return f"{payload_b64}.{_b64encode(sig)}"


def verify_session_token(token: str) -> Optional[dict]:
    """Verify token signature and expiration. Returns payload dict or None."""
    try:
        parts = token.strip().split(".")
        if len(parts) != 2:
            return None
        payload_b64, sig_b64 = parts
        expected_sig = hmac.new(
            settings.auth_secret.encode("utf-8"),
            payload_b64.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        provided_sig = _b64decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64decode(payload_b64).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def parse_order_id(raw_order_id: str | int) -> Optional[int]:
    """Normalize order identifiers like '#1001', 'ORD-1001', or 1001 into an int."""
    if isinstance(raw_order_id, int):
        return raw_order_id
    cleaned = str(raw_order_id).strip().upper()
    for prefix in ("#", "ORD-", "ORDER-", "VK-"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):]
    cleaned = cleaned.strip()
    if cleaned.isdigit():
        return int(cleaned)
    return None


def verify_customer_credentials(
    db: Session,
    email: str,
    order_id: Optional[str] = None,
    otp: Optional[str] = None,
) -> Customer:
    """Authenticate a customer by email + owned order_id OR email + mock OTP."""
    normalized_email = email.strip().lower()
    customer = db.query(Customer).filter(Customer.email == normalized_email).first()
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No VoltKart account found for that email address.",
        )

    if otp and otp.strip() == DEMO_OTP:
        return customer

    if order_id:
        parsed_oid = parse_order_id(order_id)
        if parsed_oid is not None:
            owned_order = (
                db.query(Order)
                .filter(Order.id == parsed_oid, Order.customer_id == customer.id)
                .first()
            )
            if owned_order:
                return customer

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Verification failed. Provide a valid Order ID belonging to this email or the demo OTP (123456).",
    )


def get_current_customer(
    authorization: Optional[str] = Header(default=None),
    x_customer_token: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Customer:
    """FastAPI dependency returning the authenticated Customer."""
    token = x_customer_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please verify your VoltKart account.",
        )

    payload = verify_session_token(token)
    if not payload or "cid" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid. Please sign in again.",
        )

    customer = db.query(Customer).filter(Customer.id == int(payload["cid"])).first()
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Customer account not found.",
        )
    return customer
def hash_password(password: str) -> str:
    """Securely hash a customer password."""
    salt = secrets.token_hex(16)
    iterations = 310000
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        iterations,
    ).hex()

    return f"pbkdf2_sha256${iterations}${salt}${password_hash}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against its stored hash."""
    try:
        algorithm, iterations, salt, expected_hash = stored_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False

        actual_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt),
            int(iterations),
        ).hex()

        return hmac.compare_digest(actual_hash, expected_hash)
    except (ValueError, TypeError):
        return False


def verify_customer_password(db: Session, email: str, password: str) -> Customer:
    """Authenticate a registered customer using email and password."""
    customer = db.query(Customer).filter(
        Customer.email == email.strip().lower()
    ).first()

    if not customer or not customer.password_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not verify_password(password, customer.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    return customer