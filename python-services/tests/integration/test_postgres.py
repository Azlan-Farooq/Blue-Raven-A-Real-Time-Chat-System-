from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from conftest import event
from sqlalchemy import text

from app.events.bootstrap import bootstrap
from app.events.consumer import consume_once
from app.events.projector import process
from app.notifications.dispatcher import dispatch, due_ids, fanout_once
from app.notifications.repository import save_prefs

pytestmark = pytest.mark.integration


def auth(token="alice"):
    return {"Authorization": f"Bearer {token}"}


def test_history_search_paging_export(db, client):
    now = datetime.now(UTC)
    stamp = (now - timedelta(minutes=1)).isoformat()
    for mid in (701, 702, 703):
        process(event(mid, content="hello =unsafe", stamp=stamp), db)
    process(event(704, room=43, content="hello private", stamp=stamp), db)
    path = "/api/messages/42?limit=2"
    r = client.get(path, headers=auth())
    assert r.status_code == 200, r.text
    page = r.json()
    assert [x["id"] for x in page["items"]] == [703, 702]
    r = client.get(path + "&cursor=" + page["next_cursor"], headers=auth())
    assert [x["id"] for x in r.json()["items"]] == [701]
    assert (
        client.get("/api/messages/42?cursor=" + page["next_cursor"], headers=auth("room-admin")).status_code
        == 422
    )
    result = client.get("/api/search?roomId=42&q=hello&limit=1", headers=auth()).json()
    assert result["items"][0]["id"] == 703
    cursor = result["next_cursor"]
    assert (
        client.get("/api/search?roomId=42&q=hello&cursor=" + cursor, headers=auth()).json()["items"][0]["id"]
        == 702
    )
    assert client.get("/api/search?roomId=42&q=other&cursor=" + cursor, headers=auth()).status_code == 422
    assert client.get("/api/search?roomId=42&q=-hello", headers=auth()).status_code == 422
    assert len(client.get("/api/messages/42/export", headers=auth()).json()) == 3
    assert client.get("/api/messages/42", params={"to": stamp}, headers=auth()).json()["items"] == []
    stats = client.get("/api/admin/stats", headers=auth("system-admin")).json()
    assert stats["message_count"] == 4 and stats["distinct_senders"] == 1
    assert stats["daily_volume"][0]["message_count"] == 4


def test_duplicate_and_tombstone(db):
    e = event()
    assert process(e, db)
    assert not process(e, db)
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM fanout")).scalar_one() == 1
    deleted = {
        "event_id": str(uuid4()),
        "schema_version": 1,
        "type": "room.deleted",
        "occurred_at": datetime.now(UTC).isoformat(),
        "aggregate": {"kind": "room", "id": 42},
        "data": {"room_id": 42},
    }
    process(deleted, db)
    process(event(702), db)
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM message_read")).scalar_one() == 0
        assert c.execute(text("SELECT count(*) FROM fanout")).scalar_one() == 0


def test_lost_ack_replay_and_quarantine(db, fake, monkeypatch):
    fake.events = [event()]
    original = fake.ack
    monkeypatch.setattr(fake, "ack", lambda *a: (_ for _ in ()).throw(RuntimeError("lost ACK")))
    with pytest.raises(RuntimeError):
        consume_once(fake, db)
    monkeypatch.setattr(fake, "ack", original)
    assert consume_once(fake, db) == 1
    assert fake.events == []
    bad = event(702)
    bad["schema_version"] = 2
    fake.events = [bad]
    assert consume_once(fake, db) == 0
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM message_read")).scalar_one() == 1
        assert c.execute(text("SELECT count(*) FROM quarantine")).scalar_one() == 1


def test_notification_ownership_and_revocation(db, fake, client):
    with db.begin() as c:
        save_prefs(c, 3, {"email_enabled": True, "webhook_enabled": False})
    process(event(), db)
    assert fanout_once(fake, db)
    jobs = due_ids(db)
    assert len(jobs) == 1
    pointers = client.get("/api/notifications", headers=auth("room-admin")).json()["items"]
    assert len(pointers) == 1
    ptr = pointers[0]["id"]
    assert client.post(f"/api/notifications/{ptr}/read", headers=auth("alice")).status_code == 404
    assert client.post(f"/api/notifications/{ptr}/read", headers=auth("room-admin")).status_code == 200
    assert client.post(f"/api/notifications/{ptr}/read", headers=auth("room-admin")).status_code == 200
    fake.rooms[42].remove(3)
    assert dispatch(jobs[0], fake, db) == "suppressed"
    assert client.get("/api/notifications", headers=auth("room-admin")).json()["items"] == []


def test_delivery_retry_exhaustion_and_optout(db, fake, monkeypatch):
    with db.begin() as c:
        save_prefs(c, 3, {"email_enabled": True, "webhook_enabled": False})
    process(event(), db)
    fanout_once(fake, db)
    job = due_ids(db)[0]
    monkeypatch.setattr(
        "app.notifications.email.deliver", lambda *a: (_ for _ in ()).throw(OSError("SMTP unavailable"))
    )
    for attempt in range(5):
        assert dispatch(job, fake, db) == ("failed" if attempt == 4 else "pending")
        with db.begin() as c:
            c.execute(text("UPDATE notification_job SET next_attempt=now() WHERE job_id=:id"), {"id": job})
    assert dispatch(job, fake, db) == "not_claimed"
    process(event(702), db)
    fanout_once(fake, db)
    job = due_ids(db)[0]
    with db.begin() as c:
        save_prefs(c, 3, {"email_enabled": False, "webhook_enabled": False})
    assert dispatch(job, fake, db) == "suppressed"


def test_bootstrap_manifest(db, fake):
    assert bootstrap(fake, db) == 0
    with pytest.raises(RuntimeError):
        bootstrap(fake, db)


def test_recheck_revocation(db, client, fake, monkeypatch):
    from app.history import repository

    process(event(), db)
    original = repository.messages

    def revoke(*args, **kwargs):
        result = original(*args, **kwargs)
        fake.rooms[42].remove(1)
        return result

    monkeypatch.setattr(repository, "messages", revoke)
    response = client.get("/api/messages/42", headers=auth())
    assert response.status_code == 404 and "hello" not in response.text


def test_snapshot_nonempty_and_checksum(db, fake, monkeypatch):
    import hashlib
    import json

    from app.events.schemas import MessageData
    from app.security.contracts import Snapshot

    payload = event()["data"]
    canonical = MessageData.model_validate(payload).model_dump(mode="json")
    digest = hashlib.sha256(
        (json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()
    ).hexdigest()
    monkeypatch.setattr(
        fake, "snapshot", lambda _: Snapshot(epoch="cutover", count=1, sha256="0" * 64, items=[payload])
    )
    with pytest.raises(RuntimeError):
        bootstrap(fake, db)
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM message_read")).scalar_one() == 0
    monkeypatch.setattr(
        fake, "snapshot", lambda _: Snapshot(epoch="cutover", count=1, sha256=digest, items=[payload])
    )
    assert bootstrap(fake, db) == 1
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM fanout")).scalar_one() == 0


def test_lease_expiry_recovery_and_mock_send(db, fake):
    from app.notifications.dispatcher import claim

    with db.begin() as c:
        save_prefs(c, 3, {"email_enabled": True, "webhook_enabled": False})
    process(event(), db)
    fanout_once(fake, db)
    job = due_ids(db)[0]
    assert claim(job, db)
    assert dispatch(job, fake, db) == "not_claimed"
    with db.begin() as c:
        c.execute(
            text("UPDATE notification_job SET lease_until=now()-interval '1 second' WHERE job_id=:id"),
            {"id": job},
        )
    assert dispatch(job, fake, db) == "sent"
    with db.connect() as c:
        assert (
            c.execute(
                text("SELECT count(*) FROM notification_attempt WHERE job_id=:id AND outcome='mock_sent'"),
                {"id": job},
            ).scalar_one()
            == 1
        )
    assert dispatch(job, fake, db) == "not_claimed"
