from datetime import UTC, datetime

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.exceptions import ApiError, missing, unavailable
from app.security.go_client import go


def credential(auth: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))) -> str:
    if (
        not auth
        or auth.scheme.lower() != "bearer"
        or not auth.credentials.strip()
        or len(auth.credentials) > 8185
    ):
        raise ApiError(401, "invalid_session", "Bearer credential required", {"WWW-Authenticate": "Bearer"})
    return "Bearer " + auth.credentials


def authorize(token, action, room_id=None, previous=None, adapter=None):
    adapter = adapter or go()
    try:
        decision = adapter.authorize(token, action, room_id)
    except ApiError as exc:
        if room_id is not None and exc.status in (403, 404):
            raise missing() from exc
        raise
    if decision.valid_until <= datetime.now(UTC):
        raise unavailable()
    if not decision.allowed or (action.startswith("system.") and decision.role != "system_admin"):
        if action.startswith("room."):
            raise missing()
        raise ApiError(403, "forbidden", "Permission denied")
    if previous and (
        decision.subject_id != previous.subject_id or decision.authz_version != previous.authz_version
    ):
        raise ApiError(409, "authorization_changed", "Authorization changed; retry request")
    return decision
