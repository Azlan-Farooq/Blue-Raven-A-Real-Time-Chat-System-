from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from app.config import settings
from app.events.projector import process


def main():
    if settings().go_adapter != "fake" or settings().environment == "production":
        raise RuntimeError("Demo seed only supports local fake adapter")
    now = datetime.now(UTC).replace(microsecond=0)
    # Fixed timestamps and IDs make repeat runs deterministic.
    now = now.replace(hour=0, minute=0, second=0)
    for i, room, sender, content in [
        (701, 42, 1, "Hello from Alice"),
        (702, 42, 3, "Hello from room admin"),
        (703, 43, 2, "Private Bob room"),
    ]:
        timestamp = (now - timedelta(minutes=1)).isoformat()
        process(
            {
                "event_id": str(uuid5(NAMESPACE_URL, f"blueraven-demo-{i}-{now.date()}")),
                "schema_version": 1,
                "type": "message.created",
                "occurred_at": timestamp,
                "aggregate": {"kind": "room", "id": room},
                "data": {
                    "id": i + int(now.strftime("%Y%m%d")) * 1000,
                    "room_id": room,
                    "sender_id": sender,
                    "content": content,
                    "timestamp": timestamp,
                },
            }
        )
    print("Demo events inserted or already processed.")


if __name__ == "__main__":
    main()
