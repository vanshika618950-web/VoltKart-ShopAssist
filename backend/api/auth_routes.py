"""Authentication & demo-account discovery endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.auth import (
    create_session_token,
    get_current_customer,
    verify_customer_credentials,
    verify_customer_password,
    hash_password,
)
from backend.database import get_db
from backend.models import Customer, Order
from backend.schemas import (
    CustomerSummary,
    DemoCustomerOption,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/demo-customers", response_model=list[DemoCustomerOption])
def list_demo_customers(db: Session = Depends(get_db)):
    """Return seeded customer options for demo verification."""
    customers = db.query(Customer).order_by(Customer.id.asc()).all()
    results = []

    for c in customers:
        first_order = (
            db.query(Order)
            .filter(Order.customer_id == c.id)
            .order_by(Order.id.asc())
            .first()
        )
        results.append(
            DemoCustomerOption(
                id=c.id,
                name=c.name,
                email=c.email,
                tier=c.tier,
                sample_order_id=first_order.id if first_order else None,
            )
        )
    return results


@router.post("/register", response_model=LoginResponse)
def register_customer(req: RegisterRequest, db: Session = Depends(get_db)):
    """Create a new customer account."""
    email = req.email.strip().lower()

    existing = db.query(Customer).filter(Customer.email == email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please log in.",
        )

    customer = Customer(
        name=req.name.strip(),
        email=email,
        password_hash=hash_password(req.password),
        phone="",
        address="",
        tier="standard",
    )

    db.add(customer)
    db.commit()
    db.refresh(customer)

    token = create_session_token(customer.id, customer.email)
    return LoginResponse(
        token=token,
        customer=CustomerSummary.model_validate(customer),
    )


@router.post("/login", response_model=LoginResponse)
def login_customer(req: LoginRequest, db: Session = Depends(get_db)):
    """Log in using a password or the existing demo verification."""
    if req.password:
        customer = verify_customer_password(db, req.email, req.password)
    else:
        customer = verify_customer_credentials(
            db, req.email, req.order_id, req.otp
        )

    token = create_session_token(customer.id, customer.email)
    return LoginResponse(
        token=token,
        customer=CustomerSummary.model_validate(customer),
    )


@router.get("/me", response_model=CustomerSummary)
def get_me(customer: Customer = Depends(get_current_customer)):
    """Return the currently authenticated customer."""
    return CustomerSummary.model_validate(customer)