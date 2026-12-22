"""``karni make deploy systemd-nginx``: one Linux server without Docker.

The files are checked as text, and ``deploy/deploy.sh`` is run for real against a
folder that stands in for the server: its root, systemd's and nginx's folders are
temporary, and ``nginx``, ``systemctl``, ``curl``, ``date`` and ``python3`` are small
stand-ins on ``PATH`` that log what they were asked. So the deploy, its idempotence,
the vhost that ``nginx -t`` refuses, the health check, pruning and the rollback are
exercised without a server. ``shellcheck`` checks the script where it is installed.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from karni_cli.generators import systemd_nginx
from karni_cli.main import app

from .conftest import TEMPLATE

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash on PATH")

SCRIPT = systemd_nginx.SCRIPT


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One site project for the module (`karni new` takes a while), copied by each test."""
    where = tmp_path_factory.mktemp("made")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
        result = CliRunner().invoke(
            app,
            [
                "new",
                "Clinic Hours",
                "--kind",
                "site",
                "--no-staff-app",
                "--no-git",
                "-o",
                str(where),
            ],
        )
    assert result.exit_code == 0, result.output
    return where / "clinic_hours"


@pytest.fixture
def project(made: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "clinic_hours"
    shutil.copytree(made, root, symlinks=True)
    monkeypatch.chdir(root)
    return root


def make(*args: str) -> Result:
    return CliRunner().invoke(app, ["make", "deploy", "systemd-nginx", *args])


def said(result: Result) -> str:
    """What a run printed, with the error a refused run raised (C1xx)."""
    return f"{result.output}{result.exception or ''}"


# the files


def test_it_writes_the_deploy_folder(project: Path) -> None:
    result = make("--domain", "clinic.example.com")
    assert result.exit_code == 0, result.output
    folder = project / "deploy"
    names = {path.name for path in folder.iterdir()}
    assert names == {
        "deploy.sh",
        "web.service",
        "worker.service",
        "beat.service",
        "backup.service",
        "backup.timer",
        "nginx.conf",
        "nginx-locations.conf",
        "karni-acme.conf",
        "env.example",
        "README.md",
    }
    script = folder / "deploy.sh"
    assert script.stat().st_mode & stat.S_IXUSR, "deploy.sh is executable"
    text = script.read_text()
    assert 'APP="${DEPLOY_APP:-clinic_hours}"' in text
    assert 'DOMAIN="${DEPLOY_DOMAIN:-clinic.example.com}"' in text
    assert 'ROOT="${DEPLOY_ROOT:-/srv/clinic_hours}"' in text
    assert 'UNITS="${DEPLOY_UNITS:-web worker beat}"' in text
    assert '  manage "$rel" karni_site_seed\n' in text, "a site renders its pages once"
    assert "/etc/letsencrypt/live/clinic.example.com/fullchain.pem" in text
    for path in folder.iterdir():
        assert "{{" not in path.read_text(), f"{path.name} keeps a generator token"
    web = (folder / "web.service").read_text()
    assert "EnvironmentFile=@ROOT@/shared/.env" in web
    assert "--bind unix:/run/@APP@/gunicorn.sock" in web
    assert "ReadWritePaths=@ROOT@/shared/media" in web
    vhost = (folder / "nginx.conf").read_text()
    assert "server unix:/run/@APP@/gunicorn.sock" in vhost
    assert "include @NGINX_DIR@/snippets/@APP@-locations.conf;" in vhost
    assert vhost.count("{") == vhost.count("}")
    locations = (folder / "nginx-locations.conf").read_text()
    assert "alias @ROOT@/shared/static/;" in locations
    assert locations.count("{") == locations.count("}")
    assert 'CERTS="${DEPLOY_CERTS:-certbot}"' in text
    env = (folder / "env.example").read_text()
    for line in (
        "DJANGO_ENV=prod",
        "ALLOWED_HOSTS=clinic.example.com",
        "CSRF_TRUSTED_ORIGINS=https://clinic.example.com",
        "SECRET_KEY=",
        "KARNI_ADMIN_PATH=",
        "MEDIA_ROOT=/srv/clinic_hours/shared/media",
        "STATIC_ROOT=/srv/clinic_hours/shared/static",
        "REDIS_URL=redis://127.0.0.1:6379/0",
    ):
        assert f"\n{line}\n" in env, line
    assert "\nKARNI_SITE_URL=https://clinic.example.com\n" in env, "a site's address"
    assert "\n# KARNI_SITE_ALLOW_INDEXING=False\n" in env
    assert "\nKARNI_STATIC_STORAGE=manifest\n" in env, "a site's static names carry a hash"
    assert "map $uri $@APP_ID@_static_cache {" in vhost
    assert "add_header Cache-Control $@APP_ID@_static_cache;" in locations
    readme = (folder / "README.md").read_text()
    assert "sudo deploy/deploy.sh --rollback" in readme
    assert "karni deploy vps root@203.0.113.10" in readme


def test_no_celery_writes_the_web_unit_only(project: Path) -> None:
    result = make("--no-celery", "--root", "/opt/clinic/", "--user", "clinic", "--keep", "3")
    assert result.exit_code == 0, result.output
    folder = project / "deploy"
    assert not (folder / "worker.service").exists()
    assert not (folder / "beat.service").exists()
    text = (folder / "deploy.sh").read_text()
    assert 'UNITS="${DEPLOY_UNITS:-web}"' in text
    assert 'ROOT="${DEPLOY_ROOT:-/opt/clinic}"' in text
    assert 'RUN_AS="${DEPLOY_RUN_AS:-clinic}"' in text
    assert 'KEEP="${DEPLOY_KEEP:-3}"' in text
    env = (folder / "env.example").read_text()
    assert (
        "KARNI_HEALTH_CHECKS=karni.health.checks.check_database,karni.health.checks.check_cache"
        in env
    )


def test_single_process_runs_one_gunicorn_worker_without_redis(project: Path) -> None:
    assert make().exit_code == 0
    result = make("--single-process", "--force")
    assert result.exit_code == 0, result.output
    assert "worker.service and deploy/beat.service are not used any more" in result.output
    folder = project / "deploy"
    assert 'UNITS="${DEPLOY_UNITS:-web}"' in (folder / "deploy.sh").read_text()
    web = (folder / "web.service").read_text()
    assert "gunicorn config.wsgi:application" in web
    assert "--workers 1 --worker-class gthread --threads 4" in web
    assert "Environment=WEB_CONCURRENCY=1" in web
    env = (folder / "env.example").read_text()
    assert "\nKARNI_SINGLE_PROCESS=True\nWEB_CONCURRENCY=1\n" in env
    assert "REDIS_URL" not in env and "KARNI_HEALTH_CHECKS" not in env
    readme = (folder / "README.md").read_text()
    assert "redis-server" not in readme and "no Redis" in readme


def test_a_dry_run_writes_nothing(project: Path) -> None:
    result = make("--dry-run")
    assert result.exit_code == 0, result.output
    assert "would create deploy/deploy.sh" in result.output
    assert not (project / "deploy").exists()


def test_it_refuses_to_overwrite_without_force(project: Path) -> None:
    assert make().exit_code == 0
    (project / "deploy" / "nginx.conf").write_text("# mine\n")
    again = make()
    assert again.exit_code != 0
    assert "C101" in said(again)
    assert (project / "deploy" / "nginx.conf").read_text() == "# mine\n"
    assert make("--force").exit_code == 0
    assert "upstream" in (project / "deploy" / "nginx.conf").read_text()


@pytest.mark.parametrize(
    ("args", "named"),
    [
        (["--user", "Bad User"], "--user"),
        (["--root", "relative/path"], "--root"),
        (["--root", "/"], "--root"),
        (["--cert", "/etc/ssl/a cert.pem"], "--cert"),
        (["--keep", "1"], "--keep"),
        (["--no-redis"], "--no-redis"),
        (["--app-path", "/staff/"], "--app-path"),
    ],
)
def test_it_refuses_values_that_do_not_fit(project: Path, args: list[str], named: str) -> None:
    result = make(*args)
    assert result.exit_code != 0
    assert "C106" in said(result)
    assert named in said(result)
    assert not (project / "deploy").exists()


def test_compose_refuses_the_server_flags(project: Path) -> None:
    result = CliRunner().invoke(app, ["make", "deploy", "compose", "--root", "/srv/x"])
    assert result.exit_code != 0
    assert "C106" in said(result)
    assert "systemd-nginx" in said(result)
    single = CliRunner().invoke(app, ["make", "deploy", "compose", "--single-process"])
    assert single.exit_code != 0 and "--single-process" in said(single)


# the script, against a stand-in server


@dataclass
class Server:
    project: Path
    root: Path
    systemd: Path
    nginx: Path
    log: Path
    env: dict[str, str]

    def run(self, *args: str, **extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(self.project / SCRIPT), *args],
            cwd=self.project,
            env={**self.env, **extra},
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def clear(self) -> None:
        self.log.write_text("")

    def current(self) -> str:
        return os.readlink(self.root / "current").rsplit("/", 1)[-1]

    def releases(self) -> list[str]:
        return sorted(path.name for path in (self.root / "releases").iterdir())


_FAKES = {
    "nginx": """#!/bin/sh
echo "nginx $*" >> "$FAKE_LOG"
if [ "$1" = "-t" ] && [ -n "${FAKE_NGINX_FAIL_ON:-}" ]; then
  if cat "$DEPLOY_NGINX_DIR"/sites-enabled/* 2>/dev/null | grep -q "$FAKE_NGINX_FAIL_ON"; then
    echo "nginx: [emerg] unknown directive" >&2
    exit 1
  fi
fi
exit 0
""",
    "systemctl": """#!/bin/sh
echo "systemctl $*" >> "$FAKE_LOG"
""",
    "journalctl": """#!/bin/sh
echo "journalctl $*" >> "$FAKE_LOG"
""",
    # psql: never a real server. The SQL deploy.sh sends goes to the log.
    "psql": """#!/bin/sh
echo "psql $*" >> "$FAKE_LOG"
sed 's/^/sql /' >> "$FAKE_LOG"
""",
    "curl": """#!/bin/sh
echo "curl $*" >> "$FAKE_LOG"
printf '%s' "${FAKE_HTTP_CODE:-200}"
""",
    # Each call one second later than the last, so releases never share an id.
    "date": """#!/bin/sh
n=$(cat "$FAKE_CLOCK" 2>/dev/null || echo 0)
n=$((n + 1))
echo "$n" > "$FAKE_CLOCK"
printf '202611190900%02d\\n' "$n"
""",
    # python3: a venv is a folder holding this script, pip and manage.py are logged, and
    # anything else (the copy, the atomic switch) is the real interpreter.
    "python": """#!/bin/sh
if [ "$1" = "-m" ] && [ "$2" = "venv" ]; then mkdir -p "$3/bin"; cp "$0" "$3/bin/python"; exit 0; fi
if [ "$1" = "-m" ] && [ "$2" = "pip" ]; then echo "pip $*" >> "$FAKE_LOG"; exit 0; fi
if [ "$1" = "manage.py" ]; then
  echo "manage $2 in $(basename "$(pwd)")" >> "$FAKE_LOG"
  [ "$2" = karni_publish_web ] && echo "publish $*" >> "$FAKE_LOG"
  [ "$2" = karni_backup ] && echo "backup $* to $KARNI_BACKUP_DIR" >> "$FAKE_LOG"
  [ "$2" = "${FAKE_MANAGE_FAIL:-}" ] && exit 1
  exit 0
fi
exec "$REAL_PYTHON" "$@"
""",
}


@pytest.fixture
def server(project: Path, tmp_path: Path) -> Server:
    assert make("--domain", "clinic.example.com").exit_code == 0
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, text in _FAKES.items():
        path = bin_dir / name
        path.write_text(text)
        path.chmod(0o755)
    place = tmp_path / "server"
    (place / "certs").mkdir(parents=True)
    (place / "certs" / "fullchain.pem").write_text("certificate\n")
    (place / "certs" / "privkey.pem").write_text("key\n")
    log = place / "calls.log"
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '/usr/bin:/bin')}",
        "HOME": str(tmp_path),
        "FAKE_LOG": str(log),
        "FAKE_CLOCK": str(place / "clock"),
        "REAL_PYTHON": sys.executable,
        "DEPLOY_ROOT": str(place / "srv"),
        "DEPLOY_SYSTEMD_DIR": str(place / "systemd"),
        "DEPLOY_NGINX_DIR": str(place / "nginx"),
        "DEPLOY_CERT": str(place / "certs" / "fullchain.pem"),
        "DEPLOY_CERT_KEY": str(place / "certs" / "privkey.pem"),
        "DEPLOY_CERTS": "manual",
        # The stand-in psql above takes the SQL: deploy.sh runs as this user, not root.
        "DEPLOY_CREATE_DATABASE": "yes",
        "DEPLOY_SITES": str(place / "karni-sites"),
        "DEPLOY_PYTHON": str(bin_dir / "python"),
        "DEPLOY_HEALTH_TRIES": "2",
    }
    return Server(project, place / "srv", place / "systemd", place / "nginx", log, env)


def first_deploy(server: Server) -> None:
    """The first run writes the .env with new secrets, and with no value left empty, deploys."""
    deployed = server.run()
    assert deployed.returncode == 0, deployed.stderr + deployed.stdout
    assert "with a new SECRET_KEY, admin path and database password" in deployed.stdout


def _env(server: Server) -> dict[str, str]:
    lines = (server.root / "shared" / ".env").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def test_the_first_deploy_writes_new_secrets_and_creates_the_database(server: Server) -> None:
    first_deploy(server)
    env = _env(server)
    assert len(env["SECRET_KEY"]) >= 50
    assert re.fullmatch(r"staff-[0-9a-f]{8}/", env["KARNI_ADMIN_PATH"])
    password = re.fullmatch(
        r"postgres://clinic_hours:([0-9a-f]{48})@127\.0\.0\.1:5432/clinic_hours",
        env["DATABASE_URL"],
    )
    assert password is not None
    assert env["REDIS_URL"] == "redis://127.0.0.1:6379/0", "the first site's Redis database"
    assert (server.root / "shared" / ".env").stat().st_mode & 0o077 == 0
    sql = [call.removeprefix("sql ") for call in server.calls() if call.startswith("sql ")]
    assert "CREATE ROLE %I LOGIN CREATEDB PASSWORD %L', 'clinic_hours'" in sql[0]
    assert f"'{password.group(1)}'" in sql[0] and sql[0].endswith("\\gexec")
    assert "CREATE DATABASE %I OWNER %I', 'clinic_hours', 'clinic_hours'" in sql[1]
    assert not any(password.group(1) in call for call in server.calls() if call.startswith("psql "))
    sites = (server.root.parent / "karni-sites").read_text()
    assert sites == f"clinic_hours {server.root} - - 0\n"
    again = server.run()
    assert again.returncode == 0 and _env(server) == env, "the .env is written once"


def test_without_root_the_database_is_left_alone_unless_asked(server: Server) -> None:
    """A run as another user than root never reaches that user's own PostgreSQL."""
    result = server.run(DEPLOY_CREATE_DATABASE="auto")
    assert result.returncode == 0, result.stderr
    assert "not root: the role and database DATABASE_URL names are left to you" in result.stdout
    assert not any(call.startswith(("psql ", "sql ")) for call in server.calls())


def test_a_value_left_empty_stops_the_first_deploy(server: Server) -> None:
    example = server.project / "deploy" / "env.example"
    example.write_text(example.read_text() + "EMAIL_HOST=\n")
    first = server.run()
    assert first.returncode == 1
    assert "Fill in the values still empty there (EMAIL_HOST)" in first.stderr
    assert _env(server)["SECRET_KEY"], "the secrets are written all the same"
    assert not (server.root / "current").exists()


def test_a_deploy_installs_the_release_the_units_and_the_vhost(server: Server) -> None:
    first_deploy(server)
    release = server.current()
    folder = server.root / "releases" / release
    assert (folder / "manage.py").is_file()
    assert os.readlink(folder / ".env") == str(server.root / "shared" / ".env")
    assert (folder / ".built").is_file() and (folder / ".live").is_file()
    for skipped in (".env.example", ".env.prod.example", "data"):
        assert not (folder / skipped).exists(), skipped
    assert _env(server)["SECRET_KEY"]
    for unit in ("web", "worker", "beat"):
        text = (server.systemd / f"clinic_hours-{unit}.service").read_text()
        assert "@" not in text.replace("$MAINPID", ""), unit
        assert f"WorkingDirectory={server.root}/current" in text
    vhost = server.nginx / "sites-available" / "clinic_hours.conf"
    assert "@" not in vhost.read_text()
    assert "map $uri $clinic_hours_static_cache {" in vhost.read_text()
    snippet = server.nginx / "snippets" / "clinic_hours-locations.conf"
    assert f"include {snippet};" in vhost.read_text()
    assert "@" not in snippet.read_text()
    assert str(server.root / "shared" / "static") in snippet.read_text()
    assert not re.search(r"^#[<>] ", vhost.read_text(), re.MULTILINE), "the part lines go"
    assert "listen 8441" not in vhost.read_text()
    assert "server_name 203" not in vhost.read_text(), "no address given: the domain only"
    enabled = server.nginx / "sites-enabled" / "clinic_hours.conf"
    assert enabled.is_symlink() and os.readlink(enabled) == str(vhost)
    calls = server.calls()
    managed = [call for call in calls if call.startswith("manage ")]
    assert managed == [
        f"manage karni_check in {release}",
        f"manage migrate in {release}",
        f"manage collectstatic in {release}",
        f"manage karni_site_seed in {release}",
        f"manage karni_publish_web in {release}",
    ]
    published = [call for call in calls if call.startswith("publish ")]
    expected = f"publish manage.py karni_publish_web --server nginx --root {server.root}/shared/web"
    assert published == [f"{expected} --app "], "nginx's headers, and no staff app to publish"
    assert "systemctl daemon-reload" in calls
    assert "systemctl restart clinic_hours-web.service" in calls
    assert any("--unix-socket /run/clinic_hours/gunicorn.sock" in call for call in calls)
    # nginx is tested before anything changes and again before its reload.
    tests = [i for i, call in enumerate(calls) if call == "nginx -t"]
    reload = calls.index("systemctl reload nginx")
    assert len(tests) >= 2 and tests[-1] < reload


def test_running_it_again_changes_only_the_release(server: Server) -> None:
    first_deploy(server)
    before = server.current()
    server.clear()
    again = server.run()
    assert again.returncode == 0, again.stderr
    assert server.current() != before
    calls = server.calls()
    assert "systemctl daemon-reload" not in calls, "the units did not change"
    assert "systemctl reload nginx" not in calls, "the vhost did not change"
    assert "nginx: the vhost is unchanged" in again.stdout


def test_it_keeps_the_newest_releases(server: Server) -> None:
    first_deploy(server)
    for _ in range(3):
        assert server.run(DEPLOY_KEEP="2").returncode == 0
    assert len(server.releases()) == 2
    assert server.current() == server.releases()[-1]


def test_rollback_switches_back_and_runs_no_migration(server: Server) -> None:
    first_deploy(server)
    older = server.current()
    assert server.run().returncode == 0
    newer = server.current()
    server.clear()
    back = server.run("--rollback")
    assert back.returncode == 0, back.stderr
    assert server.current() == older
    managed = [call for call in server.calls() if call.startswith("manage ")]
    assert managed == [
        f"manage collectstatic in {older}",
        f"manage karni_publish_web in {older}",
    ], "no migration, and the release's own headers for nginx"
    assert "systemctl restart clinic_hours-web.service" in server.calls()
    listed = server.run("--list").stdout
    assert f"* {older} (current)" in listed
    assert f"  {newer}" in listed
    forward = server.run("--rollback", newer)
    assert forward.returncode == 0, forward.stderr
    assert server.current() == newer
    missing = server.run("--rollback", "20990101000000")
    assert missing.returncode == 1
    assert "no release 20990101000000" in missing.stderr


def test_a_vhost_nginx_refuses_puts_the_previous_one_back(server: Server) -> None:
    first_deploy(server)
    vhost = server.nginx / "sites-available" / "clinic_hours.conf"
    working = vhost.read_text()
    source = server.project / "deploy" / "nginx.conf"
    source.write_text(source.read_text() + "broken_directive on;\n")
    server.clear()
    result = server.run(FAKE_NGINX_FAIL_ON="broken_directive")
    assert result.returncode == 1
    assert "the previous vhost is back in place" in result.stderr
    assert "nginx -t passes again" in result.stderr
    assert vhost.read_text() == working
    assert (server.nginx / "sites-enabled" / "clinic_hours.conf").is_symlink()
    assert "systemctl reload nginx" not in server.calls()


def test_a_first_vhost_nginx_refuses_is_unhooked(server: Server) -> None:
    source = server.project / "deploy" / "nginx.conf"
    source.write_text(source.read_text() + "broken_directive on;\n")
    result = server.run(FAKE_NGINX_FAIL_ON="broken_directive")
    assert result.returncode == 1
    assert "the vhost is unhooked" in result.stderr
    assert not (server.nginx / "sites-enabled" / "clinic_hours.conf").exists()
    assert "systemctl reload nginx" not in server.calls()


def test_a_broken_nginx_stops_the_deploy_before_anything_changes(server: Server) -> None:
    first_deploy(server)
    before = server.releases()
    other = server.nginx / "sites-enabled" / "another-site.conf"
    other.write_text("broken_directive on;\n")
    result = server.run(FAKE_NGINX_FAIL_ON="broken_directive")
    assert result.returncode == 1
    assert "nginx -t fails before this deploy changed anything" in result.stderr
    assert server.releases() == before
    assert other.read_text() == "broken_directive on;\n"


def test_a_release_that_does_not_answer_stops_before_nginx(server: Server) -> None:
    first_deploy(server)
    good = server.current()
    server.clear()
    result = server.run(FAKE_HTTP_CODE="502")
    assert result.returncode == 1
    assert "did not answer /readyz with 200 (last answer: 502)" in result.stderr
    assert f"--rollback switches back to {good}" in result.stderr
    assert server.calls().count("nginx -t") == 1, "only the test before anything changed"
    assert "systemctl reload nginx" not in server.calls()
    assert "journalctl -u clinic_hours-web.service -n 40 --no-pager" in server.calls()
    assert server.run("--rollback").returncode == 0
    assert server.current() == good
    assert "never answered" in server.run("--list").stdout


def test_a_failing_check_keeps_the_running_release(server: Server) -> None:
    first_deploy(server)
    good = server.current()
    result = server.run(FAKE_MANAGE_FAIL="migrate")
    assert result.returncode == 1
    assert server.current() == good
    assert server.run().returncode == 0, "the next run removes the half-built release"
    assert all((server.root / "releases" / name / ".built").is_file() for name in server.releases())


def test_two_runs_at_once_are_refused(server: Server) -> None:
    first_deploy(server)
    (server.root / ".deploy.lock").mkdir()
    result = server.run()
    assert result.returncode == 1
    assert "another deploy.sh runs" in result.stderr


def test_list_and_help_need_no_server_tools(server: Server) -> None:
    listed = server.run("--list")
    assert listed.returncode == 0
    assert "No releases" in listed.stdout
    usage = server.run("--help")
    assert usage.returncode == 0
    assert "--rollback" in usage.stdout
    assert server.run("--bogus").returncode == 2


# a project with a game: /play/<slug>/ from the release's build


_NPM = """#!/bin/sh
echo "npm $* in $(basename "$(pwd)")" >> "$FAKE_LOG"
if [ "$1" = "run" ] && [ "$2" = "build" ]; then
  mkdir -p dist/assets && echo '<canvas></canvas>' > dist/index.html
fi
exit 0
"""


def _with_a_game(project: Path, *, kind: str = "game") -> None:
    """The project gets game/sky-dash/ (a package.json and its source) and records ``kind``."""
    game = project / "game" / "sky-dash"
    (game / "src").mkdir(parents=True)
    (game / "package.json").write_text('{"name": "sky-dash", "private": true}\n')
    (game / "src" / "main.ts").write_text("export {};\n")
    pyproject = project / "pyproject.toml"
    pyproject.write_text(pyproject.read_text().replace('kind = "site"', f'kind = "{kind}"'))


def test_a_project_with_a_game_serves_its_build_at_play(project: Path) -> None:
    _with_a_game(project)
    assert make("--domain", "clinic.example.com").exit_code == 0
    folder = project / "deploy"
    vhost = (folder / "nginx.conf").read_text()
    locations = (folder / "nginx-locations.conf").read_text()
    assert "location /play/ {\n    alias @ROOT@/shared/web/play/;\n" in locations
    assert "add_header Cache-Control $@APP_ID@_play_cache;" in locations
    assert "map $uri $@APP_ID@_play_cache {" in vhost
    assert "location = / {\n    return 302 /play/sky-dash/;\n}\n" in locations
    assert locations.count("{") == locations.count("}")
    script = (folder / "deploy.sh").read_text()
    assert "build_games() {" in script and "publish_web() {" in script
    assert '  build_games "$rel"\n  publish_web "$rel"\n  touch "$rel/.built"' in script
    assert 'if ! publish_web "$ROOT/releases/$target"; then' in script
    assert 'args+=(--front "play/$slug=game/$slug/dist")' in script
    for path in folder.iterdir():
        assert "{{" not in path.read_text(), f"{path.name} keeps a generator token"
    assert "## The games" in (folder / "README.md").read_text()
    assert "\n# KARNI_GAME_CORS_ORIGINS=" in (folder / "env.example").read_text()


def test_a_game_is_no_front_door_beside_an_app(project: Path) -> None:
    """A game in a project that is not game-first is served at /play/<slug>/, and / stays."""
    _with_a_game(project, kind="site")
    assert make("--domain", "clinic.example.com").exit_code == 0
    locations = (project / "deploy" / "nginx-locations.conf").read_text()
    assert "location /play/ {" in locations and "location = / {" not in locations


def test_a_project_without_a_game_has_no_play_location(project: Path) -> None:
    assert make("--domain", "clinic.example.com").exit_code == 0
    folder = project / "deploy"
    for path in folder.iterdir():
        assert "/play/" not in path.read_text() and "game" not in path.read_text(), path.name


def test_a_deploy_builds_and_publishes_each_game_and_a_rollback_publishes_its_own(
    server: Server,
) -> None:
    _with_a_game(server.project)
    assert make("--domain", "clinic.example.com", "--force").exit_code == 0
    npm = Path(server.env["PATH"].split(os.pathsep)[0]) / "npm"
    npm.write_text(_NPM)
    npm.chmod(0o755)
    first_deploy(server)
    older = server.current()
    calls = server.calls()
    assert "npm install --no-audit --no-fund in sky-dash" in calls  # no lock yet
    assert "npm run build in sky-dash" in calls
    managed = [call for call in calls if call.startswith("manage ")]
    assert managed[-1] == f"manage karni_publish_web in {older}"
    assert (
        server.root / "releases" / older / "game" / "sky-dash" / "dist" / "index.html"
    ).is_file()
    assert (server.root / "shared" / "web").is_dir()
    # A game whose dist/ comes with the source is not built again, and a lock means npm ci.
    (server.project / "game" / "sky-dash" / "package-lock.json").write_text("{}\n")
    server.clear()
    assert server.run().returncode == 0
    assert "npm ci --no-audit --no-fund in sky-dash" in server.calls()
    built = server.project / "game" / "sky-dash" / "dist"
    built.mkdir()
    (built / "index.html").write_text("<canvas></canvas>\n")
    server.clear()
    again = server.run()
    assert again.returncode == 0, again.stderr
    assert not [call for call in server.calls() if call.startswith("npm ")]
    assert "game sky-dash: its dist/ came with the source" in again.stdout
    server.clear()
    back = server.run("--rollback", older)
    assert back.returncode == 0, back.stderr
    managed = [call for call in server.calls() if call.startswith("manage ")]
    assert managed == [f"manage collectstatic in {older}", f"manage karni_publish_web in {older}"]


def test_a_game_without_npm_and_without_its_build_stops_the_deploy(server: Server) -> None:
    plain = os.pathsep.join(("/usr/bin", "/bin"))
    if shutil.which("npm", path=plain) is not None:
        pytest.skip("npm is on this system's /usr/bin or /bin")
    _with_a_game(server.project)
    assert make("--domain", "clinic.example.com", "--force").exit_code == 0
    bin_dir = server.env["PATH"].split(os.pathsep)[0]
    stopped = server.run(PATH=os.pathsep.join((bin_dir, plain)))
    assert stopped.returncode == 1
    assert "npm is not installed. the game sky-dash is built with npm" in stopped.stderr
    assert not (server.root / "current").exists()


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="needs shellcheck on PATH")
def test_shellcheck_passes(project: Path) -> None:
    assert make().exit_code == 0
    result = subprocess.run(
        ["shellcheck", "-s", "bash", str(project / SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="needs shellcheck on PATH")
def test_shellcheck_passes_with_a_game(project: Path) -> None:
    _with_a_game(project)
    assert make().exit_code == 0
    result = subprocess.run(
        ["shellcheck", "-s", "bash", str(project / SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout


# the security headers, www. and the staff app (karni publish nginx)

GOLDEN = Path(__file__).parent / "fixtures" / "deploy"


def _golden(name: str, text: str) -> None:
    """``text`` equals the golden file ``name``; KARNI_UPDATE_GOLDEN=1 writes it instead."""
    path = GOLDEN / name
    if os.environ.get("KARNI_UPDATE_GOLDEN") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    assert text == path.read_text(), f"{name} differs from its golden file"


def _with_a_staff_app(project: Path) -> None:
    (project / "frontend").mkdir()
    (project / "frontend" / "package.json").write_text('{"name": "staff", "private": true}\n')


def test_files_nginx_serves_get_the_headers_django_sends(project: Path) -> None:
    assert make("--domain", "clinic.example.com").exit_code == 0
    vhost = (project / "deploy" / "nginx-locations.conf").read_text()
    include = "include @ROOT@/shared/web/karni-headers.conf;"
    static = vhost.split("location /static/ {", 1)[1].split("}", 1)[0]
    assert include in static
    assert "X-Content-Type-Options" not in static, "the snippet sends it, once"
    media = vhost.split("location /media/ {", 1)[1].split("}", 1)[0]
    assert include not in media and "script-src 'none'" in media, "uploads as in the Caddyfile"
    proxied = vhost.split("\nlocation / {", 1)[1].split("}", 1)[0]
    assert include not in proxied, "Django sends its own"
    script = (project / "deploy" / "deploy.sh").read_text()
    assert (
        'local args=(--server nginx --root "$ROOT/shared/web" --app "")\n'
        '  manage "$dir" karni_publish_web "${args[@]}" >/dev/null || return 1\n'
    ) in script


def test_a_domain_of_two_labels_gets_its_www_name_sent_to_it(project: Path) -> None:
    assert make("--domain", "clinic.example.com").exit_code == 0
    assert "@WWW@" not in (project / "deploy" / "nginx.conf").read_text(), "a subdomain: no www."
    assert make("--domain", "example.org", "--force").exit_code == 0
    folder = project / "deploy"
    vhost = (folder / "nginx.conf").read_text()
    assert "    server_name @DOMAIN@ @WWW@;\n" in vhost
    port80 = vhost.split("    server_name @DOMAIN@ @WWW@;", 1)[1].split("\n}", 1)[0]
    assert "root @ACME_ROOT@;" in port80 and "return 301 https://@DOMAIN@$request_uri;" in port80
    www = vhost.split("    server_name @WWW@;", 1)[1].split("}", 1)[0]
    assert "return 301 https://@DOMAIN@$request_uri;" in www
    assert 'WWW="${DEPLOY_WWW:-www.example.org}"' in (folder / "deploy.sh").read_text()
    assert "(-d example.org -d www.example.org)" in (folder / "README.md").read_text()
    assert make("--domain", "example.org", "--no-www", "--force").exit_code == 0
    assert "@WWW@" not in (folder / "nginx.conf").read_text()
    assert make("--domain", "clinic.example.com", "--www", "--force").exit_code == 0
    assert "server_name @WWW@;" in (folder / "nginx.conf").read_text()


def test_the_vhost_and_the_unit_match_their_golden_files(project: Path) -> None:
    """A site with a staff app on a domain with www.: the files deploy.sh installs."""
    _with_a_staff_app(project)
    assert make("--domain", "example.org").exit_code == 0
    _golden("nginx-site-app-www.conf", (project / "deploy" / "nginx.conf").read_text())
    _golden("nginx-locations-app.conf", (project / "deploy" / "nginx-locations.conf").read_text())
    _golden("karni-acme.conf", (project / "deploy" / "karni-acme.conf").read_text())
    _golden("web.service", (project / "deploy" / "web.service").read_text())


def test_a_staff_app_is_built_for_app_and_served_there(server: Server) -> None:
    _with_a_staff_app(server.project)
    result = make("--domain", "clinic.example.com", "--force")
    assert result.exit_code == 0, said(result)
    assert "serves no staff app" not in said(result)
    folder = server.project / "deploy"
    vhost = (folder / "nginx-locations.conf").read_text()
    assert "location /app/ {\n    alias @ROOT@/shared/web/app/;\n" in vhost
    assert "try_files $uri $uri/ /app/index.html;" in vhost
    assert (
        "KARNI_FRONTEND_URL=https://clinic.example.com/app\n"
        in (folder / "env.example").read_text()
    )
    assert "## The staff app" in (folder / "README.md").read_text()
    npm = Path(server.env["PATH"].split(os.pathsep)[0]) / "npm"
    npm.write_text(_NPM)
    npm.chmod(0o755)
    first_deploy(server)
    release = server.current()
    calls = server.calls()
    assert "npm run build -- --base=/app/ in frontend" in calls
    assert (
        "publish manage.py karni_publish_web --server nginx "
        f"--root {server.root}/shared/web --app frontend/dist"
    ) in calls
    assert (server.root / "releases" / release / "frontend" / "dist" / "index.html").is_file()
    # --no-app leaves it out.
    assert make("--domain", "clinic.example.com", "--no-app", "--force").exit_code == 0
    assert "/app/" not in (folder / "nginx.conf").read_text()


# changes made on the server by hand (C900)

_BY_HAND = """
# added by hand on the server
server {
    listen 443 ssl;
    server_name www.clinic.example.com;
    return 301 https://clinic.example.com$request_uri;
}
"""


def test_a_change_made_by_hand_stops_the_deploy_before_anything_changes(server: Server) -> None:
    first_deploy(server)
    before = server.releases()
    vhost = server.nginx / "sites-available" / "clinic_hours.conf"
    vhost.write_text(vhost.read_text() + _BY_HAND)
    server.clear()
    result = server.run()
    assert result.returncode == 1
    assert "C900" in result.stderr
    assert f"changed on this server by hand: {vhost}" in result.stderr
    assert "+    server_name www.clinic.example.com;" in result.stderr, "the diff shows it"
    assert vhost.read_text().endswith(_BY_HAND), "the server's change is still there"
    assert server.releases() == before, "no release was built"
    calls = server.calls()
    assert not [call for call in calls if call.startswith(("manage ", "systemctl restart"))]
    assert "systemctl reload nginx" not in calls
    # --check reports it, changes nothing, and exits 1.
    checked = server.run("--check")
    assert checked.returncode == 1
    assert f"changed on this server by hand: {vhost}" in checked.stdout
    assert f"unchanged: {server.systemd}/clinic_hours-web.service" in checked.stdout
    assert "C900" in checked.stderr
    assert vhost.read_text().endswith(_BY_HAND)


def test_a_change_made_by_hand_and_put_into_the_recipe_deploys(server: Server) -> None:
    first_deploy(server)
    vhost = server.nginx / "sites-available" / "clinic_hours.conf"
    vhost.write_text(vhost.read_text() + _BY_HAND)
    recipe = server.project / "deploy" / "nginx.conf"
    recipe.write_text(recipe.read_text() + _BY_HAND)
    assert "unchanged: " + str(vhost) in server.run("--check").stdout
    deployed = server.run()
    assert deployed.returncode == 0, deployed.stderr
    assert vhost.read_text().endswith(_BY_HAND)
    record = server.root / "shared" / "installed" / "clinic_hours.conf"
    assert record.read_text() == vhost.read_text()


def test_force_replaces_a_change_made_by_hand_and_keeps_the_server_copy(server: Server) -> None:
    first_deploy(server)
    unit = server.systemd / "clinic_hours-web.service"
    unit.write_text(unit.read_text().replace("--timeout 60", "--timeout 120"))
    stopped = server.run()
    assert stopped.returncode == 1 and "C900" in stopped.stderr
    assert "+    --graceful-timeout 30 --timeout 120" in stopped.stderr
    forced = server.run("--force")
    assert forced.returncode == 0, forced.stderr
    assert "--timeout 60" in unit.read_text()
    kept = list((server.root / "shared" / "installed").glob("clinic_hours-web.service.by-hand.*"))
    assert len(kept) == 1 and "--timeout 120" in kept[0].read_text()
    assert server.run().returncode == 0, "the next deploy goes through"


def test_a_change_to_the_recipe_is_no_change_by_hand(server: Server) -> None:
    first_deploy(server)
    recipe = server.project / "deploy" / "nginx.conf"
    recipe.write_text(recipe.read_text() + "# a note\n")
    vhost = server.nginx / "sites-available" / "clinic_hours.conf"
    assert f"to update: {vhost} (deploy/nginx.conf changed)" in server.run("--check").stdout
    deployed = server.run()
    assert deployed.returncode == 0, deployed.stderr
    assert vhost.read_text().endswith("# a note\n")


def test_without_its_records_the_current_release_stands_for_the_last_deploy(
    server: Server,
) -> None:
    """A server deployed before the records existed: the running release's files count."""
    first_deploy(server)
    shutil.rmtree(server.root / "shared" / "installed")
    recipe = server.project / "deploy" / "nginx.conf"
    recipe.write_text(recipe.read_text() + "# a note\n")
    deployed = server.run()
    assert deployed.returncode == 0, deployed.stderr
    shutil.rmtree(server.root / "shared" / "installed")
    vhost = server.nginx / "sites-available" / "clinic_hours.conf"
    vhost.write_text(vhost.read_text() + _BY_HAND)
    stopped = server.run()
    assert stopped.returncode == 1 and "C900" in stopped.stderr


def test_a_rollback_stops_at_a_change_made_by_hand(server: Server) -> None:
    first_deploy(server)
    assert server.run().returncode == 0
    newer = server.current()
    vhost = server.nginx / "sites-available" / "clinic_hours.conf"
    vhost.write_text(vhost.read_text() + _BY_HAND)
    result = server.run("--rollback")
    assert result.returncode == 1 and "C900" in result.stderr
    assert server.current() == newer


# the backups (karni backup, a systemd timer)


def test_a_deploy_installs_and_starts_the_backup_timer(server: Server) -> None:
    first_deploy(server)
    for kind in ("service", "timer"):
        text = (server.systemd / f"clinic_hours-backup.{kind}").read_text()
        assert "@" not in text, kind
    service = (server.systemd / "clinic_hours-backup.service").read_text()
    assert f"WorkingDirectory={server.root}/current" in service
    assert f"KARNI_BACKUP_DIR={server.root}/shared/backups" in service
    assert "manage.py karni_backup run" in service
    assert "Persistent=true" in (server.systemd / "clinic_hours-backup.timer").read_text()
    calls = server.calls()
    assert "systemctl enable --quiet --now clinic_hours-backup.timer" in calls
    assert "systemctl restart clinic_hours-backup.service" not in calls, "the timer starts it"
    assert (server.root / "shared" / "backups").is_dir()


def test_backup_and_restore_check_run_karni_backup_in_the_current_release(
    server: Server,
) -> None:
    first_deploy(server)
    server.clear()
    assert server.run("--backup").returncode == 0
    assert server.run("--restore-check", "20261026T030000Z", "--keep").returncode == 0
    backups = [call for call in server.calls() if call.startswith("backup ")]
    folder = server.root / "shared" / "backups"
    assert backups == [
        f"backup manage.py karni_backup run to {folder}",
        f"backup manage.py karni_backup restore-check 20261026T030000Z --keep to {folder}",
    ]
    assert "manage karni_backup in current" in server.calls(), "the running release's code"


def test_backup_before_the_first_deploy_says_so(server: Server) -> None:
    result = server.run("--backup")
    assert result.returncode == 1 and "deploy first" in result.stderr


def test_a_timer_changed_by_hand_stops_the_deploy(server: Server) -> None:
    first_deploy(server)
    timer = server.systemd / "clinic_hours-backup.timer"
    timer.write_text(timer.read_text().replace("03:00:00", "05:00:00"))
    stopped = server.run()
    assert stopped.returncode == 1 and "C900" in stopped.stderr
    assert "+OnCalendar=*-*-* 05:00:00" in stopped.stderr


def test_no_backups_writes_no_timer(project: Path) -> None:
    assert make("--domain", "clinic.example.com", "--no-backups").exit_code == 0
    folder = project / "deploy"
    assert not (folder / "backup.timer").exists() and not (folder / "backup.service").exists()
    assert 'TIMERS="${DEPLOY_TIMERS:-}"' in (folder / "deploy.sh").read_text()
    assert "KARNI_BACKUP_DIR" not in (folder / "env.example").read_text()


def test_the_backup_units_match_their_golden_files(project: Path) -> None:
    assert make("--domain", "example.org").exit_code == 0
    _golden("backup.service", (project / "deploy" / "backup.service").read_text())
    _golden("backup.timer", (project / "deploy" / "backup.timer").read_text())
