"""``manage.py karni_site_launch --domain example.org``: what the site lacks before launch.

It runs :func:`karni_site.launch.run` with the settings the launch writes
and lists each finding (SITE055 to SITE058). Nothing changes: the form email check
opens a connection to the mail server and sends nothing. ``--json`` prints the findings
for ``karni launch``, which adds the checks from outside and changes the environment file.

Override / escape hatch: ``KARNI_SITE_LAUNCH_PLACEHOLDERS`` and
``KARNI_SITE_LAUNCH_SETTINGS``, and :func:`karni_site.launch.run` for a command of your own.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser


class Command(BaseCommand):
    help = (
        "List what the public site lacks before launch at --domain: form email, robots.txt "
        "and the sitemap, placeholder text, empty details. Nothing changes."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--domain", required=True, help="The site's domain: example.org.")
        parser.add_argument("--json", action="store_true", help="Print the findings as JSON.")

    def handle(self, *args: Any, **options: Any) -> None:
        from django.apps import apps

        domain = str(options["domain"]).strip().lower().rstrip("/")
        if not apps.is_installed("karni_site"):
            raise CommandError("karni_site is not in INSTALLED_APPS: no public site to launch.")
        from karni_site.launch import run

        found = [finding.as_dict() for finding in run(domain)]
        if options["json"]:
            self.stdout.write(json.dumps({"domain": domain, "findings": found}))
            return
        for finding in found:
            self.stdout.write(f"{finding['code']} ({finding['check']}): {finding['message']}")
        self.stdout.write(
            f"karni_site_launch: {len(found)} thing(s) missing before launch at {domain}."
            if found
            else f"karni_site_launch: nothing missing for a launch at {domain}."
        )
