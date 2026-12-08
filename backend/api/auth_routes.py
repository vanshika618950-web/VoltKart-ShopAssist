"""Authentication & demo-account discovery endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.auth import create_session_token, get_current_customer, verify_customer_credentials
from backend.database import get_db
from backend.models import Customer, Order
from backend.schemas import CustomerSummary, DemoCustomerOption, LoginRequest, LoginResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/demo-customers", response_model=list[DemoCustomerOption])
def list_demo_customers(db: Session = Depends(get_db)):
    """Return seeded customer options (with one sample order ID each) for demo verification."""
    customers = db.query(Customer).order_by(Customer.id.asc()).all()
    results = []
    for c in customers:
        first_order = db.query(Order).filter(Order.customer_id == c.id).order_by(Order.id.asc()).first()
        results.append(DemoCustomerOption(
            id=c.id,
            name=c.name,
            email=c.email,
            tier=c.tier,
            sample_order_id=first_order.id if first_order else None,
        ))
    return results


@router.post("/login", response_model=LoginResponse)
def login_customer(req: LoginRequest, db: Session = Depends(get_db)):
    """Verify customer by email + owned Order ID OR demo OTP (123456)."""
    customer = verify_customer_credentials(db, req.email, req.order_id, req.otp)
    token = create_session_token(customer.id, customer.email)
    return LoginResponse(token=token, customer=CustomerSummary.model_validate(customer))


@router.get("/me", response_model=CustomerSummary)
def get_me(customer: Customer = Depends(get_current_customer)):
    """Return the currently authenticated customer."""
    return CustomerSummary.model_validate(customer)
