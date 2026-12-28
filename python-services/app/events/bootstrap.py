"""Run only during coordinated write/consumer/worker pause on an empty Python database."""

import argparse
import hashlib
import json

from sqlalchemy import text

from app.db.session import engine
from app.events.projector import insert_message
from app.events.schemas import MessageData
from app.security.go_client import go


def bootstrap(adapter=None, db=None):
    adapter, db = adapter or go(), db or engine()
    checksum = hashlib.sha256()
    count, cursor, manifest, last_id = 0, None, None, 0
    with db.begin() as conn:
        conn.execute(
            text(
                "LOCK TABLE message_read, event_inbox, room_tombstone, projection_state IN ACCESS EXCLUSIVE MODE"
            )
        )
        if conn.execute(
            text(
                "SELECT EXISTS(SELECT 1 FROM message_read UNION ALL SELECT 1 FROM event_inbox UNION ALL SELECT 1 FROM room_tombstone) OR EXISTS(SELECT 1 FROM projection_state WHERE snapshot_epoch IS NOT NULL)"
            )
        ).scalar_one():
            raise RuntimeError("Bootstrap requires empty uninitialized projection")
        while True:
            page = adapter.snapshot(cursor)
            observed = (page.epoch, page.count, page.sha256)
            if manifest is None:
                manifest = observed
            if manifest != observed:
                raise RuntimeError("Snapshot manifest changed")
            for raw in page.items:
                message = MessageData.model_validate(raw)
                if message.id <= last_id:
                    raise RuntimeError("Snapshot must be sorted by unique message ID")
                last_id = message.id
                # Canonical JSON is normalized by MessageData (UTC timestamps agreed with Go).
                checksum.update(
                    (
                        json.dumps(
                            message.model_dump(mode="json"),
                            sort_keys=True,
                            separators=(",", ":"),
                            ensure_ascii=False,
                        )
                        + "\n"
                    ).encode()
                )
                insert_message(conn, message)
                count += 1
                if count > page.count:
                    raise RuntimeError("Snapshot count exceeded")
            if page.next_cursor is None:
                break
            if not page.items or page.next_cursor == cursor:
                raise RuntimeError("Snapshot did not advance")
            cursor = page.next_cursor
        if count != manifest[1] or checksum.hexdigest() != manifest[2]:
            raise RuntimeError("Snapshot manifest mismatch")
        conn.execute(
            text(
                "UPDATE projection_state SET snapshot_epoch=:epoch,as_of=(SELECT max(created_at) FROM message_read) WHERE singleton"
            ),
            {"epoch": manifest[0]},
        )
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-maintenance", action="store_true", required=True)
    parser.parse_args()
    print(f"Imported rows: {bootstrap()}")
