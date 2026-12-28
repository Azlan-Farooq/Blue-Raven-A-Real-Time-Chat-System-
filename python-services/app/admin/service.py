from app.core.exceptions import ApiError
from app.dependencies import guard
from app.security.go_client import go
from app.security.policy import authorize


def users(token, limit, cursor):
    actor = guard(token, "system.users.read")
    result = go().users(token, limit, cursor)
    authorize(token, "system.users.read", previous=actor)
    return result


def update(token, user_id, active, key, request_id):
    actor = guard(token, "system.users.update", category="mutation")
    if actor.subject_id == user_id and not active:
        raise ApiError(409, "self_deactivation", "Cannot deactivate own account")
    # Go atomically checks admin, last-admin, idempotency, revokes and audits at mutation.
    return go().update_user(token, user_id, active, key, request_id)
