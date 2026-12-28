from datetime import datetime

from app.core.exceptions import ApiError
from app.core.pagination import decode, encode, fingerprint, utc, window
from app.db.session import engine
from app.dependencies import guard
from app.history import repository
from app.history.exporter import MAX_ROWS, encode_export
from app.history.schemas import HistoryPage, Message
from app.security.policy import authorize


def history(token, room, start, end, q, limit, cursor):
    action = "room.search" if q is not None else "room.history.read"
    actor = guard(token, action, room, "search" if q is not None else "read")
    q = q.strip() if q is not None else None
    if q == "":
        raise ApiError(422, "invalid_search", "Search cannot be empty")
    start = utc(start) if start else None
    end = utc(end) if end else None
    scope = fingerprint(actor.subject_id, room, action, q, start, end)
    pos = decode(cursor, scope) if cursor else None
    if pos:
        position = (datetime.fromisoformat(pos["time"]), pos["id"])
        start, end = (datetime.fromisoformat(v) if v else None for v in pos["bounds"])
    else:
        position = None
        start, end = window(start, end, q is not None)
    with engine().connect() as conn:
        conn = conn.execution_options(isolation_level="REPEATABLE READ")
        rows = list(repository.messages(conn, room, start, end, q, position, limit + 1))
        as_of = repository.freshness(conn)
    items = [Message.model_validate(dict(row)) for row in rows[:limit]]
    next_cursor = None
    if len(rows) > limit:
        last = items[-1]
        next_cursor = encode(
            scope,
            {
                "time": last.timestamp.isoformat(),
                "id": last.id,
                "bounds": [v.isoformat() if v else None for v in (start, end)],
            },
        )
    authorize(token, action, room, actor)
    return HistoryPage(items=items, next_cursor=next_cursor, projection_as_of=as_of)


def export(token, room, start, end, fmt):
    actor = guard(token, "room.export", room, "export")
    start, end = window(start, end, True)
    with engine().connect() as conn:
        conn = conn.execution_options(stream_results=True, max_row_buffer=100)
        data = encode_export(repository.messages(conn, room, start, end, None, None, MAX_ROWS + 1), fmt)
    authorize(token, "room.export", room, actor)
    return data
