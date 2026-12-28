import pytest


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    "path", ["/api/messages/43", "/api/search?roomId=43&q=hello", "/api/messages/43/export"]
)
def test_cross_room_denied(client, path):
    resp = client.get(path, headers=auth("alice"))
    assert resp.status_code == 404
    assert resp.json()["error"]["request_id"] == resp.headers["X-Request-ID"]
    assert resp.headers["Cache-Control"] == "no-store"


def test_admin_denied(client):
    assert client.get("/api/admin/users", headers=auth("room-admin")).status_code == 403
    assert client.get("/api/messages/42", headers=auth("system-admin")).status_code == 404


def test_auth_and_validation(client, fake):
    assert client.get("/api/messages/42").status_code == 401
    assert client.get("/api/messages/42", headers=auth("inactive")).status_code == 401
    assert client.get("/api/search?q=x", headers=auth("alice")).status_code == 422
    assert (
        client.put(
            "/api/notifications/preferences",
            headers=auth("alice"),
            json={"email_enabled": True, "webhook_enabled": False, "user_id": 2},
        ).status_code
        == 422
    )
    fake.online = False
    assert client.get("/api/messages/42", headers=auth("alice")).status_code == 503


def test_deactivation(client):
    r = client.patch(
        "/api/admin/users/1",
        headers={**auth("system-admin"), "Idempotency-Key": "deactivate-fixture-0001"},
        json={"active": False},
    )
    assert r.status_code == 200 and not r.json()["active"]
    assert client.get("/api/messages/42", headers=auth("alice")).status_code == 401
