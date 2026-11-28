from datetime import datetime, timezone
from email.message import EmailMessage
import os
import smtplib
import threading

_RECENT_NOTIFICATIONS: list[dict] = []


def _send_smtp_email(recipient_email: str, title: str, message: str) -> None:
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = (
        os.getenv("SMTP_PASS")
        or os.getenv("SMTP_APP_PASSWORD")
        or ""
    ).replace(" ", "").strip()
    smtp_from = (
        os.getenv("SMTP_FROM")
        or os.getenv("MAIL_DEFAULT_SENDER")
        or smtp_user
    ).strip()

    if not (smtp_host and recipient_email and smtp_from):
        return

    try:
        msg = EmailMessage()
        msg["Subject"] = f"[Sistemi Shkollor] {title}"
        msg["From"] = smtp_from
        msg["To"] = recipient_email
        msg.set_content(message)

        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            if smtp_user and smtp_pass:
                server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        print(f"[EMAIL OK] Njoftimi u dërgua te {recipient_email}")
    except Exception as exc:
        print(f"[EMAIL ERROR] Dështoi dërgimi te {recipient_email}: {exc}")


def record_notification(
    event_type: str,
    title: str,
    message: str,
    target_roles: list[str] | None = None,
    recipient_email: str | None = None,
) -> dict:
    item = {
        "id": len(_RECENT_NOTIFICATIONS) + 1,
        "event_type": event_type,
        "title": title,
        "message": message,
        "target_roles": target_roles or ["admin", "teacher", "student", "parent"],
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }
    _RECENT_NOTIFICATIONS.insert(0, item)
    del _RECENT_NOTIFICATIONS[50:]

    if recipient_email:
        threading.Thread(
            target=_send_smtp_email,
            args=(recipient_email.strip(), title, message),
            daemon=True,
        ).start()

    return item


def get_notifications_for_role(role: str) -> list[dict]:
    if role == "admin":
        return list(_RECENT_NOTIFICATIONS[:25])
    return [n for n in _RECENT_NOTIFICATIONS if role in n.get("target_roles", [])][:20]