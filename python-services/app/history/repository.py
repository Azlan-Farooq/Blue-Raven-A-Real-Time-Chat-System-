from sqlalchemy import text

from app.core.exceptions import ApiError

COLS = "message_id AS id, room_id, sender_id, content, created_at AS timestamp"


def freshness(conn):
    return conn.execute(text("SELECT as_of FROM projection_state WHERE singleton")).scalar_one()


def messages(conn, room, start, end, q, position, limit):
    conditions = ["room_id=:room"]
    params = {"room": room, "limit": limit}
    if start:
        conditions.append("created_at>=:start")
        params["start"] = start
    if end:
        conditions.append("created_at<:end")
        params["end"] = end
    if position:
        conditions.append("(created_at,message_id)<(:ts,:mid)")
        params.update(ts=position[0], mid=position[1])
    if q is not None:
        params["q"] = q
        query = "websearch_to_tsquery('simple',:q)"
        valid = conn.execute(
            text(f"SELECT numnode({query})>0 AND querytree({query}) NOT IN ('T','')"), {"q": q}
        ).scalar_one()
        if not valid:
            raise ApiError(422, "invalid_search", "Search must contain indexable positive terms")
        conditions.append(f"search_vector @@ {query}")
    sql = (
        f"SELECT {COLS} FROM message_read WHERE "
        + " AND ".join(conditions)
        + " ORDER BY created_at DESC,message_id DESC LIMIT :limit"
    )
    return conn.execute(text(sql), params).mappings()
