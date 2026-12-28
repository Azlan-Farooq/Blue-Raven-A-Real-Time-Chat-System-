from app.analytics.repository import stats
from app.core.pagination import window
from app.db.session import engine
from app.dependencies import guard
from app.security.go_client import go
from app.security.policy import authorize


def aggregate(token, start, end, room=None):
    actor = guard(token, "system.stats.read")
    start, end = window(start, end, True)
    with engine().connect() as conn:
        conn = conn.execution_options(isolation_level="REPEATABLE READ")
        result = stats(conn, start, end, room)
    if room is None:
        # Count requires independent system.users.read authorization in Go.
        authorize(token, "system.users.read")
        result["active_registered_users"] = go().users(token, 1, None).active_count
    result["window"] = {"from": start, "to": end}
    authorize(token, "system.stats.read", previous=actor)
    return result
