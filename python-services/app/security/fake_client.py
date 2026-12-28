import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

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


class FakeGo:
    """Synthetic local fixture only. Mutable state is process-local, never authoritative."""

    def __init__(self):
        self.tokens = {
            "Bearer alice": 1,
            "Bearer bob": 2,
            "Bearer room-admin": 3,
            "Bearer system-admin": 4,
            "Bearer inactive": 5,
        }
        self.rooms = {42: {1, 3}, 43: {2}}
        self.active = {i: i != 5 for i in range(1, 6)}
        self.version = 1
        self.online = True
        self.events = []
        self.leases = {}
        self.commands = {}
        self.epoch = datetime.now(UTC)

    def ready(self):
        if not self.online:
            raise unavailable()

    def authorize(self, credential, action, room_id=None):
        if not self.online:
            raise unavailable()
        actor = self.tokens.get(credential)
        if not actor or not self.active[actor]:
            raise ApiError(401, "invalid_session", "Invalid session")
        role = "system_admin" if actor == 4 else "room_admin" if actor == 3 else "member"
        allowed = (
            actor == 4
            if action.startswith("system.")
            else actor in self.rooms.get(room_id, set())
            if action.startswith("room.")
            else action in ("self.notifications.read", "self.notifications.write")
        )
        return Decision(
            subject_id=actor,
            allowed=allowed,
            role=role,
            authz_version=self.version,
            valid_until=datetime.now(UTC) + timedelta(seconds=15),
            reason_code="fixture",
        )

    def user(self, actor):
        return User(id=actor, username=f"fixture-{actor}", active=self.active[actor], created_at=self.epoch)

    def users(self, credential, limit, cursor):
        if not self.authorize(credential, "system.users.read").allowed:
            raise ApiError(403, "forbidden", "Forbidden")
        try:
            start = int(cursor or "0")
            if start < 0:
                raise ValueError()
        except ValueError as exc:
            raise ApiError(422, "invalid_cursor", "Invalid cursor") from exc
        ids = sorted(self.active)[start : start + limit]
        return UserPage(
            items=[self.user(i) for i in ids],
            next_cursor=str(start + limit) if start + limit < len(self.active) else None,
            active_count=sum(self.active.values()),
        )

    def update_user(self, credential, user_id, active, key, request_id):
        decision = self.authorize(credential, "system.users.update")
        if not decision.allowed:
            raise ApiError(403, "forbidden", "Forbidden")
        if user_id not in self.active:
            raise ApiError(404, "not_found", "User unavailable")
        if decision.subject_id == user_id and not active:
            raise ApiError(409, "conflict", "Cannot deactivate own account")
        previous = self.commands.get(key)
        if previous:
            if previous[:2] != (user_id, active):
                raise ApiError(409, "conflict", "Idempotency key reused")
            return previous[2]
        self.active[user_id] = active
        self.version += 1
        result = self.user(user_id)
        self.commands[key] = (user_id, active, result)
        return result

    def eligibility(self, event_id, room_id, recipient_id):
        if not self.online:
            raise unavailable()
        allowed = self.active.get(recipient_id, False) and recipient_id in self.rooms.get(room_id, set())
        return Eligibility(
            allowed=allowed,
            verified_address=f"fixture-{recipient_id}@example.invalid" if allowed else None,
            reason="fixture",
        )

    def recipients(self, room_id, cursor):
        if not self.online:
            raise unavailable()
        return Recipients(items=sorted(self.rooms.get(room_id, set())), next_cursor=None)

    def lease(self, batch_size):
        if not self.online:
            raise unavailable()
        lease_id = uuid4()
        events = self.events[:batch_size]
        self.leases[lease_id] = {str(e["event_id"]) for e in events}
        return Lease(lease_id=lease_id, expires_at=datetime.now(UTC) + timedelta(seconds=30), events=events)

    def ack(self, lease_id, ids):
        if not set(map(str, ids)) <= self.leases.pop(lease_id, set()):
            raise unavailable()
        self.events = [e for e in self.events if str(e["event_id"]) not in set(map(str, ids))]

    def snapshot(self, cursor):
        return Snapshot(epoch="fixture", count=0, sha256=hashlib.sha256(b"").hexdigest(), items=[])
