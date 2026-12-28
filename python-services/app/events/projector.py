import hashlib
import json

from sqlalchemy import text

from app.db.session import engine
from app.events.schemas import Deleted, Envelope, Login, MessageData


def room_lock(conn, room_id):
    conn.execute(text("SELECT pg_advisory_xact_lock(:room)"), {"room": room_id})


def insert_message(conn, payload):
    params = payload.model_dump()
    inserted = conn.execute(
        text(
            "INSERT INTO message_read(message_id,room_id,sender_id,content,created_at) VALUES(:id,:room_id,:sender_id,:content,:timestamp) ON CONFLICT(message_id) DO NOTHING RETURNING message_id"
        ),
        params,
    ).scalar_one_or_none()
    if inserted is None:
        existing = conn.execute(
            text("SELECT room_id,sender_id,content,created_at FROM message_read WHERE message_id=:id"), params
        ).one()
        if tuple(existing) != (payload.room_id, payload.sender_id, payload.content, payload.timestamp):
            raise ValueError("Canonical message conflict")
    return inserted is not None


def process(raw, db=None):
    event = Envelope.model_validate(raw)
    payload = event.payload()
    canonical = json.dumps(
        event.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    with (db or engine()).begin() as conn:
        inserted = conn.execute(
            text(
                "INSERT INTO event_inbox(event_id,event_type,digest) VALUES(:id,:type,:digest) ON CONFLICT DO NOTHING RETURNING event_id"
            ),
            {"id": event.event_id, "type": event.type, "digest": digest},
        ).scalar_one_or_none()
        if inserted is None:
            old = conn.execute(
                text("SELECT digest FROM event_inbox WHERE event_id=:id"), {"id": event.event_id}
            ).scalar_one()
            if old != digest:
                raise ValueError("Event ID reused with different payload")
            return False
        if isinstance(payload, (MessageData, Deleted)):
            room_lock(conn, payload.room_id)
        if isinstance(payload, MessageData):
            gone = conn.execute(
                text("SELECT 1 FROM room_tombstone WHERE room_id=:room"), {"room": payload.room_id}
            ).scalar_one_or_none()
            if not gone and insert_message(conn, payload):
                conn.execute(
                    text(
                        "INSERT INTO fanout(event_id,room_id,message_id,sender_id) VALUES(:event,:room,:message,:sender)"
                    ),
                    {
                        "event": event.event_id,
                        "room": payload.room_id,
                        "message": payload.id,
                        "sender": payload.sender_id,
                    },
                )
        elif isinstance(payload, Deleted):
            args = {"room": payload.room_id, "time": event.occurred_at}
            conn.execute(
                text(
                    "INSERT INTO room_tombstone(room_id,deleted_at) VALUES(:room,:time) ON CONFLICT DO NOTHING"
                ),
                args,
            )
            for table in ("notification_job", "fanout", "message_read"):
                conn.execute(text(f"DELETE FROM {table} WHERE room_id=:room"), args)
        elif isinstance(payload, Login):
            conn.execute(
                text(
                    "INSERT INTO activity_event(event_id,user_id,type,occurred_at) VALUES(:event,:user,'user.login',:time)"
                ),
                {"event": event.event_id, "user": payload.user_id, "time": payload.occurred_at},
            )
        # Account/membership events are acknowledged but not projected: live policy determines access.
        conn.execute(
            text("UPDATE projection_state SET as_of=GREATEST(as_of,:time) WHERE singleton"),
            {"time": event.occurred_at},
        )
    return True
