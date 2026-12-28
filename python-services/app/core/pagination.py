import base64
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta

from app.config import settings
from app.core.exceptions import ApiError


def utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ApiError(422, "invalid_timestamp", "Use a timestamp with timezone")
    return value.astimezone(UTC)


def window(start, end, bounded=False):
    if end is None and bounded:
        end = datetime.now(UTC)
    if start is None and bounded:
        start = end - timedelta(days=90)
    start = utc(start) if start else None
    end = utc(end) if end else None
    if start and end and (start >= end or (bounded and end - start > timedelta(days=90))):
        raise ApiError(
            422, "invalid_window", "Date window must be increasing and at most 90 days for bounded queries"
        )
    return start, end


def encode(scope, position):
    raw = json.dumps(
        {"s": scope, "p": position, "expires": int(time.time()) + 900}, separators=(",", ":"), sort_keys=True
    ).encode()
    sig = hmac.digest(settings().cursor_secret.get_secret_value().encode(), raw, "sha256")
    return base64.urlsafe_b64encode(raw + sig).decode().rstrip("=")


def decode(token, scope):
    try:
        if len(token) > 4096:
            raise ValueError()
        blob = base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True)
        raw, sig = blob[:-32], blob[-32:]
        expected = hmac.digest(settings().cursor_secret.get_secret_value().encode(), raw, "sha256")
        if not hmac.compare_digest(sig, expected):
            raise ValueError()
        value = json.loads(raw)
        if value["s"] != scope or value["expires"] <= time.time():
            raise ValueError()
        return value["p"]
    except (ValueError, TypeError, KeyError, IndexError, UnicodeError) as exc:
        raise ApiError(
            422, "invalid_cursor", "Cursor is invalid, expired or belongs to another query"
        ) from exc


def fingerprint(*values):
    return hashlib.sha256(json.dumps(values, default=str, separators=(",", ":")).encode()).hexdigest()
