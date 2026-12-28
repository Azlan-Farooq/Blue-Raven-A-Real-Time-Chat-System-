from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.core.exceptions import ApiError
from app.security.go_client import HttpGo
from app.security.policy import authorize


def test_real_transport_separates_credentials():
    def handler(request):
        assert request.url.path == "/internal/v1/authorize"
        assert request.headers["X-Service-Token"] == "service"
        assert request.headers["Authorization"] == "Bearer user"
        return httpx.Response(
            200,
            json={
                "subject_id": 7,
                "allowed": True,
                "role": "member",
                "authz_version": 1,
                "valid_until": (datetime.now(UTC) + timedelta(seconds=30)).isoformat(),
                "reason_code": "ok",
            },
        )

    c = HttpGo("https://core.test", "service", httpx.MockTransport(handler))
    assert authorize("Bearer user", "room.history.read", 42, adapter=c).subject_id == 7


@pytest.mark.parametrize("status,expected", [(401, 401), (403, 404), (404, 404), (500, 503), (302, 503)])
def test_error_mapping(status, expected):
    c = HttpGo("https://core.test", "service", httpx.MockTransport(lambda _: httpx.Response(status)))
    with pytest.raises(ApiError) as ex:
        authorize("Bearer user", "room.history.read", 42, adapter=c)
    assert ex.value.status == expected


def test_invalid_contract_fails_closed():
    c = HttpGo(
        "https://core.test",
        "service",
        httpx.MockTransport(lambda _: httpx.Response(200, json={"allowed": True})),
    )
    with pytest.raises(ApiError) as ex:
        authorize("Bearer user", "room.history.read", 42, adapter=c)
    assert ex.value.status == 503


def test_fake_revocation(fake):
    assert authorize("Bearer alice", "room.history.read", 42, adapter=fake).subject_id == 1
    fake.active[1] = False
    with pytest.raises(ApiError) as ex:
        authorize("Bearer alice", "room.history.read", 42, adapter=fake)
    assert ex.value.status == 401
