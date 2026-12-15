"""Experimental. Whether the project's email reaches anyone: ``karni mail test`` and ``karni launch``.

:func:`send_test` sends one short message through the project's own mail
settings (``EMAIL_URL``) and says what happened in one line: the server it
went through and the sender, or why it was not delivered (``karni.E522``).
A backend that delivers nothing (the console, locmem, dummy and file
backends) is a failure too, since nobody would receive the message.
:func:`probe` opens and closes the connection without sending anything, for
a check that must not write to a real person.

Override / escape hatch: pass ``connection=`` (any Django email backend
instance) to either function, which is how tests replace the network, or
``from_email=`` for another sender than ``DEFAULT_FROM_EMAIL``.
"""

from __future__ import annotations

import socket
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parseaddr
from smtplib import SMTPException
from typing import Any, Final

from django.conf import settings
from django.core.mail import EmailMessage, get_connection

__all__ = ["CODE", "Delivery", "probe", "send_test", "server"]

CODE: Final = "E522"
#: Seconds to wait for the mail server, unless EMAIL_TIMEOUT says otherwise.
TIMEOUT: Final = 15
_SMTP = "django.core.mail.backends.smtp.EmailBackend"


@dataclass(frozen=True)
class Delivery:
    """What a test send or a probe found: ``ok``, the server, the sender and any error."""

    ok: bool
    server: str
    sender: str
    error: str = ""

    def line(self, to: str = "") -> str:
        """One line for a person: ``sent to ... through ... from ...`` or ``E522: ...``."""
        if self.ok:
            target = f"sent to {to}" if to else "the mail server answered"
            return f"{target} through {self.server}, from {self.sender}."
        return f"{CODE}: not delivered ({self.server}): {self.error}"


def server() -> str:
    """The mail server in words: ``smtp.example.com:587 (TLS)``, or the backend's name."""
    backend = str(getattr(settings, "EMAIL_BACKEND", "") or "")
    if backend != _SMTP:
        return backend.rsplit(".", 2)[-2] + " backend" if "." in backend else backend or "none"
    host = getattr(settings, "EMAIL_HOST", "localhost") or "localhost"
    port = getattr(settings, "EMAIL_PORT", 25)
    security = (
        " (TLS)"
        if getattr(settings, "EMAIL_USE_TLS", False)
        else " (SSL)"
        if getattr(settings, "EMAIL_USE_SSL", False)
        else ""
    )
    return f"{host}:{port}{security}"


def _unsent() -> str | None:
    from karni.security.checks import UNSENT_BACKENDS

    backend = str(getattr(settings, "EMAIL_BACKEND", "") or "")
    if backend in UNSENT_BACKENDS:
        return (
            f"EMAIL_BACKEND {UNSENT_BACKENDS[backend]}, so nobody receives it. Set EMAIL_URL "
            "to the mail server."
        )
    return None


def _sender(from_email: str | None) -> str:
    return str(from_email or getattr(settings, "DEFAULT_FROM_EMAIL", "") or "")


def _timeout() -> float:
    configured = getattr(settings, "EMAIL_TIMEOUT", None)
    return float(configured) if configured else float(TIMEOUT)


def _why(exc: BaseException) -> str:
    text = " ".join(str(exc).split()) or type(exc).__name__
    if isinstance(exc, ConnectionRefusedError):
        return f"the server refused the connection ({text}). Is EMAIL_URL set to the right host?"
    if isinstance(exc, socket.timeout | TimeoutError):
        return f"the server did not answer in {_timeout():g} seconds ({text})."
    if isinstance(exc, socket.gaierror):
        return f"the server's name does not resolve ({text})."
    return f"{type(exc).__name__}: {text}"


def _connection(connection: Any) -> Any:
    if connection is not None:
        return connection
    if str(getattr(settings, "EMAIL_BACKEND", "") or "") == _SMTP:
        return get_connection(timeout=_timeout())
    return get_connection()


_FAILURES: Final = (SMTPException, OSError, ssl.SSLError, ValueError)


def send_test(to: str, *, from_email: str | None = None, connection: Any = None) -> Delivery:
    """Send one test message to ``to`` and report what happened. Never raises for delivery."""
    sender = _sender(from_email)
    where = server()
    if not parseaddr(to)[1] or "@" not in to:
        return Delivery(False, where, sender, f"{to!r} is not an email address.")
    unsent = _unsent() if connection is None else None
    if unsent:
        return Delivery(False, where, sender, unsent)
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    message = EmailMessage(
        subject="Test email from the website",
        body=(
            f"This message was sent by `karni mail test` at {now} to check that the "
            "website's email reaches you. Nothing needs to be done.\n"
        ),
        from_email=sender or None,
        to=[to],
        connection=_connection(connection),
    )
    try:
        sent = message.send(fail_silently=False)
    except _FAILURES as exc:
        return Delivery(False, where, sender, _why(exc))
    if not sent:
        return Delivery(False, where, sender, "the backend reported that nothing was sent.")
    return Delivery(True, where, sender)


def probe(*, connection: Any = None) -> Delivery:
    """Open and close the connection to the mail server, sending nothing."""
    sender = _sender(None)
    where = server()
    unsent = _unsent() if connection is None else None
    if unsent:
        return Delivery(False, where, sender, unsent)
    backend = _connection(connection)
    try:
        backend.open()
    except _FAILURES as exc:
        return Delivery(False, where, sender, _why(exc))
    finally:
        try:
            backend.close()
        except _FAILURES:
            pass
    return Delivery(True, where, sender)
