from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Customer


class CustomerRepository:
    """Data access layer for Customer records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, name: str, email: str, phone: str | None = None) -> Customer:
        customer = Customer(name=name, email=email, phone=phone)
        self.db.add(customer)
        self.db.commit()
        self.db.refresh(customer)
        return customer

    def get_by_id(self, customer_id: int) -> Customer | None:
        return self.db.get(Customer, customer_id)

    def get_by_email(self, email: str) -> Customer | None:
        stmt = select(Customer).where(func.lower(Customer.email) == email.lower())
        return self.db.scalar(stmt)

    def list(self, skip: int = 0, limit: int = 20) -> tuple[list[Customer], int]:
        total = self.db.scalar(select(func.count()).select_from(Customer)) or 0
        stmt = (
            select(Customer)
            .order_by(Customer.created_at.desc(), Customer.id.desc())
            .offset(skip)
            .limit(limit)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total

    def update(self, customer: Customer, updates: dict) -> Customer:
        for field, value in updates.items():
            setattr(customer, field, value)
        self.db.commit()
        self.db.refresh(customer)
        return customer

    def count_all(self) -> int:
        return self.db.scalar(select(func.count()).select_from(Customer)) or 0
