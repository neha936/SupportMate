from fastapi.testclient import TestClient


def test_create_customer(client: TestClient) -> None:
    response = client.post(
        "/api/v1/customers",
        json={
            "name": "Alice Johnson",
            "email": "alice@example.com",
            "phone": "+1-555-0100",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["id"] > 0
    assert data["name"] == "Alice Johnson"
    assert data["email"] == "alice@example.com"
    assert data["phone"] == "+1-555-0100"
    assert "created_at" in data
    assert "updated_at" in data


def test_prevent_duplicate_customer_email(client: TestClient) -> None:
    payload = {"name": "Alice Johnson", "email": "alice@example.com"}
    first = client.post("/api/v1/customers", json=payload)
    assert first.status_code == 201

    duplicate = client.post(
        "/api/v1/customers",
        json={"name": "Alice Duplicate", "email": "ALICE@example.com"},
    )
    assert duplicate.status_code == 409
    assert "already exists" in duplicate.json()["detail"].lower()


def test_list_and_get_customers(client: TestClient) -> None:
    c1 = client.post(
        "/api/v1/customers",
        json={"name": "Customer One", "email": "one@example.com"},
    ).json()
    c2 = client.post(
        "/api/v1/customers",
        json={"name": "Customer Two", "email": "two@example.com"},
    ).json()

    list_resp = client.get("/api/v1/customers?skip=0&limit=1")
    assert list_resp.status_code == 200
    body = list_resp.json()
    assert body["total"] == 2
    assert body["skip"] == 0
    assert body["limit"] == 1
    assert len(body["items"]) == 1

    get_resp = client.get(f"/api/v1/customers/{c1['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["email"] == c1["email"]

    missing_resp = client.get("/api/v1/customers/99999")
    assert missing_resp.status_code == 404

    update_resp = client.patch(
        f"/api/v1/customers/{c2['id']}",
        json={"name": "Customer Two Updated", "phone": "555-0200"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["name"] == "Customer Two Updated"
    assert update_resp.json()["phone"] == "555-0200"
