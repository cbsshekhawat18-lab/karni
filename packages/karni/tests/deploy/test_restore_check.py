"""The restore check (``karni restore --check``): a backup restored into a scratch database
serves the site's pages.

The page check runs on any database: it renders the pages /sitemap.xml lists with
assert_pages, or asks /readyz. The round trip (a real backup of the test database,
restored into ``<name>_restore_check`` and rendered against, then dropped) runs where
the suite runs on PostgreSQL with the client tools, as CI's PostgreSQL job does.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.http import HttpRequest, HttpResponse
from django.test import override_settings
from django.urls import include, path

from karni.deploy import backup, restore_check
from karni.exceptions import KarniAssertionError, KarniCommandError

PAGE = (
    "<!doctype html><html><head><title>{title}</title>"
    '<meta name="description" content="A page of the invented site."></head>'
    '<body><a href="/about/">About</a> <img src="/media/{image}" alt="">{body}</body></html>'
)


PERSON = "restored-person@example.org"


def _person() -> None:
    """The row the backup is made with: the home page answers only while it is there."""
    model = get_user_model()
    model.objects.create(**{model.USERNAME_FIELD: PERSON})


def home(request: HttpRequest) -> HttpResponse:
    """Answers only when the restored database holds the person the backup was made with."""
    model = get_user_model()
    model.objects.get(**{model.USERNAME_FIELD: PERSON})
    return HttpResponse(PAGE.format(title="Home", image="team.jpg", body="Welcome"))


def about(request: HttpRequest) -> HttpResponse:
    return HttpResponse(PAGE.format(title="About", image="team.jpg", body=""))


def untitled(request: HttpRequest) -> HttpResponse:
    return HttpResponse("<html><body>no title</body></html>")


def media(request: HttpRequest, name: str) -> HttpResponse:
    from django.conf import settings

    found = Path(settings.MEDIA_ROOT) / name
    return HttpResponse(found.read_bytes()) if found.is_file() else HttpResponse(status=404)


def sitemap(request: HttpRequest) -> HttpResponse:
    locs = "".join(
        f"<url><loc>https://{request.get_host()}{page}</loc></url>"
        for page in getattr(request, "pages", ["/", "/about/"])
    )
    return HttpResponse(
        f'<?xml version="1.0"?><urlset>{locs}</urlset>', content_type="application/xml"
    )


urlpatterns = [
    path("", home),
    path("about/", about),
    path("untitled/", untitled),
    path("media/<path:name>", media),
    path("sitemap.xml", sitemap),
    path("", include("karni.health.probe_urls")),
]


def not_ready() -> tuple[bool, str]:
    """A readiness check that fails, as a restored database without its tables would."""
    return False, "the restored database is not ready"


class WithoutSitemap:
    urlpatterns = [path("", include("karni.health.probe_urls"))]


SITE = {"ROOT_URLCONF": __name__, "ALLOWED_HOSTS": ["shop.example.org"]}


# the page check, on the test database


@pytest.mark.django_db
@override_settings(**SITE)
def test_the_pages_the_sitemap_lists_are_rendered_with_the_page_checks(tmp_path: Path) -> None:
    _person()
    (tmp_path / "team.jpg").write_bytes(b"jpeg")
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        pages, links = restore_check.check_pages()
    assert pages == ["/", "/about/"]
    assert links >= 1


@pytest.mark.django_db
@override_settings(**SITE)
def test_a_page_that_fails_the_checks_fails_the_restore_check(tmp_path: Path) -> None:
    _person()
    (tmp_path / "team.jpg").write_bytes(b"jpeg")
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        with pytest.raises(KarniAssertionError) as caught:
            restore_check.check_pages(["/untitled/"])
    assert "/untitled/" in caught.value.message and "title" in caught.value.message


@pytest.mark.django_db
@override_settings(**SITE)
def test_a_missing_row_fails_the_page_it_renders(tmp_path: Path) -> None:
    """Without the restored person, the home page does not answer 200."""
    (tmp_path / "team.jpg").write_bytes(b"jpeg")
    with override_settings(MEDIA_ROOT=str(tmp_path)), pytest.raises(Exception):  # noqa: B017
        restore_check.check_pages()


@pytest.mark.django_db
@override_settings(
    ROOT_URLCONF=WithoutSitemap,
    ALLOWED_HOSTS=["shop.example.org"],
    KARNI_READYZ_CHECKS=["karni.health.checks.check_database"],
)
def test_a_project_without_a_sitemap_asks_the_readiness_probe() -> None:
    assert restore_check.check_pages() == ([], 0)


@pytest.mark.django_db
@override_settings(
    ROOT_URLCONF=WithoutSitemap,
    ALLOWED_HOSTS=["shop.example.org"],
    KARNI_READYZ_CHECKS=[f"{__name__}.not_ready"],
)
def test_a_readiness_probe_that_fails_fails_the_restore_check() -> None:
    with pytest.raises(KarniAssertionError) as caught:
        restore_check.check_pages()
    assert caught.value.code == restore_check.CODE and "/readyz" in caught.value.message


def test_the_database_url_comes_from_the_environment_or_the_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://shop:pw@127.0.0.1:5432/shop")
    assert restore_check.database_url() == "postgres://shop:pw@127.0.0.1:5432/shop"
    monkeypatch.delenv("DATABASE_URL")
    postgres = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": "shop",
            "USER": "shop",
            "PASSWORD": "p@ss word",
            "HOST": "127.0.0.1",
            "PORT": 5432,
        }
    }
    with override_settings(DATABASES=postgres):
        url = restore_check.database_url()
    assert url == "postgres://shop:p%40ss%20word@127.0.0.1:5432/shop"
    assert backup.connection(url).env == {"PGPASSWORD": "p@ss word"}
    sqlite = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": "x"}}
    with override_settings(DATABASES=sqlite), pytest.raises(backup.BackupError, match="PostgreSQL"):
        restore_check.database_url()


def test_the_command_runs_karni_backup_with_the_project_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://shop@127.0.0.1/shop")
    monkeypatch.setenv("KARNI_BACKUP_DIR", str(tmp_path))
    out = io.StringIO()
    call_command("karni_backup", "list", stdout=out)
    with pytest.raises(KarniCommandError) as caught:
        call_command("karni_backup", "restore", "latest", "--clean")
    assert caught.value.code == backup.CODE


def test_a_restore_check_refuses_the_live_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = {
        "DATABASE_URL": "postgres://shop@127.0.0.1:5432/shop",
        "KARNI_BACKUP_DIR": str(tmp_path),
        "KARNI_RESTORE_CHECK_DATABASE_URL": "postgres://other@127.0.0.1:5432/shop",
    }
    with pytest.raises(KarniCommandError) as caught:
        restore_check.run(env=env)
    assert caught.value.code == restore_check.CODE
    assert "live database" in caught.value.message


def test_a_refused_live_database_is_never_dropped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The scratch database is dropped before the restore and again at the end: a scratch
    # URL that names the live database must stop the check before either drop.
    calls: list[str] = []

    def record(name: str) -> object:
        def step(*args: object, **kwargs: object) -> None:
            calls.append(name)

        return step

    for name in ("drop_database", "find_backup", "restore", "row_counts"):
        monkeypatch.setattr(backup, name, record(name))
    env = {
        "DATABASE_URL": "postgres://shop@db.invalid:5432/shop",
        "KARNI_BACKUP_DIR": str(tmp_path),
        "KARNI_RESTORE_CHECK_DATABASE_URL": "postgres://other:pw@db.invalid:5432/shop",
    }
    with pytest.raises(KarniCommandError, match="live database"):
        restore_check.run(env=env)
    assert calls == []


def test_the_postgres_tools_get_no_input(monkeypatch: pytest.MonkeyPatch) -> None:
    # A tool that asks for a password must fail at once, not wait on the caller's input.
    seen: dict[str, object] = {}

    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.update(kwargs)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(backup.subprocess, "run", fake_run)
    config = backup.Config.from_env({"DATABASE_URL": "postgres://shop@db.invalid/shop"})
    conn = backup.connection("postgres://shop@db.invalid/shop")
    backup._postgres(config, conn, ["psql", "--version"], "psql")
    assert seen["stdin"] is subprocess.DEVNULL


# the round trip, on PostgreSQL


def _postgres_ready() -> str | None:
    if connection.vendor != "postgresql":
        return None
    names = ("pg_dump", "pg_restore", "psql", "createdb", "dropdb")
    if not all(shutil.which(name) for name in names):
        return None
    url = os.environ.get("DATABASE_URL", "")
    return backup.with_database(url, str(connection.settings_dict["NAME"])) if url else None


def _exists(config: backup.Config, url: str) -> bool:
    maintenance = backup.connection(backup.with_database(url, "postgres"))
    name = backup.connection(url).database
    found = subprocess.run(
        [
            "psql",
            "--no-psqlrc",
            "-Atc",
            f"select 1 from pg_database where datname = '{name}'",
            maintenance.url,
        ],
        env={**os.environ, **maintenance.env},
        capture_output=True,
        text=True,
        check=True,
    )
    return found.stdout.strip() == "1"


@pytest.mark.django_db(transaction=True)
@override_settings(**SITE)
def test_the_newest_backup_restores_and_serves_the_pages(tmp_path: Path) -> None:
    live = _postgres_ready()
    if live is None:
        pytest.skip("needs the suite on PostgreSQL with its client tools on PATH")
    _person()
    media = tmp_path / "media"
    media.mkdir()
    (media / "team.jpg").write_bytes(b"jpeg")
    env = {
        "DATABASE_URL": live,
        "KARNI_BACKUP_DIR": str(tmp_path / "backups"),
        "KARNI_BACKUP_MEDIA_ROOT": str(media),
    }
    config = backup.Config.from_env(env)
    made = backup.run_backup(config)
    # The live rows change after the backup: the check sees the backup's, not these.
    get_user_model().objects.filter(**{get_user_model().USERNAME_FIELD: PERSON}).delete()
    checked = restore_check.run(env=env)
    assert checked.backup == made.name
    assert checked.pages == ["/", "/about/"]
    assert checked.tables > 0 and checked.rows >= 1
    assert "restore check passed" in checked.render()
    scratch = backup.with_database(live, f"{backup.connection(live).database}_restore_check")
    assert not _exists(config, scratch), "the scratch database is dropped"
    assert connection.settings_dict["NAME"] == backup.connection(live).database
    with pytest.raises(KarniCommandError) as caught:
        restore_check.run(env=env, extra=["/untitled/"])
    assert caught.value.code == "E525" and "/untitled/" in caught.value.message
    assert not _exists(config, scratch)
