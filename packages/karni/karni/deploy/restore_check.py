"""The restore check: the newest backup, restored into a scratch database, serves the site.

``manage.py karni_backup restore-check`` (``karni restore --check``) runs it. It
restores a backup (:mod:`karni.deploy.backup`) into a scratch database on the
same PostgreSQL server, ``<database>_restore_check``, and its media into a
temporary folder, then renders the site against them in this process, with
Django's test client:

* a project with a public site (``/sitemap.xml`` answers): every page the
  sitemap lists, and ``/``, through :func:`karni.testing.assert_pages`, the
  page test's checks (each page answers 200 with a title, a description and
  alt text, and its links reach pages that exist);
* any other project: ``/readyz`` (or ``/health/``) answers 200.

Then it drops the scratch database and the folder. So the check proves what a
restore needs: the dump restores, the code runs on it, and the pages render
with the restored rows and uploads.

Override / escape hatch: ``KARNI_RESTORE_CHECK_DATABASE_URL`` names another
scratch database (a server where the site's role may not create databases),
``--restored URL`` checks a database restored already (in the compose stack,
the backup service restores it), ``--url`` adds pages, and :func:`check_pages`
and :func:`run` are plain functions.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, urlsplit

from karni.deploy import backup
from karni.exceptions import KarniAssertionError, KarniCommandError

__all__ = ["CODE", "Checked", "check_pages", "database_url", "environ", "run", "using_database"]

#: The code a failed restore check carries: ``karni explain E525``.
CODE = "E525"
SUFFIX = "_restore_check"
_LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")


@dataclass
class Checked:
    """What the check did: the backup, the rows restored and the pages rendered."""

    backup: str = ""
    tables: int = 0
    rows: int = 0
    pages: list[str] = field(default_factory=list)
    links: int = 0

    def render(self) -> str:
        what = (
            f"{len(self.pages)} page(s) and {self.links} link(s) render"
            if self.pages
            else "the readiness probe answers 200"
        )
        restored = f"{self.tables} tables, {self.rows} rows" if self.tables else "the database"
        return f"restore check passed: {self.backup} restored ({restored}), {what}."


def database_url() -> str:
    """The database the site uses, as a URL: ``DATABASE_URL``, else built from the settings."""
    given = os.environ.get("DATABASE_URL", "").strip()
    if given:
        return given
    from django.conf import settings

    db = settings.DATABASES["default"]
    if "postgresql" not in str(db.get("ENGINE", "")):
        raise backup.BackupError(
            f"the default database is {db.get('ENGINE')}: backups need PostgreSQL."
        )
    user = quote(str(db.get("USER") or ""), safe="")
    password = quote(str(db.get("PASSWORD") or ""), safe="")
    auth = f"{user}:{password}@" if password else (f"{user}@" if user else "")
    host = str(db.get("HOST") or "")
    port = f":{db['PORT']}" if db.get("PORT") else ""
    return f"postgres://{auth}{host}{port}/{quote(str(db['NAME']), safe='')}"


def environ() -> dict[str, str]:
    """The environment for :func:`karni.deploy.backup.main`: the process's, with the
    database and the media root of the settings where it names none."""
    from django.conf import settings

    env = dict(os.environ)
    env.setdefault("DATABASE_URL", database_url())
    if "KARNI_BACKUP_MEDIA_ROOT" not in env and "MEDIA_ROOT" not in env:
        env["MEDIA_ROOT"] = str(settings.MEDIA_ROOT or "")
    return env


@contextmanager
def using_database(url: str) -> Iterator[None]:
    """The default connection points at ``url`` inside the block, and back after it."""
    import environ as django_environ
    from django.db import connections

    connection = connections["default"]
    connection.close()
    before = dict(connection.settings_dict)
    parsed = django_environ.Env.db_url_config(url)
    for key in ("NAME", "USER", "PASSWORD", "HOST", "PORT"):
        if key in parsed:
            connection.settings_dict[key] = parsed[key]
    try:
        yield
    finally:
        connection.close()
        connection.settings_dict.clear()
        connection.settings_dict.update(before)


def _host() -> str:
    from django.conf import settings

    site = str(getattr(settings, "KARNI_SITE_URL", "") or "")
    if site:
        return urlsplit(site).hostname or "testserver"
    for host in getattr(settings, "ALLOWED_HOSTS", []) or []:
        if host and host != "*" and not host.startswith("."):
            return str(host)
    return "testserver"


def check_pages(extra: Sequence[str] = ()) -> tuple[list[str], int]:
    """Render the site with the test client: the sitemap's pages through assert_pages, or
    the readiness probe. Returns the pages and the number of links checked.

    :raises KarniAssertionError: ``E618`` with one line per page problem, or ``E525`` when
        the probe does not answer 200.
    """
    from django.test import Client
    from django.test.utils import override_settings

    from karni.testing import assert_pages

    host = _host()
    hosts = [host] if host != "testserver" else []
    client = Client(HTTP_HOST=host, HTTP_X_FORWARDED_PROTO="https")
    dummy = {"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}}
    with override_settings(CACHES=dummy):
        sitemap = client.get("/sitemap.xml")
        if sitemap.status_code == 200:
            urls = ["/"]
            for loc in _LOC.findall(sitemap.content.decode("utf-8", "replace")):
                parts = urlsplit(loc)
                path = parts.path + (f"?{parts.query}" if parts.query else "")
                if path and path not in urls:
                    urls.append(path)
            urls += [url for url in extra if url not in urls]
            report = assert_pages(client, urls, hosts=hosts)
            return report.pages, len(report.links)
        for probe in ("/readyz", "/health/"):
            answer = client.get(probe)
            if answer.status_code != 404:
                break
        if answer.status_code != 200:
            raise KarniAssertionError(
                f"{probe} answered {answer.status_code} on the restored database.", code=CODE
            )
        if extra:
            report = assert_pages(client, list(extra), hosts=hosts)
            return report.pages, len(report.links)
        return [], 0


def _same_database(one: str, other: str) -> bool:
    first, second = urlsplit(one), urlsplit(other)
    return (first.hostname, first.port, first.path) == (second.hostname, second.port, second.path)


def run(
    name: str = "latest",
    *,
    config: backup.Config | None = None,
    restored: str | None = None,
    media_root: Path | None = None,
    extra: Sequence[str] = (),
    keep: bool = False,
    env: Mapping[str, str] | None = None,
) -> Checked:
    """Experimental. Restore backup ``name`` into the scratch database and check the pages
    against it.

    ``restored`` skips the restore and checks that database (with ``media_root``).

    :raises KarniCommandError: ``E525`` naming the step that failed.
    """
    from django.test.utils import override_settings

    values = dict(env if env is not None else environ())
    config = config or backup.Config.from_env(values)
    checked = Checked()
    scratch = restored or values.get("KARNI_RESTORE_CHECK_DATABASE_URL", "").strip()
    if not scratch:
        live = backup.connection(config.database_url)
        scratch = backup.with_database(config.database_url, f"{live.database}{SUFFIX}")
    # Refused before anything runs: the scratch database is dropped before the restore
    # and again at the end, so it must never be the live one.
    if restored is None and _same_database(scratch, config.database_url):
        raise KarniCommandError(
            "The restore failed: KARNI_RESTORE_CHECK_DATABASE_URL names the live database: "
            "give a scratch one.",
            code=CODE,
        )
    folder = Path(tempfile.mkdtemp(prefix="karni-restore-check-"))
    try:
        if restored is None:
            found = backup.find_backup(config, name)
            checked.backup = found.name
            media_root = folder / "media"
            backup.drop_database(config, scratch)
            backup.restore(config, found, scratch, create=True, media_root=media_root)
            counts = backup.row_counts(config, scratch)
            checked.tables, checked.rows = len(counts), sum(counts.values())
        else:
            checked.backup = urlsplit(restored).path.rsplit("/", 1)[-1]
        with using_database(scratch), override_settings(MEDIA_ROOT=str(media_root or folder)):
            checked.pages, checked.links = check_pages(extra)
    except backup.BackupError as exc:
        raise KarniCommandError(f"The restore failed: {exc}", code=CODE) from exc
    except KarniAssertionError as exc:
        raise KarniCommandError(
            f"The restored site does not pass the page checks ({checked.backup}):\n{exc.message}",
            code=CODE,
        ) from exc
    finally:
        if restored is None and not keep:
            try:
                backup.drop_database(config, scratch)
            except backup.BackupError:
                pass
        shutil.rmtree(folder, ignore_errors=True)
    return checked
