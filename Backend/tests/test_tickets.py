import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.schemas.customer_schema import CustomerCreate
from app.schemas.ticket_schema import TicketCreate
from app.services.customer_service import CustomerService
from app.services.ticket_service import TicketService


def _create_customer(client: TestClient, email: str = "user@example.com") -> dict:
    resp = client.post(
        "/api/v1/customers",
        json={"name": "Test User", "email": email},
    )
    assert resp.status_code == 201
    return resp.json()


def test_create_ticket(client: TestClient) -> None:
    customer = _create_customer(client)
    response = client.post(
        "/api/v1/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Order not delivered",
            "description": "My package has been stuck in transit for 5 days.",
            "priority": "high",
            "source": "email",
            "gmail_thread_id": "thread_abc_123",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["customer_id"] == customer["id"]
    assert data["subject"] == "Order not delivered"
    assert data["status"] == "open"
    assert data["priority"] == "high"
    assert data["source"] == "email"
    assert data["gmail_thread_id"] == "thread_abc_123"


def test_create_ticket_uses_defaults(client: TestClient) -> None:
    customer = _create_customer(client, email="defaults@example.com")
    response = client.post(
        "/api/v1/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Need invoice",
            "description": "Please send my latest invoice.",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "open"
    assert data["priority"] == "medium"
    assert data["source"] == "manual"


def test_list_tickets_and_filter_by_status(client: TestClient) -> None:
    customer = _create_customer(client, email="list@example.com")
    client.post(
        "/api/v1/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Open issue",
            "description": "Issue 1",
            "status": "open",
        },
    )
    client.post(
        "/api/v1/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Pending issue",
            "description": "Issue 2",
            "status": "pending",
        },
    )
    client.post(
        "/api/v1/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Resolved issue",
            "description": "Issue 3",
            "status": "resolved",
        },
    )

    all_resp = client.get("/api/v1/tickets?skip=0&limit=2")
    assert all_resp.status_code == 200
    all_data = all_resp.json()
    assert all_data["total"] == 3
    assert len(all_data["items"]) == 2

    pending_resp = client.get("/api/v1/tickets?status=pending")
    assert pending_resp.status_code == 200
    pending_data = pending_resp.json()
    assert pending_data["total"] == 1
    assert pending_data["items"][0]["subject"] == "Pending issue"


def test_get_ticket_details_includes_customer_and_messages(client: TestClient) -> None:
    customer = _create_customer(client, email="details@example.com")
    ticket = client.post(
        "/api/v1/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Billing question",
            "description": "Charged twice on card.",
        },
    ).json()

    client.post(
        f"/api/v1/tickets/{ticket['id']}/messages",
        json={
            "sender_type": "customer",
            "sender_email": "details@example.com",
            "body": "Here is my receipt number.",
        },
    )

    detail_resp = client.get(f"/api/v1/tickets/{ticket['id']}")
    assert detail_resp.status_code == 200
    details = detail_resp.json()
    assert details["id"] == ticket["id"]
    assert details["customer"]["email"] == "details@example.com"
    assert len(details["messages"]) == 1
    assert details["messages"][0]["body"] == "Here is my receipt number."


def test_update_ticket_status_and_priority(client: TestClient) -> None:
    customer = _create_customer(client, email="update@example.com")
    ticket = client.post(
        "/api/v1/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Password reset",
            "description": "Cannot reset password.",
        },
    ).json()

    patch_resp = client.patch(
        f"/api/v1/tickets/{ticket['id']}",
        json={"status": "resolved", "priority": "low"},
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()
    assert updated["status"] == "resolved"
    assert updated["priority"] == "low"

    invalid_status_resp = client.patch(
        f"/api/v1/tickets/{ticket['id']}",
        json={"status": "closed"},
    )
    assert invalid_status_resp.status_code == 422


def test_invalid_ticket_id_handling(client: TestClient) -> None:
    assert client.get("/api/v1/tickets/99999").status_code == 404
    assert client.patch("/api/v1/tickets/99999", json={"status": "pending"}).status_code == 404
    assert client.delete("/api/v1/tickets/99999").status_code == 404


def test_delete_ticket_cascades_messages(client: TestClient) -> None:
    customer = _create_customer(client, email="delete@example.com")
    ticket = client.post(
        "/api/v1/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Delete test",
            "description": "Will be deleted.",
        },
    ).json()
    client.post(
        f"/api/v1/tickets/{ticket['id']}/messages",
        json={"sender_type": "customer", "body": "Initial message"},
    )

    del_resp = client.delete(f"/api/v1/tickets/{ticket['id']}")
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/tickets/{ticket['id']}").status_code == 404


def test_ticket_service_raises_not_found_for_missing_customer(db_session: Session) -> None:
    customer_service = CustomerService(db_session)
    created = customer_service.create_customer(
        CustomerCreate(name="Service User", email="service@example.com")
    )
    assert created.id > 0

    ticket_service = TicketService(db_session)
    with pytest.raises(NotFoundError):
        ticket_service.create_ticket(
            TicketCreate(
                customer_id=99999,
                subject="Missing customer",
                description="Should fail",
            )
        )
