"""Gmail/SMTP sender (STARTTLS on 587 or SSL on 465). Use a Google *App Password*, not your login password."""
import asyncio
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid


class EmailError(Exception):
    def __init__(self, message: str, permanent: bool = False):
        super().__init__(message)
        self.permanent = permanent


def _send_sync(host: str, port: int, user: str, password: str, sender: str, to: str, subject: str, plain: str, html: str) -> None:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender or user, to
    msg["Date"], msg["Message-ID"] = formatdate(localtime=True), make_msgid(domain="stockpulse.local")
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=20, context=ctx) as s:
            s.login(user, password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as s:
            s.starttls(context=ctx)
            s.login(user, password)
            s.send_message(msg)


async def send_email(*, host: str, port: int, user: str, password: str, sender: str, to: str,
                     subject: str, plain: str, html: str) -> None:
    if not (user and password and to):
        raise EmailError("SMTP username, app password and recipient must be configured", permanent=True)
    try:
        await asyncio.to_thread(_send_sync, host, port, user, password, sender, to, subject, plain, html)
    except smtplib.SMTPAuthenticationError:
        raise EmailError("SMTP authentication failed - Gmail needs an App Password (2-Step Verification required)", permanent=True) from None
    except smtplib.SMTPRecipientsRefused:
        raise EmailError("recipient address refused", permanent=True) from None
    except (smtplib.SMTPException, OSError) as exc:
        raise EmailError(f"{type(exc).__name__}: {exc}"[:200]) from None
