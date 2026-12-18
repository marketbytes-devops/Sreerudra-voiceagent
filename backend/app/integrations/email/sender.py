"""Hospital email sender DNS verification records helper (SPF, DKIM, DMARC) and SMTP dispatch."""

from email.message import EmailMessage
import os
import smtplib
from typing import Any


def get_dns_records_for_domain(domain: str, selector: str = "sr1") -> list[dict[str, str]]:
    clean = domain.strip().lower()
    return [
        {"type": "TXT", "host": clean, "value": "v=spf1 include:_spf.sreerudra.in ~all"},
        {"type": "CNAME", "host": f"{selector}._domainkey.{clean}", "value": f"{selector}.dkim.sreerudra.in"},
        {"type": "TXT", "host": f"_dmarc.{clean}", "value": "v=DMARC1; p=quarantine; rua=mailto:dmarc@sreerudra.in"},
    ]


def send_email(
    *,
    to_email: str,
    subject: str,
    body_text: str,
    from_email: str | None = None,
    smtp_host: str | None = None,
    smtp_port: int | None = None,
    smtp_user: str | None = None,
    smtp_password: str | None = None,
) -> dict[str, Any]:
    """Send transactional email via SMTP when configured, else return simulated local log metadata."""
    host = (smtp_host if smtp_host is not None else os.getenv("SMTP_HOST", "")).strip()
    port = int(smtp_port if smtp_port is not None else (os.getenv("SMTP_PORT", "587") or 587))
    user = (smtp_user if smtp_user is not None else os.getenv("SMTP_USER", "")).strip()
    password = (smtp_password if smtp_password is not None else os.getenv("SMTP_PASSWORD", "")).strip()
    sender = (from_email if from_email is not None else os.getenv("SMTP_FROM", "noreply@sreerudra.in")).strip()

    if not host:
        return {"sent": True, "mode": "simulated", "to": to_email, "from": sender, "subject": subject}

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body_text)

    with smtplib.SMTP(host, port, timeout=15) as server:
        if port in {587, 2587}:
            server.starttls()
        if user and password:
            server.login(user, password)
        server.send_message(msg)
    return {"sent": True, "mode": "smtp", "to": to_email, "from": sender, "subject": subject}
