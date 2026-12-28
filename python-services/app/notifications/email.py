import smtplib
import ssl
from email.message import EmailMessage

from app.config import settings


def deliver(address, delivery_id):
    cfg = settings()
    if cfg.smtp_mode == "disabled":
        return "not_configured"
    if cfg.smtp_mode == "mock":
        return "mock_sent"
    if not address or any(c in address for c in "\r\n,;") or "@" not in address:
        raise ValueError("Invalid verified delivery address")
    msg = EmailMessage()
    msg["From"] = cfg.smtp_from
    msg["To"] = address
    msg["Subject"] = "BlueRaven notification"
    msg["Message-ID"] = f"<{delivery_id}@blueraven.invalid>"
    msg.set_content("You have a new message. Open BlueRaven to view it.")
    with smtplib.SMTP_SSL(
        cfg.smtp_host, cfg.smtp_port, timeout=4, context=ssl.create_default_context()
    ) as smtp:
        if cfg.smtp_user:
            smtp.login(cfg.smtp_user, cfg.smtp_password.get_secret_value())
        smtp.send_message(msg, to_addrs=[address])
    return "sent"
