from fastapi.testclient import TestClient


def test_add_and_list_ticket_messages(client: TestClient) -> None:
    customer = client.post(
        "/api/v1/customers",
        json={"name": "Bob", "email": "bob@example.com"},
    ).json()
    ticket = client.post(
        "/api/v1/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "App crash",
            "description": "App crashes on login.",
        },
    ).json()

    m1 = client.post(
        f"/api/v1/tickets/{ticket['id']}/messages",
        json={
            "sender_type": "customer",
            "sender_email": "bob@example.com",
            "body": "Happens on iOS 18.",
        },
    )
    assert m1.status_code == 201
    assert m1.json()["sender_type"] == "customer"

    m2 = client.post(
        f"/api/v1/tickets/{ticket['id']}/messages",
        json={
            "sender_type": "support",
            "sender_email": "agent@supportmate.ai",
            "body": "Thanks Bob, we are investigating this now.",
        },
    )
    assert m2.status_code == 201
    assert m2.json()["sender_type"] == "support"

    list_resp = client.get(f"/api/v1/tickets/{ticket['id']}/messages")
    assert list_resp.status_code == 200
    messages = list_resp.json()
    assert len(messages) == 2
    assert messages[0]["body"] == "Happens on iOS 18."
    assert messages[1]["body"] == "Thanks Bob, we are investigating this now."


def test_messages_invalid_ticket_id(client: TestClient) -> None:
    post_resp = client.post(
        "/api/v1/tickets/99999/messages",
        json={"sender_type": "customer", "body": "Hello?"},
    )
    assert post_resp.status_code == 404

    get_resp = client.get("/api/v1/tickets/99999/messages")
    assert get_resp.status_code == 404


def test_message_invalid_sender_type(client: TestClient) -> None:
    customer = client.post(
        "/api/v1/customers",
        json={"name": "Carol", "email": "carol@example.com"},
    ).json()
    ticket = client.post(
        "/api/v1/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Refund",
            "description": "Requesting refund.",
        },
    ).json()

    resp = client.post(
        f"/api/v1/tickets/{ticket['id']}/messages",
        json={"sender_type": "bot", "body": "Invalid sender"},
    )
    assert resp.status_code == 422
