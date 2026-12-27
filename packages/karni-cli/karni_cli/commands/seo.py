"""``karni seo seed`` — a "Page titles and descriptions" row for every page that has none."""

from __future__ import annotations

import typer

from karni_cli import project as project_mod
from karni_cli.project import require_project

seo_app = typer.Typer(
    help="Search-engine titles and descriptions of a public site (karni-site).",
    no_args_is_help=True,
)


@seo_app.command("seed")
def seed(
    dry_run: bool = typer.Option(
        False, "--dry-run", help="List the rows it would write and write nothing."
    ),
    docker: bool | None = typer.Option(None, "--docker/--no-docker"),
    service: str = typer.Option("django", "--service", envvar="KARNI_COMPOSE_SERVICE"),
) -> None:
    """Write a "Page titles and descriptions" row for every page that has none.

    The row comes from the title and description the page's template gives, so a
    client can change them in the admin. A page that has a row is never changed
    and a second run writes nothing. Like `karni seed` it writes unless you pass
    --dry-run. It wraps `manage.py karni_site_seo_seed` and needs karni-site.
    """
    project = require_project()
    args = ["karni_site_seo_seed", *(["--dry-run"] if dry_run else [])]
    proc = project_mod.run_manage(
        project, args, docker=docker, service=service, capture=False, database="connect"
    )
    raise typer.Exit(proc.returncode)
