"""``manage.py karni_site_content_import FILE`` (``karni content import``): a reviewed file back.

Reads a file ``karni_site_content_export`` wrote, after a client edited it,
and prints a change per block (the words that differ, ``[-old-]{+new+}``),
what the file has that the site does not, and what is for a person (a note
beside a picture, a comment, text outside the boxes). ``--dry-run`` stops
there. Without it the changes are applied in one transaction, one history
entry per block, attributed to ``--as USER``, and each page's cached blocks
are cleared. A block changed on the site since the export is left alone
(``SITE042``) unless ``--force``. ``--json`` prints the plan as JSON.

Override / escape hatch: :func:`karni_site.review.read_file`,
:func:`~karni_site.review.content.plan_import` and
:func:`~karni_site.review.content.apply_import` are the importable form.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from karni.exceptions import KarniCommandError

CODE = "SITE040"


class Command(BaseCommand):
    help = (
        "Read a reviewed .docx or Markdown file back: a change per block. --dry-run prints them, "
        "without it they are applied (audited, one history entry per block)."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("file", help="The reviewed file (.docx or .md).")
        parser.add_argument("--dry-run", action="store_true", help="Print the changes only.")
        parser.add_argument(
            "--force",
            action="store_true",
            help="Take the file's text even where the site changed after the export.",
        )
        parser.add_argument(
            "--as",
            dest="as_user",
            metavar="USER",
            help="Record this user (email, username or pk) as the author of the changes.",
        )
        parser.add_argument("--json", action="store_true", help="Print the plan as JSON.")

    def handle(self, *args: Any, **options: Any) -> None:
        from karni.transfer.loading import find_user

        from karni_site.models import Block
        from karni_site.review import ReviewFileError, apply_import, plan_import, read_file
        from karni_site.review.content import render_plan

        path = Path(options["file"])
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise KarniCommandError(f"{CODE}: {path} cannot be read ({exc}).", code=CODE) from exc
        known = set(Block.objects.values_list("key", flat=True))
        try:
            read = read_file(path.name, data, known)
        except ReviewFileError as exc:
            raise KarniCommandError(
                f"{CODE}: {path} is not a review file Karni can read: {exc}. Export one with "
                "`karni content export`.",
                code=CODE,
            ) from exc
        actor = find_user(options["as_user"]) if options["as_user"] else None
        plan = plan_import(read, str(path), force=options["force"])
        applied = 0 if options["dry_run"] else apply_import(plan, actor=actor)
        if options["json"]:
            found = plan.to_dict()
            found.update(dry_run=bool(options["dry_run"]), applied=applied)
            self.stdout.write(json.dumps(found, indent=2, ensure_ascii=False))
            return
        self.stdout.write(render_plan(plan, dry_run=bool(options["dry_run"]), applied=applied))
