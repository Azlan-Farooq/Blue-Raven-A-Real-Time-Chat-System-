import random
from uuid import uuid4

from sqlalchemy import text

from app.db.session import engine
from app.events.projector import room_lock
from app.notifications import email, repository, webhook
from app.security.go_client import go

MAX_ATTEMPTS = 5


def delay(attempt):
    return min(300, 2 ** min(attempt, 8) * 5) + random.randint(0, 5)


def fanout_once(adapter=None, db=None):
    adapter, db = adapter or go(), db or engine()
    with db.connect() as conn:
        candidate = (
            conn.execute(
                text(
                    "SELECT event_id,room_id FROM fanout WHERE state='pending' AND due_at<=now() ORDER BY due_at LIMIT 1"
                )
            )
            .mappings()
            .one_or_none()
        )
    if candidate is None:
        return False
    with db.begin() as conn:
        room_lock(conn, candidate["room_id"])
        row = (
            conn.execute(
                text(
                    "SELECT * FROM fanout WHERE event_id=:id AND state='pending' AND due_at<=now() FOR UPDATE"
                ),
                {"id": candidate["event_id"]},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return True
        args = {"id": row["event_id"]}
        try:
            page = adapter.recipients(row["room_id"], row["cursor"])
            if page.next_cursor is not None and (not page.items or page.next_cursor == row["cursor"]):
                raise ValueError("Recipient cursor did not advance")
        except Exception:
            attempts = row["attempts"] + 1
            conn.execute(
                text(
                    "UPDATE fanout SET attempts=:attempts,state=:state,due_at=now()+make_interval(secs=>:delay) WHERE event_id=:id"
                ),
                {
                    **args,
                    "attempts": attempts,
                    "state": "failed" if attempts >= MAX_ATTEMPTS else "pending",
                    "delay": delay(attempts),
                },
            )
            return True
        for recipient in set(page.items) - {row["sender_id"]}:
            pref = repository.prefs(conn, recipient)
            channels = ["pointer"]
            if pref["email_enabled"]:
                channels.append("email")
            if pref["webhook_enabled"] and repository.destination(conn, recipient):
                channels.append("webhook")
            for channel in channels:
                conn.execute(
                    text(
                        "INSERT INTO notification_job(job_id,event_id,recipient_id,room_id,message_id,channel,state) VALUES(:job,:event,:user,:room,:message,:channel,:state) ON CONFLICT(event_id,recipient_id,channel) DO NOTHING"
                    ),
                    {
                        "job": uuid4(),
                        "event": row["event_id"],
                        "user": recipient,
                        "room": row["room_id"],
                        "message": row["message_id"],
                        "channel": channel,
                        "state": "sent" if channel == "pointer" else "pending",
                    },
                )
        conn.execute(
            text("UPDATE fanout SET cursor=:cursor,state=:state,attempts=0,due_at=now() WHERE event_id=:id"),
            {**args, "cursor": page.next_cursor, "state": "done" if page.next_cursor is None else "pending"},
        )
    return True


def due_ids(db=None):
    db = db or engine()
    with db.begin() as conn:
        # Expired final-attempt leases are uncertain: don't silently retry indefinitely.
        expired = (
            conn.execute(
                text(
                    "UPDATE notification_job SET state='failed',lease_token=NULL,lease_until=NULL WHERE state='leased' AND lease_until<=now() AND attempt_count>=:max RETURNING job_id"
                ),
                {"max": MAX_ATTEMPTS},
            )
            .scalars()
            .all()
        )
        for job_id in expired:
            conn.execute(
                text(
                    "INSERT INTO notification_attempt(attempt_id,job_id,outcome) VALUES(:id,:job,'lease_expired_delivery_uncertain')"
                ),
                {"id": uuid4(), "job": job_id},
            )
        return list(
            conn.execute(
                text(
                    "SELECT job_id FROM notification_job WHERE attempt_count<:max AND ((state='pending' AND next_attempt<=now()) OR (state='leased' AND lease_until<=now())) ORDER BY next_attempt LIMIT 100"
                ),
                {"max": MAX_ATTEMPTS},
            ).scalars()
        )


def claim(job_id, db):
    token = uuid4()
    with db.begin() as conn:
        row = (
            conn.execute(
                text("""UPDATE notification_job SET state='leased',lease_token=:token,lease_until=now()+interval '90 seconds',attempt_count=attempt_count+1
           WHERE job_id=:id AND attempt_count<:max AND ((state='pending' AND next_attempt<=now()) OR (state='leased' AND lease_until<=now())) RETURNING *"""),
                {"id": job_id, "token": token, "max": MAX_ATTEMPTS},
            )
            .mappings()
            .one_or_none()
        )
        if row:
            conn.execute(
                text(
                    "INSERT INTO notification_attempt(attempt_id,job_id,outcome) VALUES(:id,:job,'claimed_delivery_uncertain_until_finalized')"
                ),
                {"id": uuid4(), "job": job_id},
            )
        return dict(row) if row else None


def finish(job, state, outcome, db):
    if state == "pending" and job["attempt_count"] >= MAX_ATTEMPTS:
        state = "failed"
    with db.begin() as conn:
        updated = conn.execute(
            text(
                "UPDATE notification_job SET state=:state,lease_token=NULL,lease_until=NULL,next_attempt=now()+make_interval(secs=>:delay) WHERE job_id=:id AND lease_token=:token AND state='leased' RETURNING job_id"
            ),
            {
                "state": state,
                "delay": delay(job["attempt_count"]),
                "id": job["job_id"],
                "token": job["lease_token"],
            },
        ).scalar_one_or_none()
        if updated:
            conn.execute(
                text("INSERT INTO notification_attempt(attempt_id,job_id,outcome) VALUES(:id,:job,:outcome)"),
                {"id": uuid4(), "job": updated, "outcome": outcome},
            )
    return state if updated else "lease_lost"


def dispatch(job_id, adapter=None, db=None):
    adapter, db = adapter or go(), db or engine()
    job = claim(job_id, db)
    if job is None:
        return "not_claimed"
    try:
        with db.connect() as conn:
            pref = repository.prefs(conn, job["recipient_id"])
            destination = (
                repository.destination(conn, job["recipient_id"]) if job["channel"] == "webhook" else None
            )
        if not pref.get(f"{job['channel']}_enabled", False) or (
            job["channel"] == "webhook" and not destination
        ):
            return finish(job, "suppressed", "opt_out_or_unapproved", db)
        eligibility = adapter.eligibility(job["event_id"], job["room_id"], job["recipient_id"])
        if not eligibility.allowed or (job["channel"] == "email" and not eligibility.verified_address):
            return finish(job, "suppressed", "ineligible", db)
        # Last check is the authorization linearization point; external delivery itself cannot be atomic with Go.
        outcome = (
            email.deliver(eligibility.verified_address, job_id)
            if job["channel"] == "email"
            else webhook.deliver(destination, job)
        )
        return finish(job, "suppressed" if outcome == "not_configured" else "sent", outcome, db)
    except webhook.BlockedDestination:
        return finish(job, "suppressed", "destination_blocked", db)
    except Exception:
        return finish(job, "pending", "delivery_failure_or_uncertain", db)
