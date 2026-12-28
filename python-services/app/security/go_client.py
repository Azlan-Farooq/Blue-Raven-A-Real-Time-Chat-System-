import json
import ssl
from functools import lru_cache

import httpx
from pydantic import ValidationError

from app.config import settings
from app.core.exceptions import ApiError, unavailable
from app.security.contracts import (
    Decision,
    Eligibility,
    Lease,
    Recipients,
    Snapshot,
    User,
    UserPage,
)


class HttpGo:
    def __init__(self, base_url, token, transport=None, ca_file=None):
        self.client = httpx.Client(
            base_url=base_url.rstrip("/") + "/internal/v1/",
            headers={"X-Service-Token": token},
            timeout=httpx.Timeout(4, connect=2),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
            verify=ssl.create_default_context(cafile=ca_file),
        )

    def call(self, method, path, model=None, credential=None, extra_headers=None, **kwargs):
        headers = dict(extra_headers or {})
        if credential:
            headers["Authorization"] = credential
        try:
            with self.client.stream(method, path, headers=headers, **kwargs) as response:
                if response.status_code in (401, 403, 404, 409) and credential:
                    code = {
                        401: "invalid_session",
                        403: "forbidden",
                        404: "room_unavailable",
                        409: "conflict",
                    }[response.status_code]
                    raise ApiError(response.status_code, code, "Operation denied")
                if not response.is_success:
                    raise unavailable()
                if model is None:
                    return None
                buf = bytearray()
                for chunk in response.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) > 4 * 1024 * 1024:
                        raise unavailable()
                return model.model_validate_json(bytes(buf))
        except (httpx.HTTPError, ValidationError, ValueError, json.JSONDecodeError) as exc:
            raise unavailable() from exc

    def ready(self):
        self.call("GET", "ready")

    def authorize(self, credential, action, room_id=None):
        return self.call(
            "POST", "authorize", Decision, credential, json={"action": action, "room_id": room_id}
        )

    def users(self, credential, limit, cursor):
        return self.call(
            "GET",
            "admin/users",
            UserPage,
            credential,
            params={"limit": limit, **({"cursor": cursor} if cursor else {})},
        )

    def update_user(self, credential, user_id, active, key, request_id):
        return self.call(
            "PATCH",
            f"admin/users/{user_id}",
            User,
            credential,
            {"Idempotency-Key": key, "X-Request-ID": request_id},
            json={"active": active},
        )

    def eligibility(self, event_id, room_id, recipient_id):
        return self.call(
            "POST",
            "notifications/eligibility",
            Eligibility,
            json={"event_id": str(event_id), "room_id": room_id, "recipient_id": recipient_id},
        )

    def recipients(self, room_id, cursor):
        return self.call(
            "GET",
            "notifications/recipients",
            Recipients,
            params={"room_id": room_id, **({"cursor": cursor} if cursor else {})},
        )

    def lease(self, batch_size):
        return self.call("POST", "events/lease", Lease, json={"batch_size": batch_size})

    def ack(self, lease_id, ids):
        self.call("POST", "events/ack", json={"lease_id": str(lease_id), "event_ids": list(map(str, ids))})

    def snapshot(self, cursor):
        return self.call(
            "GET",
            "snapshot/messages",
            Snapshot,
            params={"limit": 100, **({"cursor": cursor} if cursor else {})},
        )


@lru_cache
def go():
    cfg = settings()
    if cfg.go_adapter == "fake":
        from app.security.fake_client import FakeGo

        return FakeGo()
    return HttpGo(cfg.go_internal_base_url, cfg.go_service_token.get_secret_value(), ca_file=cfg.go_ca_file)
