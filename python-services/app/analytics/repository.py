from sqlalchemy import text

from app.history.repository import freshness


def stats(conn, start, end, room=None):
    scope = "created_at>=:start AND created_at<:end" + (" AND room_id=:room" if room else "")
    params = {"start": start, "end": end, "room": room}
    result = dict(
        conn.execute(
            text(
                f"SELECT count(*) AS message_count,count(DISTINCT sender_id) AS distinct_senders FROM message_read WHERE {scope}"
            ),
            params,
        )
        .mappings()
        .one()
    )
    for period in ("day", "week"):
        rows = conn.execute(
            text(
                f"SELECT date_trunc('{period}',created_at) AS period,count(*) AS message_count FROM message_read WHERE {scope} GROUP BY 1 ORDER BY 1"
            ),
            params,
        ).mappings()
        result[f"{period}ly_volume" if period == "week" else "daily_volume"] = [dict(row) for row in rows]
    if room is None:
        result["successful_logins"] = conn.execute(
            text(
                "SELECT count(*) FROM activity_event WHERE type='user.login' AND occurred_at>=:start AND occurred_at<:end"
            ),
            params,
        ).scalar_one()
    if room is None:
        result["notification_states"] = dict(
            conn.execute(
                text("SELECT state,count(*) FROM notification_job WHERE channel<>'pointer' GROUP BY state")
            ).all()
        )
        result["fanout_failed"] = conn.execute(
            text("SELECT count(*) FROM fanout WHERE state='failed'")
        ).scalar_one()
        result["quarantined_events"] = conn.execute(text("SELECT count(*) FROM quarantine")).scalar_one()
    result["projection_as_of"] = freshness(conn)
    return result
