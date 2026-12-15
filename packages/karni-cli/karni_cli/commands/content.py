"""``karni content export`` and ``karni content import``: the site's copy reviewed in a document.

Each wraps a karni-site management command, run in the project's
interpreter: ``manage.py karni_site_content_export`` and
``manage.py karni_site_content_import`` (:mod:`karni_site.review`).
"""

from __future__ import annotations

import typer

from karni_cli import project as project_mod
from karni_cli.project import require_project

content_app = typer.Typer(
    help="The site's text and pictures out to a document a client edits, and back as changes.",
    no_args_is_help=True,
    add_completion=False,
)

_DOCKER = typer.Option(None, "--docker/--no-docker")
_SERVICE = typer.Option("django", "--service", envvar="KARNI_COMPOSE_SERVICE")


def _run(args: list[str], docker: bool | None, service: str) -> None:
    project = require_project()
    proc = project_mod.run_manage(
        project, args, docker=docker, service=service, capture=False, database="connect"
    )
    raise typer.Exit(proc.returncode)


@content_app.command("export")
def export(
    docx: bool = typer.Option(False, "--docx", help="A Word document (the default)."),
    md: bool = typer.Option(False, "--md", help="Markdown."),
    output: str | None = typer.Option(
        None, "--output", "-o", help="The file to write (default: content-review-DATE.docx)."
    ),
    pages: str | None = typer.Option(None, "--pages", help="Only these pages: home,about."),
    force: bool = typer.Option(False, "--force", help="Replace a file that is there."),
    docker: bool | None = _DOCKER,
    service: str = _SERVICE,
) -> None:
    """Write every editable text and picture of every page to a file a client edits.

    It wraps `manage.py karni_site_content_export`. Page by page, in the order
    the pages were first rendered, each block in the order its page shows it:
    a text as its words (bold, italic and links kept, the highlight as its
    marker), a picture as its file name and alt text. In the .docx each
    block is a locked box whose hidden tag is its key, with the key in grey
    above it, so editing the text cannot break the key. The file also
    records the text each block was given, so the import tells the
    reviewer's changes from edits made on the site since.

    Example: karni content export --docx -o review.docx
    """
    if docx and md:
        raise typer.BadParameter("pass --docx or --md, not both")
    args = ["karni_site_content_export", "--md" if md else "--docx"]
    if output:
        args += ["--output", output]
    if pages:
        args += ["--pages", pages]
    if force:
        args.append("--force")
    _run(args, docker, service)


@content_app.command("import")
def import_(
    file: str = typer.Argument(..., help="The reviewed .docx or .md file."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the changes, write nothing."),
    force: bool = typer.Option(
        False, "--force", help="Take the file's text even where the site changed since the export."
    ),
    as_user: str | None = typer.Option(
        None, "--as", help="Record this user (email, username or pk) as the author."
    ),
    as_json: bool = typer.Option(False, "--json", help="Print the plan as JSON."),
    docker: bool | None = _DOCKER,
    service: str = _SERVICE,
) -> None:
    """Read a reviewed file back: a change per block, applied without --dry-run.

    It wraps `manage.py karni_site_content_import FILE`. It prints each block
    the reviewer changed with the words that differ ([-old-]{+new+}), keys
    the site does not have (SITE041), blocks changed on the site since the
    export (SITE042, left alone unless --force) and notes for a person: a
    note in a picture's box, a comment, text outside the boxes (SITE043).
    Formatting is reduced to what a block keeps and the HTML is cleaned. A
    picture pasted into a picture's box becomes its new image. Without
    --dry-run the changes are written in one transaction, one history entry
    per block, and each page's cache is cleared.

    Example: karni content import review.docx --dry-run
    """
    args = ["karni_site_content_import", file]
    if dry_run:
        args.append("--dry-run")
    if force:
        args.append("--force")
    if as_user:
        args += ["--as", as_user]
    if as_json:
        args.append("--json")
    _run(args, docker, service)
