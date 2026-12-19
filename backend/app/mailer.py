# Sends the 6-digit verification code.
#
# If SMTP_HOST is set (see .env.example) the code is emailed. If it isn't, nothing is sent and
# the code is printed in the backend terminal instead, so you can sign up while developing
# without setting up an email account.

import logging
import os
import smtplib
from email.message import EmailMessage

log = logging.getLogger("uvicorn.error")


def sendverification(to: str, code: str) -> None:
    host = os.getenv("SMTP_HOST")
    if not host:
        log.warning("SMTP_HOST is not set, so no email was sent. Verification code for %s: %s", to, code)
        return
    message = EmailMessage()
    message["Subject"] = f"Your BruinPlay code: {code}"
    message["From"] = os.getenv("MAIL_FROM") or os.getenv("SMTP_USER") or "noreply@localhost"
    message["To"] = to
    message.set_content(
        f"Your BruinPlay verification code is {code}.\n"
        "It expires in 15 minutes.\n\n"
        "If you didn't sign up, you can ignore this email."
    )
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as server:
        server.starttls()
        user = os.getenv("SMTP_USER")
        if user:
            server.login(user, os.getenv("SMTP_PASSWORD", ""))
        server.send_message(message)


def sendresetcode(to: str, code: str) -> None:
    host = os.getenv("SMTP_HOST")
    if not host:
        log.warning("SMTP_HOST is not set, so no email was sent. Password reset code for %s: %s", to, code)
        return
    message = EmailMessage()
    message["Subject"] = f"Reset your BruinPlay password: {code}"
    message["From"] = os.getenv("MAIL_FROM") or os.getenv("SMTP_USER") or "noreply@localhost"
    message["To"] = to
    message.set_content(
        f"Your BruinPlay password reset code is {code}.\n"
        "It expires in 15 minutes.\n\n"
        "If you didn't ask to reset your password, you can ignore this email. Your password hasn't changed."
    )
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as server:
        server.starttls()
        user = os.getenv("SMTP_USER")
        if user:
            server.login(user, os.getenv("SMTP_PASSWORD", ""))
        server.send_message(message)
