from datetime import datetime
from uuid import UUID

from sqlalchemy import text

from app.core.exceptions import ApiError, missing
from app.core.pagination import decode, encode, fingerprint
from app.db.session import engine
from app.dependencies import guard
from app.notifications import repository
from app.security.go_client import go
from app.security.policy import authorize


def preferences(token, body=None):
    action = "self.notifications.read" if body is None else "self.notifications.write"
    actor = guard(token, action, category="read" if body is None else "mutation")
    with engine().begin() as conn:
        if body is not None:
            if body.webhook_enabled and not repository.destination(conn, actor.subject_id):
                raise ApiError(409, "webhook_not_approved", "No approved webhook destination")
            repository.save_prefs(conn, actor.subject_id, body.model_dump())
        result = repository.prefs(conn, actor.subject_id)
        authorize(token, action, previous=actor)
    return result


def list_pointers(token, limit, cursor):
    actor = guard(token, "self.notifications.read")
    scope = fingerprint("pointers", actor.subject_id)
    pos = decode(cursor, scope) if cursor else None
    position = (datetime.fromisoformat(pos[0]), UUID(pos[1])) if pos else None
    # Scan bounded candidates. An empty page may still have a next cursor after revocation filtering.
    with engine().connect() as conn:
        rows = repository.pointers(conn, actor.subject_id, limit + 1, position)
    result = []
    for row in rows[:limit]:
        if go().eligibility(row["event_id"], row["room_id"], actor.subject_id).allowed:
            result.append(dict(row))
    next_cursor = (
        encode(scope, [rows[limit - 1]["created_at"].isoformat(), str(rows[limit - 1]["id"])])
        if len(rows) > limit
        else None
    )
    authorize(token, "self.notifications.read", previous=actor)
    return {"items": result, "next_cursor": next_cursor}


def mark_read(token, job_id):
    actor = guard(token, "self.notifications.write", category="mutation")
    args = {"id": job_id, "user": actor.subject_id}
    with engine().begin() as conn:
        row = (
            conn.execute(
                text(
                    "SELECT room_id,event_id FROM notification_job WHERE job_id=:id AND recipient_id=:user AND channel='pointer' AND state='sent' FOR UPDATE"
                ),
                args,
            )
            .mappings()
            .one_or_none()
        )
        if row is None or not go().eligibility(row["event_id"], row["room_id"], actor.subject_id).allowed:
            raise missing()
        authorize(token, "self.notifications.write", previous=actor)
        conn.execute(
            text("UPDATE notification_job SET read_at=COALESCE(read_at,now()) WHERE job_id=:id"), args
        )
    return {"read": True}
