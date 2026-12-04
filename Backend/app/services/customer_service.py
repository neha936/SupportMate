from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.database.models import Customer
from app.database.repositories.customer_repository import CustomerRepository
from app.schemas.customer_schema import CustomerCreate, CustomerListResponse, CustomerUpdate


class CustomerService:
    """Business logic for managing customers."""

    def __init__(self, db: Session) -> None:
        self.repo = CustomerRepository(db)

    def create_customer(self, data: CustomerCreate) -> Customer:
        existing = self.repo.get_by_email(str(data.email))
        if existing is not None:
            raise ConflictError(f"Customer with email '{data.email}' already exists.")
        return self.repo.create(
            name=data.name.strip(),
            email=str(data.email).lower(),
            phone=data.phone,
        )

    def list_customers(self, skip: int = 0, limit: int = 20) -> CustomerListResponse:
        items, total = self.repo.list(skip=skip, limit=limit)
        return CustomerListResponse(items=items, total=total, skip=skip, limit=limit)

    def get_customer(self, customer_id: int) -> Customer:
        customer = self.repo.get_by_id(customer_id)
        if customer is None:
            raise NotFoundError(f"Customer with id {customer_id} not found.")
        return customer

    def update_customer(self, customer_id: int, data: CustomerUpdate) -> Customer:
        customer = self.get_customer(customer_id)
        updates = data.model_dump(exclude_unset=True)

        if "name" in updates and updates["name"] is not None:
            updates["name"] = updates["name"].strip()

        if "email" in updates and updates["email"] is not None:
            normalized_email = str(updates["email"]).lower()
            if normalized_email != customer.email.lower():
                existing = self.repo.get_by_email(normalized_email)
                if existing is not None:
                    raise ConflictError(f"Customer with email '{updates['email']}' already exists.")
            updates["email"] = normalized_email

        if not updates:
            return customer

        return self.repo.update(customer, updates)
