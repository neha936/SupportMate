from fastapi.testclient import TestClient


def test_dashboard_stats_empty(client: TestClient) -> None:
    resp = client.get("/api/v1/dashboard/stats")
    assert resp.status_code == 200
    assert resp.json() == {
        "total_tickets": 0,
        "open_tickets": 0,
        "pending_tickets": 0,
        "resolved_tickets": 0,
        "total_customers": 0,
    }


def test_dashboard_stats_populated(client: TestClient) -> None:
    c1 = client.post(
        "/api/v1/customers",
        json={"name": "User 1", "email": "u1@example.com"},
    ).json()
    c2 = client.post(
        "/api/v1/customers",
        json={"name": "User 2", "email": "u2@example.com"},
    ).json()

    client.post(
        "/api/v1/tickets",
        json={
            "customer_id": c1["id"],
            "subject": "T1",
            "description": "Open ticket",
            "status": "open",
        },
    )
    client.post(
        "/api/v1/tickets",
        json={
            "customer_id": c1["id"],
            "subject": "T2",
            "description": "Pending ticket",
            "status": "pending",
        },
    )
    client.post(
        "/api/v1/tickets",
        json={
            "customer_id": c2["id"],
            "subject": "T3",
            "description": "Resolved ticket 1",
            "status": "resolved",
        },
    )
    client.post(
        "/api/v1/tickets",
        json={
            "customer_id": c2["id"],
            "subject": "T4",
            "description": "Resolved ticket 2",
            "status": "resolved",
        },
    )

    resp = client.get("/api/v1/dashboard/stats")
    assert resp.status_code == 200
    assert resp.json() == {
        "total_tickets": 4,
        "open_tickets": 1,
        "pending_tickets": 1,
        "resolved_tickets": 2,
        "total_customers": 2,
    }
