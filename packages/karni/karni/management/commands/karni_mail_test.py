"""``manage.py karni_mail_test <address>``: send one test email (``karni mail test``).

It sends through the project's own mail settings (``EMAIL_URL``) and prints
one line: where the message went, or why it was not delivered
(``karni.E522``, exit 1). ``--probe`` opens and closes the connection to
the mail server and sends nothing. See :mod:`karni.mailcheck`.

Override / escape hatch: :func:`karni.mailcheck.send_test` and
:func:`karni.mailcheck.probe` are the importable forms.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from karni.exceptions import KarniCommandError
from karni.mailcheck import CODE, probe, send_test


class Command(BaseCommand):
    help = "Send one test email through the project's mail settings, or only connect (--probe)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("address", nargs="?", default="", help="Who receives the test.")
        parser.add_argument(
            "--from", dest="sender", default=None, help="The sender (default DEFAULT_FROM_EMAIL)."
        )
        parser.add_argument(
            "--probe",
            action="store_true",
            help="Only open and close the connection to the mail server: nothing is sent.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        address = str(options.get("address") or "").strip()
        if options.get("probe"):
            found = probe()
        elif not address:
            raise KarniCommandError(
                "Name who receives the test: karni mail test you@example.com (or --probe).",
                code=CODE,
            )
        else:
            found = send_test(address, from_email=options.get("sender"))
        if not found.ok:
            raise KarniCommandError(found.line(address).removeprefix(f"{CODE}: "), code=CODE)
        self.stdout.write(found.line(address))
