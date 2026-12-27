"""``manage.py karni_site_content_export`` (``karni content export``): the site's text for review.

Writes every block a page shows (texts and pictures, orphans left out) page by
page to a ``.docx`` a client edits in a word processor (``--docx``, the
default) or to Markdown (``--md``). Each block keeps its key in the file
where an edit cannot reach it (:mod:`karni_site.review.docx`), with a record
of the text it was given, so ``karni_site_content_import`` tells the
reviewer's changes from the site's. ``--pages home,about`` exports some
pages only. It never overwrites a file without ``--force``.

Override / escape hatch: :func:`karni_site.review.content.export_document`
and :func:`karni_site.review.docx.write_docx` are the importable form.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from karni.exceptions import KarniCommandError

CODE = "SITE040"


class Command(BaseCommand):
    help = (
        "Write the text and pictures of every page to a .docx (or Markdown) file a client edits, "
        "each block with its key. Read it back with karni_site_content_import."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        kind = parser.add_mutually_exclusive_group()
        kind.add_argument("--docx", action="store_true", help="A Word document (the default).")
        kind.add_argument("--md", action="store_true", help="Markdown.")
        parser.add_argument("-o", "--output", help="The file to write.")
        parser.add_argument("--pages", help="Only these pages, by name: home,about.")
        parser.add_argument("--force", action="store_true", help="Replace a file that is there.")

    def handle(self, *args: Any, **options: Any) -> None:
        from karni_site.review import export_document, write_docx, write_markdown

        markdown = bool(options["md"])
        suffix = ".md" if markdown else ".docx"
        output = Path(options["output"] or f"content-review-{date.today().isoformat()}{suffix}")
        if output.exists() and not options["force"]:
            raise KarniCommandError(
                f"{CODE}: {output} is there already, and it may be a reviewed copy. Pass --force "
                "to replace it, or -o to write another file.",
                code=CODE,
            )
        pages = [p.strip() for p in (options["pages"] or "").split(",") if p.strip()] or None
        document = export_document(pages)
        blocks = document.blocks()
        if not blocks:
            raise KarniCommandError(
                f"{CODE}: the site has no blocks{' on those pages' if pages else ''} to export. "
                "A page stores its blocks on its first render: run "
                "`python manage.py karni_site_seed`, then export again.",
                code=CODE,
            )
        if markdown:
            output.write_text(write_markdown(document), encoding="utf-8")
        else:
            output.write_bytes(write_docx(document))
        pictures = sum(1 for block in blocks if block.kind == "image")
        self.stdout.write(
            f"content export: {len(blocks)} block(s) of {len(document.pages)} page(s) "
            f"({len(blocks) - pictures} texts, {pictures} pictures) -> {output}. After the review: "
            f"karni content import {output} --dry-run"
        )
