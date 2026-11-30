"""Sends the report emails through Gmail with an app password (same method as fihma-outbound)."""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage


def send(subject: str, html: str, text: str, to: list[str], images: dict[str, bytes] | None = None) -> None:
    user = os.environ.get("GMAIL_USER") or "maxfihma@gmail.com"
    password = (os.environ.get("GMAIL_APP_PASSWORD") or "").replace(" ", "")
    if not password:
        raise RuntimeError("GMAIL_APP_PASSWORD secret is missing.")
    msg = build(subject, html, text, user, to, images)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)


def build(subject: str, html: str, text: str, sender: str, to: list[str],
          images: dict[str, bytes] | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = f"Fihma Advisory SEO <{sender}>"
    msg["To"] = ", ".join(to)
    msg["Subject"] = subject
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    html_part = msg.get_payload()[1]
    for cid, data in (images or {}).items():
        html_part.add_related(data, maintype="image", subtype="png", cid=f"<{cid}>")
    return msg


def preview_or_send(subject: str, html: str, text: str, to: list[str], images: dict[str, bytes] | None = None) -> None:
    """DRY_RUN=true writes the email to out/ instead of sending (for testing the workflow)."""
    if os.environ.get("DRY_RUN", "").lower() == "true":
        os.makedirs("out", exist_ok=True)
        slug = "".join(ch if ch.isalnum() else "-" for ch in subject.lower())[:60]
        with open(f"out/{slug}.html", "w") as f:
            f.write(html)
        for cid, data in (images or {}).items():
            with open(f"out/{cid}.png", "wb") as f:
                f.write(data)
        print(f"DRY RUN: wrote out/{slug}.html (would send to {', '.join(to)})")
        print(text)
        return
    send(subject, html, text, to, images)
    print(f"Sent '{subject}' to {', '.join(to)}")
