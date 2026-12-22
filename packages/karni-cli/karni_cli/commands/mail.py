"""``karni mail test <address>``: does the project's email reach anyone (``manage.py karni_mail_test``)."""

from __future__ import annotations

import typer

from karni_cli import project as project_mod
from karni_cli.project import require_project

mail_app = typer.Typer(
    help="Check the project's email. It wraps `manage.py karni_mail_test`.",
    no_args_is_help=True,
)


@mail_app.command("test")
def mail_test(
    address: str = typer.Argument("", help="Who receives the test email."),
    sender: str | None = typer.Option(
        None, "--from", help="The sender (default DEFAULT_FROM_EMAIL)."
    ),
    probe: bool = typer.Option(
        False, "--probe", help="Only connect to the mail server: nothing is sent."
    ),
    docker: bool | None = typer.Option(None, "--docker/--no-docker"),
    service: str = typer.Option("django", "--service", envvar="KARNI_COMPOSE_SERVICE"),
) -> None:
    """Send one test email through EMAIL_URL and say where it went, or why not (E522).

    Run it with the production environment to check a server before launch:
    `DJANGO_ENV=prod karni mail test you@example.com`. It wraps
    `manage.py karni_mail_test ADDRESS`.
    """
    project = require_project()
    args = ["karni_mail_test", *([address] if address else [])]
    args += [*(["--from", sender] if sender else []), *(["--probe"] if probe else [])]
    proc = project_mod.run_manage(project, args, docker=docker, service=service, capture=False)
    raise typer.Exit(proc.returncode)
