"""``manage.py karni_publish_web``: the web server's files, from this release, into a directory.

The release step of ``docker-compose.prod.yml`` runs it after ``migrate`` and
``collectstatic``. It writes the Caddyfile, the security-headers snippet and
the built staff app into ``--root`` (``/data/web``, on the volume Caddy reads),
as :mod:`karni.deploy.web` describes. ``--server nginx`` writes the nginx
snippet (``karni-headers.conf``) instead, and no Caddyfile: the systemd-nginx
deploy runs it for each release (``karni publish nginx`` from the project).

Override / escape hatch: ``--server``, ``--root``, ``--app`` (``""`` skips the staff app),
``--caddyfile`` (``""`` skips it), ``--front PATH=DIR`` (repeatable: another
built front end, published at ``<root>/PATH/``, such as a game at
``play/sky-dash=game/sky-dash/dist``) and ``--keep-days``. Relative paths are
read from the directory the command runs in (the project, ``/app`` in the image).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from karni.deploy.web import SERVERS, describe, front_path, publish
from karni.exceptions import KarniCommandError, KarniValueError


class Command(BaseCommand):
    help = (
        "Publish the Caddyfile, the security headers, the built staff app and any other "
        "built front end (--front) for the web server (--server caddy or nginx)."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--server",
            choices=SERVERS,
            default="caddy",
            help="the web server the headers snippet is for (caddy; nginx writes no Caddyfile)",
        )
        parser.add_argument("--root", default="/data/web", help="where to write (/data/web)")
        parser.add_argument(
            "--app", default="frontend/dist", help="the built staff app (frontend/dist)"
        )
        parser.add_argument("--caddyfile", default="Caddyfile", help="the Caddyfile (Caddyfile)")
        parser.add_argument(
            "--front",
            action="append",
            default=[],
            metavar="PATH=DIR",
            help="another built front end, published at <root>/PATH/ (repeatable)",
        )
        parser.add_argument(
            "--keep-days",
            type=float,
            default=7.0,
            help="days an earlier build's files stay for open browsers (7)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        fronts: list[tuple[str, Path]] = []
        for given in options["front"]:
            path, sep, folder = str(given).partition("=")
            if not sep or not folder:
                raise KarniCommandError(
                    f"--front {given!r}: give PATH=DIR, such as play/x=x/dist", code="E511"
                )
            try:
                fronts.append((front_path(path), Path(folder)))
            except KarniValueError as exc:
                raise KarniCommandError(exc.message, code=exc.code) from exc
        try:
            result = publish(
                Path(options["root"]),
                app=Path(options["app"]) if options["app"] else None,
                caddyfile=Path(options["caddyfile"]) if options["caddyfile"] else None,
                keep_days=float(options["keep_days"]),
                fronts=fronts,
                server=str(options["server"]),
            )
        except KarniValueError as exc:
            raise KarniCommandError(exc.message, code=exc.code) from exc
        self.stdout.write("published:\n" + describe(result.written))
        if result.skipped:
            self.stdout.write("skipped:\n" + describe(result.skipped))
