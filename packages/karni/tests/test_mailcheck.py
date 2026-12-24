"""karni.mailcheck and ``manage.py karni_mail_test``: does the project's email reach anyone.

No test talks to a mail server: a refusing server is a backend whose ``open()`` raises,
and a delivered message is Django's locmem backend.
"""

from __future__ import annotations

import io
from typing import Any

import pytest
from django.core import mail
from django.core.mail.backends.locmem import EmailBackend as LocmemBackend
from django.core.management import call_command
from django.test import override_settings

from karni.exceptions import KarniCommandError
from karni.mailcheck import probe, send_test, server

SMTP = {
    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "EMAIL_HOST": "smtp.example.com",
    "EMAIL_PORT": 587,
    "EMAIL_USE_TLS": True,
    "DEFAULT_FROM_EMAIL": "Example <noreply@example.com>",
}


class Refusing(LocmemBackend):
    """A mail server that refuses the connection, as a stopped or wrong host does."""

    def open(self) -> Any:
        raise ConnectionRefusedError(61, "Connection refused")

    def send_messages(self, messages: Any) -> int:
        self.open()
        return 0


@override_settings(**SMTP)
def test_the_server_in_words() -> None:
    assert server() == "smtp.example.com:587 (TLS)"
    with override_settings(EMAIL_USE_TLS=False, EMAIL_USE_SSL=True, EMAIL_PORT=465):
        assert server() == "smtp.example.com:465 (SSL)"
    with override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"):
        assert server() == "console backend"


@override_settings(**SMTP)
def test_a_delivered_test_says_where_it_went() -> None:
    found = send_test("owner@example.com", connection=LocmemBackend())
    assert found.ok
    assert found.line("owner@example.com") == (
        "sent to owner@example.com through smtp.example.com:587 (TLS), "
        "from Example <noreply@example.com>."
    )
    (message,) = mail.outbox
    assert message.to == ["owner@example.com"] and "karni mail test" in message.body


@override_settings(**SMTP)
def test_a_refusing_server_is_e522_with_the_reason() -> None:
    found = send_test("owner@example.com", connection=Refusing())
    assert not found.ok
    line = found.line()
    assert line.startswith("E522: not delivered (smtp.example.com:587 (TLS)):")
    assert "refused the connection" in line and "EMAIL_URL" in line
    assert not probe(connection=Refusing()).ok
    assert probe(connection=LocmemBackend()).ok


def test_a_backend_that_delivers_nothing_fails() -> None:
    with override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"):
        found = send_test("owner@example.com")
    assert not found.ok and "prints each email to the log" in found.error
    assert "nobody receives it" in found.error
    assert not send_test("not an address", connection=LocmemBackend()).ok


def test_the_command_prints_one_line_or_fails_with_e522() -> None:
    out = io.StringIO()
    with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
        with pytest.raises(KarniCommandError) as raised:
            call_command("karni_mail_test", "owner@example.com", stdout=out)
    assert raised.value.code == "E522" and "keeps each email in memory" in raised.value.message
    with pytest.raises(KarniCommandError, match="Name who receives the test"):
        call_command("karni_mail_test", stdout=out)
