from app.security.policy import authorize
from app.security.rate_limiter import limit


def guard(token, action, room_id=None, category="read"):
    decision = authorize(token, action, room_id)
    limit(decision.subject_id, category)
    return decision
