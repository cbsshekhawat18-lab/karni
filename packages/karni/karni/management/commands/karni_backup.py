"""``manage.py karni_backup``: backups and the restore check, from the project (``karni backup``).

It runs :mod:`karni.deploy.backup`'s commands (``run``, ``list``, ``check``,
``restore``, ``counts``) with the project's database and media root: the
environment's ``DATABASE_URL`` and ``MEDIA_ROOT``, else the settings'. So a
server without Docker backs up with the same code as the compose stack's
backup service, from a systemd timer or by hand.

``restore-check [NAME]`` (``karni restore --check``) restores a backup into a
scratch database and checks the site's pages against it
(:mod:`karni.deploy.restore_check`).

Override / escape hatch: every ``KARNI_BACKUP_*`` variable of
:mod:`karni.deploy.backup`, ``KARNI_RESTORE_CHECK_DATABASE_URL``, and
``restore-check``'s ``--restored URL``, ``--media-root``, ``--url`` and ``--keep``.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from karni.exceptions import KarniCommandError


class Command(BaseCommand):
    help = (
        "Back up the database and the media, list, check or restore backups (karni-backup's "
        "commands, with this project's database), or restore-check: restore into a scratch "
        "database and check the pages."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "args",
            nargs=argparse.REMAINDER,
            help="run | list | check | restore NAME ... | counts ... | restore-check [NAME]",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        from karni.deploy import backup, restore_check

        argv = [str(arg) for arg in args] or ["run"]
        if argv[0] != "restore-check":
            try:
                env = restore_check.environ()
            except backup.BackupError as exc:
                raise KarniCommandError(f"{backup.CODE} {exc}", code=backup.CODE) from exc
            status = backup.main(argv, environ=env)
            if status:
                raise KarniCommandError(
                    f"karni-backup {argv[0]} failed (the line above).",
                    code=backup.CODE,
                    returncode=status,
                )
            return
        parser = argparse.ArgumentParser(prog="karni_backup restore-check")
        parser.add_argument("name", nargs="?", default="latest")
        parser.add_argument("--restored", help="a database restored already: check it only")
        parser.add_argument("--media-root", type=Path, help="its media, with --restored")
        parser.add_argument("--url", action="append", default=[], help="another page to check")
        parser.add_argument("--keep", action="store_true", help="keep the scratch database")
        given = parser.parse_args(argv[1:])
        checked = restore_check.run(
            given.name,
            restored=given.restored,
            media_root=given.media_root,
            extra=given.url,
            keep=given.keep,
        )
        self.stdout.write(checked.render())
