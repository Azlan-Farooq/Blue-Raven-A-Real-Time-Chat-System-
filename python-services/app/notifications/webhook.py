import hashlib
import hmac
import http.client
import ipaddress
import json
import socket
import ssl
import time
from urllib.parse import urlsplit

from app.config import settings


class BlockedDestination(ValueError):
    pass


def resolve_public(url, allowed):
    try:
        parts = urlsplit(url)
        host = parts.hostname
        if (
            parts.scheme != "https"
            or host not in allowed
            or parts.username
            or parts.password
            or parts.port not in (None, 443)
            or parts.fragment
            or not host
            or any(c in url for c in "\r\n")
        ):
            raise BlockedDestination("Destination not approved")
        # Exact DNS hostname allowlist; reject all mixed public/private answers.
        addresses = {entry[4][0] for entry in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
        if not addresses or any(
            not ipaddress.ip_address(ip).is_global
            or ipaddress.ip_address(ip).is_multicast
            or ipaddress.ip_address(ip).is_reserved
            or getattr(ipaddress.ip_address(ip), "ipv4_mapped", None) is not None
            for ip in addresses
        ):
            raise BlockedDestination("Non-public address")
        return parts, sorted(addresses)[0]
    except (ValueError, UnicodeError) as exc:
        raise BlockedDestination("Destination not approved") from exc


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, ip):
        super().__init__(host, 443, timeout=4, context=ssl.create_default_context())
        self.ip = ip

    def connect(self):
        sock = socket.create_connection((self.ip, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except Exception:
            sock.close()
            raise


def signature(key, timestamp, delivery_id, body):
    return hmac.new(key.encode(), f"{timestamp}.{delivery_id}.".encode() + body, hashlib.sha256).hexdigest()


def deliver(destination, job):
    cfg = settings()
    if cfg.go_adapter == "fake":
        # Synthetic runs never reach network. Still enforce configured URL/host policy.
        parts = urlsplit(destination["url"])
        if (
            parts.scheme != "https"
            or parts.hostname not in cfg.webhook_hosts
            or parts.username
            or parts.password
            or parts.port not in (None, 443)
        ):
            raise BlockedDestination("Destination not approved")
        return "mock_sent"
    parts, ip = resolve_public(destination["url"], cfg.webhook_hosts)
    secret = cfg.webhook_secrets.get(destination["secret_ref"])
    if secret is None or len(secret.get_secret_value()) < 32:
        raise BlockedDestination("Signing secret unavailable")
    delivery_id = str(job["job_id"])
    stamp = str(int(time.time()))
    body = json.dumps(
        {
            "event": "message.created",
            "delivery_id": delivery_id,
            "room_id": job["room_id"],
            "message_id": job["message_id"],
        },
        separators=(",", ":"),
    ).encode()
    headers = {
        "Content-Type": "application/json",
        "X-BlueRaven-Timestamp": stamp,
        "X-BlueRaven-Delivery": delivery_id,
        "X-BlueRaven-Signature": signature(secret.get_secret_value(), stamp, delivery_id, body),
    }
    conn = PinnedHTTPS(parts.hostname, ip)
    try:
        conn.request("POST", (parts.path or "/") + ("?" + parts.query if parts.query else ""), body, headers)
        response = conn.getresponse()
        if len(response.read(65537)) > 65536 or not 200 <= response.status < 300:
            raise OSError("Webhook rejected")
    finally:
        conn.close()
    return "sent"
