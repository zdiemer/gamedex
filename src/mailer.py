"""Transactional email over ZeptoMail's SMTP relay, the same relay Talaria uses.

Three messages, all of them account plumbing: confirm your address, reset your
password, confirm a changed address. There is no marketing mail and no digest,
so there is no unsubscribe header to carry.

Nothing is sent until ZEPTOMAIL_KEY and MAIL_FROM are both set. ``configured``
is what app.py checks before it opens sign-ups. An account that can't receive
its verification link, or a reset link later, is an account that can't be used
or recovered, so sign-up stays closed until mail can actually go out.

The bodies carry single-use links. They are never logged: a failed send reports
the exception class and SMTP reply code, and nothing else (see describe_error).
"""

from __future__ import annotations

import html
import logging
import os
import smtplib
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

log = logging.getLogger("gamedex.mail")

SMTP_HOST = os.environ.get("ZEPTOMAIL_HOST", "smtp.zeptomail.com")
SMTP_PORT = int(os.environ.get("ZEPTOMAIL_PORT", "587"))
# smtplib blocks forever by default; a hung relay must not hold a request thread.
SMTP_TIMEOUT = 20


def describe_error(exc: BaseException) -> str:
    """Exception class plus SMTP reply code: enough to diagnose, no message content."""
    code = getattr(exc, "smtp_code", None)
    return f"{type(exc).__name__} {code}" if code else type(exc).__name__


class MailError(RuntimeError):
    pass


class Mailer:
    def __init__(self, user: str, key: str, sender: str, sender_name: str,
                 base_url: str, product: str):
        self._user = user or "emailapikey"     # ZeptoMail's SMTP username is literal
        self._key = key
        self._sender = sender
        self._sender_name = sender_name or product
        self.base_url = (base_url or "").rstrip("/")
        self.product = product

    @classmethod
    def from_env(cls) -> "Mailer":
        product = os.environ.get("PRODUCT_NAME", "Ludaria")
        return cls(
            user=os.environ.get("ZEPTOMAIL_USER", ""),
            key=os.environ.get("ZEPTOMAIL_KEY", ""),
            sender=os.environ.get("MAIL_FROM", ""),
            sender_name=os.environ.get("MAIL_FROM_NAME", product),
            base_url=os.environ.get("PUBLIC_BASE_URL", ""),
            product=product,
        )

    @property
    def configured(self) -> bool:
        return bool(self._key and self._sender and self.base_url)

    def check_login(self) -> str | None:
        """Log in without sending; None when the relay accepts us. ZeptoMail answers
        535 here once prepaid credits run out, so this sees that outage first."""
        if not self.configured:
            return "not configured"
        try:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT) as server:
                server.starttls()
                server.login(self._user, self._key)
        except Exception as exc:
            return describe_error(exc)
        return None

    # ---- the messages -----------------------------------------------------
    def link(self, fragment: str) -> str:
        # The token rides in the URL fragment, which browsers never send to a server.
        # The SPA reads it from location.hash and POSTs it, so it never lands in an
        # access log, a proxy log, or a Referer header.
        return f"{self.base_url}/#{fragment}"

    def send_verification(self, to: str, username: str, token: str) -> None:
        url = self.link(f"verify={token}")
        self._send(
            to, f"Confirm your {self.product} account",
            [f"Hi {username},",
             f"Confirm this address to finish creating your {self.product} account:",
             url,
             "The link works once and expires in 48 hours. If you didn't sign up, "
             "ignore this email and the account will be removed after a week."],
            url, "Confirm my email")

    def send_reset(self, to: str, username: str, token: str) -> None:
        url = self.link(f"reset={token}")
        self._send(
            to, f"Reset your {self.product} password",
            [f"Hi {username},",
             "Someone asked to reset the password for this account. If it was you, "
             "choose a new one here:",
             url,
             "The link works once and expires in an hour. If it wasn't you, ignore "
             "this email; your password hasn't changed."],
            url, "Choose a new password")

    def send_email_change(self, to: str, username: str, token: str) -> None:
        url = self.link(f"email={token}")
        self._send(
            to, f"Confirm your new {self.product} email",
            [f"Hi {username},",
             f"Confirm this as the new address for your {self.product} account:",
             url,
             "The link works once and expires in 48 hours. Until you confirm it, the "
             "old address stays on the account."],
            url, "Confirm new email")

    # ---- transport --------------------------------------------------------
    def _render_html(self, paragraphs: list[str], url: str, button: str) -> str:
        body = []
        for p in paragraphs:
            if p == url:
                body.append(
                    f'<p style="margin:24px 0"><a href="{html.escape(url, quote=True)}" '
                    'style="background:#5b5bd6;color:#fff;padding:10px 18px;border-radius:8px;'
                    f'text-decoration:none;font-weight:600">{html.escape(button)}</a></p>'
                    f'<p style="font-size:12px;color:#666;word-break:break-all">{html.escape(url)}</p>')
            else:
                body.append(f'<p>{html.escape(p)}</p>')
        return ('<!doctype html><html><body style="font-family:system-ui,-apple-system,'
                'Segoe UI,sans-serif;font-size:15px;line-height:1.5;color:#222;max-width:520px;'
                f'margin:0 auto;padding:24px">{"".join(body)}'
                f'<p style="font-size:12px;color:#888;margin-top:32px">{html.escape(self.product)}'
                '</p></body></html>')

    def _send(self, to: str, subject: str, paragraphs: list[str], url: str, button: str) -> None:
        if not self.configured:
            raise MailError("mail is not configured")
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = formataddr((self._sender_name, self._sender))
        msg["To"] = to
        msg["Message-ID"] = make_msgid(domain=self._sender.rsplit("@", 1)[-1])
        msg.set_content("\n\n".join(paragraphs) + f"\n\n{self.product}\n")
        msg.add_alternative(self._render_html(paragraphs, url, button), subtype="html")
        try:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT) as server:
                server.starttls()
                server.login(self._user, self._key)
                server.send_message(msg)
        except Exception as exc:
            # Never the message: it carries a live single-use link.
            log.warning("mail: send failed (%s)", describe_error(exc))
            raise MailError(f"could not send email ({describe_error(exc)})") from exc
        log.info("mail: sent %r", subject)
