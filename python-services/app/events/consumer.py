import logging
import time
from datetime import UTC, datetime
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import text

from app.db.session import engine
from app.events.projector import process
from app.security.go_client import go

log = logging.getLogger(__name__)


def consume_once(adapter=None, db=None):
    adapter, db = adapter or go(), db or engine()
    lease = adapter.lease(25)
    ids = []
    for raw in lease.events:
        if datetime.now(UTC) >= lease.expires_at:
            break
        try:
            process(raw, db)
        except (ValidationError, ValueError):
            try:
                event_id = str(UUID(str(raw.get("event_id"))))
            except (ValueError, TypeError):
                event_id = "invalid-id"
            with db.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO quarantine(event_id,reason) VALUES(:id,'invalid_or_unsupported_event') ON CONFLICT DO NOTHING"
                    ),
                    {"id": event_id},
                )
            log.error("event_quarantined id=%s", event_id)
            continue
        ids.append(UUID(str(raw["event_id"])))
    if ids:
        adapter.ack(lease.lease_id, ids)
    return len(ids)


def main():
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            n = consume_once()
            time.sleep(0.2 if n else 2)
        except Exception:
            log.warning("consumer_dependency_failure")
            time.sleep(5)


if __name__ == "__main__":
    main()
