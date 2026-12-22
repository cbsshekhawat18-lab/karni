"""``karni publish``: the web server's files for this release (``manage.py karni_publish_web``)."""

from __future__ import annotations

import typer

from karni_cli import project as project_mod
from karni_cli.project import CliError, require_project

#: The web servers karni_publish_web writes for (karni.deploy.web.SERVERS).
SERVERS = ("caddy", "nginx")


def publish(
    server: str = typer.Argument(..., help="The web server: caddy or nginx."),
    args: list[str] | None = typer.Argument(
        None,
        help='Passed to manage.py karni_publish_web: --root DIR, --app DIR ("" for none), '
        "--caddyfile FILE, --front PATH=DIR, --keep-days N.",
    ),
    docker: bool | None = typer.Option(None, "--docker/--no-docker"),
    service: str = typer.Option("django", "--service", envvar="KARNI_COMPOSE_SERVICE"),
) -> None:
    """Publish the web server's files: `manage.py karni_publish_web --server SERVER`.

    It writes, into --root, the security headers Django sends as a snippet for
    the web server, computed from this project's settings, and copies the built
    staff app (frontend/dist) and any other built front end (--front). So the
    files the web server serves itself get the same policy as a Django page.

    `caddy` writes karni-headers.caddy and copies the Caddyfile: the compose
    stack's release step runs it. `nginx` writes karni-headers.conf, add_header
    lines the vhost of `karni make deploy systemd-nginx` includes in each
    location it serves from disk: deploy/deploy.sh runs it for each release.

    Example: karni publish nginx --root /srv/shop/shared/web
    """
    if server not in SERVERS:
        raise CliError(
            f"Unknown web server {server!r}. Known: {', '.join(SERVERS)} "
            "(karni publish caddy, karni publish nginx).",
            code="C106",
        )
    project = require_project()
    proc = project_mod.run_manage(
        project,
        ["karni_publish_web", "--server", server, *(args or [])],
        docker=docker,
        service=service,
        capture=False,
    )
    raise typer.Exit(proc.returncode)
