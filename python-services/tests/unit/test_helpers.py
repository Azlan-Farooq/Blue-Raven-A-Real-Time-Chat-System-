import json
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.core.exceptions import ApiError
from app.core.pagination import decode, encode, window
from app.history.exporter import encode_export, safe_cell
from app.notifications.dispatcher import delay
from app.notifications.push import PushAdapter
from app.notifications.webhook import BlockedDestination, resolve_public, signature


def test_cursor_integrity():
    token = encode("owner-A", [123])
    assert decode(token, "owner-A") == [123]
    with pytest.raises(ApiError):
        decode(token, "owner-B")
    with pytest.raises(ApiError):
        decode(("A" if token[0] != "A" else "B") + token[1:], "owner-A")


def test_window():
    end = datetime.now(UTC)
    assert window(None, end, True)[0] == end - timedelta(days=90)
    with pytest.raises(ApiError):
        window(end, end, True)
    with pytest.raises(ApiError):
        window(end - timedelta(days=91), end, True)


@pytest.mark.parametrize("cell", ["=SUM(1,2)", " +foo", "-1", "@cmd", "\tfoo", "\n=1"])
def test_csv_injection(cell):
    assert safe_cell(cell).startswith("'")


def test_json_export_preserves_content():
    rows = [
        {"id": 1, "room_id": 42, "sender_id": 1, "content": '=formula,\n"', "timestamp": datetime.now(UTC)}
    ]
    assert json.loads(encode_export(rows, "json"))[0]["content"] == rows[0]["content"]
    assert b"'=formula" in encode_export(rows, "csv")


def test_export_row_and_byte_budget(monkeypatch):
    from app.history import exporter

    row = {"id": 1, "room_id": 42, "sender_id": 1, "content": "large", "timestamp": datetime.now(UTC)}
    monkeypatch.setattr(exporter, "MAX_ROWS", 1)
    with pytest.raises(ApiError):
        encode_export([row, row], "json")
    monkeypatch.setattr(exporter, "MAX_BYTES", 10)
    with pytest.raises(ApiError):
        encode_export([row], "json")


def test_push_and_backoff():
    assert PushAdapter().deliver(1, 2) == "not_configured"
    assert 10 <= delay(1) <= 15
    assert delay(100) <= 305


def test_production_rejects_fake():
    with pytest.raises(ValidationError):
        Settings(environment="production", go_adapter="fake")
    with pytest.raises(ValidationError):
        Settings(go_adapter="fake", smtp_mode="tls")


def test_webhook_private_dns(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **kw: [(None, None, None, None, ("127.0.0.1", 443))])
    with pytest.raises(BlockedDestination):
        resolve_public("https://sink.example/hook", ["sink.example"])
    with pytest.raises(BlockedDestination):
        resolve_public("https://unapproved.example/hook", ["sink.example"])
    assert signature("secret", "1", "a", b"{}") != signature("secret", "1", "b", b"{}")
