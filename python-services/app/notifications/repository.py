from sqlalchemy import text


def prefs(conn, user):
    row = (
        conn.execute(
            text("SELECT email_enabled,webhook_enabled FROM notification_pref WHERE user_id=:user"),
            {"user": user},
        )
        .mappings()
        .one_or_none()
    )
    return dict(row) if row else {"email_enabled": False, "webhook_enabled": False}


def save_prefs(conn, user, body):
    conn.execute(
        text(
            "INSERT INTO notification_pref(user_id,email_enabled,webhook_enabled) VALUES(:user,:email_enabled,:webhook_enabled) ON CONFLICT(user_id) DO UPDATE SET email_enabled=excluded.email_enabled,webhook_enabled=excluded.webhook_enabled,updated_at=now()"
        ),
        {"user": user, **body},
    )


def destination(conn, user):
    return (
        conn.execute(
            text("SELECT url,secret_ref FROM webhook_config WHERE owner_id=:user AND active"), {"user": user}
        )
        .mappings()
        .one_or_none()
    )


def pointers(conn, user, limit, position):
    args = {"user": user, "limit": limit}
    where = "recipient_id=:user AND channel='pointer' AND state='sent'"
    if position:
        where += " AND (created_at,job_id)<(:ts,:id)"
        args.update(ts=position[0], id=position[1])
    return list(
        conn.execute(
            text(
                "SELECT job_id AS id,event_id,room_id,message_id,(read_at IS NOT NULL) AS read,created_at FROM notification_job WHERE "
                + where
                + " ORDER BY created_at DESC,job_id DESC LIMIT :limit"
            ),
            args,
        ).mappings()
    )
