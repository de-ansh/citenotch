"""Sending the one-time links by email, through any SMTP service.

    CLAIMCHECK_SMTP_HOST=smtp.example.com  CLAIMCHECK_SMTP_PORT=587 (STARTTLS) or 465 (TLS)
    CLAIMCHECK_SMTP_USER=...  CLAIMCHECK_SMTP_PASSWORD=...  CLAIMCHECK_MAIL_FROM=claimcheck <no-reply@example.com>
"""

from __future__ import annotations

import smtplib
import ssl
import sys
import threading
from email.message import EmailMessage


class Mailer:
    def __init__(self, host: str, port: int, user: str, password: str, sender: str):
        self.host, self.port, self.user, self.password, self.sender = host, port, user, password, sender

    @classmethod
    def from_env(cls, env: dict) -> "Mailer | None":
        if not env.get("CLAIMCHECK_SMTP_HOST"):
            return None
        missing = [k for k in ("CLAIMCHECK_SMTP_USER", "CLAIMCHECK_SMTP_PASSWORD", "CLAIMCHECK_MAIL_FROM") if not env.get(k)]
        if missing:
            raise ValueError(f"email is half configured: set {', '.join(missing)}")
        return cls(env["CLAIMCHECK_SMTP_HOST"], int(env.get("CLAIMCHECK_SMTP_PORT", "587")), env["CLAIMCHECK_SMTP_USER"],
                   env["CLAIMCHECK_SMTP_PASSWORD"], env["CLAIMCHECK_MAIL_FROM"])

    def send(self, to: str, subject: str, body: str) -> None:
        """In the background: the page answers at once, and the time taken says nothing about whether the account exists."""
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        threading.Thread(target=self._deliver, args=(msg,), daemon=True).start()

    def _deliver(self, msg: EmailMessage) -> None:
        tls = ssl.create_default_context()
        try:
            if self.port == 465:
                smtp = smtplib.SMTP_SSL(self.host, self.port, context=tls, timeout=20)
            else:
                smtp = smtplib.SMTP(self.host, self.port, timeout=20)
                smtp.starttls(context=tls)
            with smtp:
                smtp.login(self.user, self.password)
                smtp.send_message(msg)
        except (OSError, smtplib.SMTPException) as e:
            print(f"email not sent: {type(e).__name__}", file=sys.stderr)  # no address in the logs
