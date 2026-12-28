import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import settings
from app.db.session import engine
from app.security.go_client import go
from app.security.rate_limiter import redis_client


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("GO_ADAPTER", "fake")
    settings.cache_clear()
    go.cache_clear()
    engine.cache_clear()
    redis_client.cache_clear()
    yield
    if engine.cache_info().currsize:
        engine().dispose()
    settings.cache_clear()
    go.cache_clear()
    engine.cache_clear()
    redis_client.cache_clear()


@pytest.fixture
def fake():
    return go()


@pytest.fixture
def client(monkeypatch):
    from app.main import app

    # API tests isolate auth and database behavior; Redis-specific test exercises actual limiter.
    monkeypatch.setattr("app.dependencies.limit", lambda *args: None)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db(monkeypatch):
    url = os.getenv("BR_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set BR_TEST_DATABASE_URL to a dedicated disposable migrated database")
    monkeypatch.setenv("DATABASE_URL", url)
    settings.cache_clear()
    engine.cache_clear()
    db = engine()
    with db.begin() as c:
        for table in (
            "notification_attempt",
            "notification_job",
            "fanout",
            "activity_event",
            "event_inbox",
            "message_read",
            "room_tombstone",
            "notification_pref",
            "quarantine",
        ):
            c.execute(text(f"DELETE FROM {table}"))
        c.execute(text("UPDATE projection_state SET as_of=NULL,snapshot_epoch=NULL"))
    yield db


def event(mid=701, room=42, sender=1, content="hello", stamp=None, event_id=None):
    stamp = stamp or datetime.now(UTC).isoformat()
    return {
        "event_id": str(event_id or uuid4()),
        "schema_version": 1,
        "type": "message.created",
        "occurred_at": stamp,
        "aggregate": {"kind": "room", "id": room},
        "data": {"id": mid, "room_id": room, "sender_id": sender, "content": content, "timestamp": stamp},
    }
