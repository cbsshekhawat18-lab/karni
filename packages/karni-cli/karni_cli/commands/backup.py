"""``karni backup`` and ``karni restore``: backups from the project (``manage.py karni_backup``)."""

from __future__ import annotations

import typer

from karni_cli import project as project_mod
from karni_cli.project import require_project


def backup(
    args: list[str] | None = typer.Argument(
        None,
        help="run (the default), list, check, restore NAME ..., counts ...: passed to "
        "manage.py karni_backup.",
    ),
    docker: bool | None = typer.Option(None, "--docker/--no-docker"),
    service: str = typer.Option("django", "--service", envvar="KARNI_COMPOSE_SERVICE"),
) -> None:
    """Back up the database and the uploads. It wraps `manage.py karni_backup [ARGS]`.

    A backup is a folder named by its UTC time in KARNI_BACKUP_DIR: the database
    (pg_dump), the media files and a manifest. The newest KARNI_BACKUP_KEEP are
    kept, there and off the server: in KARNI_BACKUP_S3_BUCKET, and with rsync in
    KARNI_BACKUP_RSYNC_TARGET (user@host:/folder/). It reads the database and the
    media root from the project's settings. `list` shows the backups, `check`
    whether the last one failed. On a server without Docker, the systemd timer of
    `karni make deploy systemd-nginx` runs it every night. In the compose stack
    the backup service runs the same code.

    Example: karni backup, then karni restore --check
    """
    project = require_project()
    proc = project_mod.run_manage(
        project,
        ["karni_backup", *(args or ["run"])],
        docker=docker,
        service=service,
        capture=False,
        database="connect",
    )
    raise typer.Exit(proc.returncode)


def restore(
    args: list[str] | None = typer.Argument(
        None,
        help="The backup (latest by default), then options passed to manage.py karni_backup "
        "restore, or with --check to restore-check: --restored URL, --media-root DIR, "
        "--url PATH, --keep.",
    ),
    check: bool = typer.Option(
        False,
        "--check",
        help="Restore into a scratch database, check the pages against it, then drop it.",
    ),
    docker: bool | None = typer.Option(None, "--docker/--no-docker"),
    service: str = typer.Option("django", "--service", envvar="KARNI_COMPOSE_SERVICE"),
) -> None:
    """Restore a backup. It wraps `manage.py karni_backup restore [ARGS]`.

    --check proves a backup can be restored, without touching the site: it
    restores the newest backup (or the one named) into a scratch database,
    <database>_restore_check, and its uploads into a temporary folder, then
    renders the site against them as the page test does: every page the
    sitemap lists answers 200 with a title, a description and alt text, and
    its links work (a project without a public site: /readyz answers 200).
    Then it drops the scratch database. A failure is E525.

    Without --check it restores over a database: name it with --database-url,
    or pass --clean to restore over the live one (stop what writes to it
    first). docs/deploy.md#11-restore has the procedure.

    Example: karni restore --check
    """
    project = require_project()
    rest = list(args or [])
    command = (
        ["karni_backup", "restore-check", *rest] if check else ["karni_backup", "restore", *rest]
    )
    proc = project_mod.run_manage(
        project, command, docker=docker, service=service, capture=False, database="connect"
    )
    raise typer.Exit(proc.returncode)
