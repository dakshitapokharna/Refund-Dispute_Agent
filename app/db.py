"""Tables, record lookup and demo data."""

import os
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import JSON, ForeignKey, create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

engine = create_engine(os.getenv("DATABASE_URL") or "sqlite:///refunds.db", pool_pre_ping=True)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[str] = mapped_column(primary_key=True)
    created_on: Mapped[date]
    fraud_flag: Mapped[bool] = mapped_column(default=False)
    prior_refunds_90d: Mapped[int] = mapped_column(default=0)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(primary_key=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"))
    amount: Mapped[float]
    status: Mapped[str]
    category: Mapped[str]
    final_sale: Mapped[bool]
    promised_on: Mapped[date | None]
    delivered_on: Mapped[date | None]


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), index=True)
    status: Mapped[str]


class Decision(Base):
    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    customer_id: Mapped[str]
    order_id: Mapped[str] = mapped_column(index=True)
    complaint: Mapped[str]
    decision: Mapped[str]
    result: Mapped[dict] = mapped_column(JSON)
    facts: Mapped[dict] = mapped_column(JSON)
    reviewer_decision: Mapped[str | None]
    reviewer_note: Mapped[str | None]


# A human's decision replaces the agent's.
FINAL = func.coalesce(Decision.reviewer_decision, Decision.decision)


def already_approved(s: Session, order_id: str) -> bool:
    return s.scalar(select(Decision.id).where(
        Decision.order_id == order_id, FINAL == "approve").limit(1)) is not None


def gather_facts(s: Session, customer_id: str, order_id: str) -> dict:
    today = date.today()
    customer = s.get(Customer, customer_id)
    order = s.get(Order, order_id)
    owns = bool(order and customer and order.customer_id == customer_id)
    facts = {
        "order_exists": order is not None, "owns_order": owns, "amount": 0.0, "status": "unknown",
        "category": "unknown", "final_sale": False, "delivered_days_ago": None,
        "days_past_promised": None, "payments": [], "refunds_90d": 0, "fraud_flag": False,
        "account_age_days": 0,
    }
    if customer:
        # Count refunds approved here too, so repeat claims raise the risk score.
        approved = s.scalar(select(func.count()).select_from(Decision).where(
            Decision.customer_id == customer_id, FINAL == "approve",
            Decision.created_at >= now() - timedelta(days=90)))
        facts.update(refunds_90d=customer.prior_refunds_90d + approved,
                     fraud_flag=customer.fraud_flag,
                     account_age_days=(today - customer.created_on).days)
    if not owns:  # never pass another customer's order details on
        return facts
    payments = list(s.scalars(select(Payment.status).where(Payment.order_id == order_id).order_by(Payment.id)))
    if already_approved(s, order_id):  # one order cannot be paid out twice
        payments.append("refunded")
    facts.update(
        amount=order.amount, status=order.status, category=order.category, final_sale=order.final_sale,
        delivered_days_ago=(today - order.delivered_on).days if order.delivered_on else None,
        days_past_promised=max((today - order.promised_on).days, 0) if order.promised_on else None,
        payments=payments,
    )
    return facts


def seed_case(s: Session, c: dict) -> tuple[str, str]:
    """Insert one test case. Returns the (customer_id, order_id) its complaint cites."""
    today = date.today()
    cust_id, order_id = f"CUST-{c['id']}", f"ORD-{c['id']}"
    s.merge(Customer(id=cust_id, created_on=today - timedelta(days=c["account_age_days"]),
                     fraud_flag=c["fraud_flag"], prior_refunds_90d=c["refunds_90d"]))
    if not c["order_exists"]:
        s.flush()
        return cust_id, order_id
    owner = cust_id
    if not c["owns_order"]:
        owner = f"OTHER-{c['id']}"
        s.merge(Customer(id=owner, created_on=today - timedelta(days=400)))
    s.flush()
    delivered, late = c["delivered_days_ago"], c["days_past_promised"]
    s.merge(Order(
        id=order_id, customer_id=owner, amount=c["amount"], status=c["status"],
        category=c["category"], final_sale=c["final_sale"],
        delivered_on=today - timedelta(days=delivered) if delivered is not None else None,
        promised_on=today - timedelta(days=late) if late is not None else None,
    ))
    s.flush()
    if not s.scalar(select(Payment.id).where(Payment.order_id == order_id).limit(1)):
        s.add_all(Payment(order_id=order_id, status=p) for p in c["payments"])
        s.flush()
    return cust_id, order_id
