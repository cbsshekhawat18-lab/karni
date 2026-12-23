"""``karni make deploy systemd-nginx``: one Linux server without Docker, as files the project owns.

It writes a ``deploy/`` folder:

* ``deploy.sh``: the deploy, run on the server from the project's folder. Each run
  copies the project into a new release under ``<root>/releases/``, installs its
  dependencies into the release's own virtual environment, runs the deploy checks,
  the migrations and ``collectstatic``, points ``<root>/current`` at the release,
  installs and restarts the units, waits for ``/readyz`` on gunicorn's socket, then
  installs the nginx vhost and reloads nginx once ``nginx -t`` passes (and takes its
  own vhost out again when it does not). It keeps the newest releases
  (``--keep``), and ``--rollback`` switches back to an earlier one. It touches only
  its own paths and never writes over the ``.env`` on the server.
* ``web.service`` (gunicorn), and with Celery ``worker.service`` and ``beat.service``:
  systemd units, installed as ``<app>-web.service`` and so on.
* ``backup.service`` and ``backup.timer``: the database and the uploads backed up every
  night (``manage.py karni_backup run``, the code of the compose stack's backup service)
  into ``<root>/shared/backups/``, and off the server to S3 or with rsync when the
  ``.env`` names a target. A systemd timer, not Celery beat: a one-process server runs
  no beat, a timer runs while the site is down, and ``Persistent`` catches up a night
  the server was off. ``--no-backups`` leaves them out.
* ``nginx.conf``: the vhost, TLS for the domain (and ``www.<domain>`` sent there), and
  for the server's address on the site's own port until the domain points there.
  ``nginx-locations.conf``, which both include: ``/static/`` and ``/media/`` from
  disk, everything else proxied to gunicorn's socket. Each release publishes into ``<root>/shared/web/`` with ``manage.py
  karni_publish_web --server nginx`` (``karni publish nginx``): the security headers
  Django sends, as ``karni-headers.conf``, which each location that serves files
  includes, the built staff app (``frontend/``, at ``/app/``) and the games' builds. A
  project with games (``game/<slug>/``) gets ``/play/<slug>/``: each release builds
  the games and the staff app (npm, unless a ``dist/`` came with the source), and a
  game-first project's ``/`` goes to its game.
* ``karni-acme.conf``: the port-80 server all sites on the server share, for Let's
  Encrypt's challenges. With ``--certs certbot`` (the default) deploy.sh gets the
  certificates itself: the server address's, and the domain's once it points there.
* ``env.example``: every production value for this server. The first run writes it to
  ``<root>/shared/.env`` with a new secret key, admin path and database password, and
  stops while a value is still empty, so the rest is filled in on the server.
* ``README.md``: preparing the server, the first deploy, updates, rollback, logs.

The units and the vhost hold ``@APP@``, ``@ROOT@`` and the like, which ``deploy.sh``
fills in from the values at its top, so those values live in one place.

``deploy.sh`` keeps a copy of each file it installs (``<root>/shared/installed/``). A
file changed on the server by hand since (a ``www.`` redirect added in the vhost, say)
stops the deploy with the diff (``C900``), instead of being written over: the change
goes into ``deploy/`` or ``deploy.sh --force`` replaces it, keeping the server's copy.
``deploy.sh --check`` reports the same without changing anything.

Several sites share one server: each one's folder, virtual environments, PostgreSQL
role and database (deploy.sh creates them), units and vhost are its own, and
``/etc/karni/sites`` lists them with their ports and Redis databases, so a second
site never takes the first one's. ``karni deploy vps`` and ``karni deploy move``
(:mod:`karni_cli.commands.deploy`) run this script on a server over ssh.

Override / escape hatch: every file is the project's to edit, ``--force`` writes them
again, and each value at the top of ``deploy.sh`` can be given for one run as
``DEPLOY_<NAME>`` in the environment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from karni_cli.generators.core import Workspace
from karni_cli.project import CliError

__all__ = ["FOLDER", "Options", "files", "plan"]

#: Where the files go in the project.
FOLDER = "deploy"
SCRIPT = f"{FOLDER}/deploy.sh"
DEFAULT_USER = "www-data"
DEFAULT_KEEP = 5
_TEMPLATES = Path(__file__).parent
_USER = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
_PATH = re.compile(r"^/[A-Za-z0-9._/-]*$")


@dataclass(frozen=True)
class Options:
    """What the server runs. Empty ``root``, ``cert`` and ``cert_key`` take their defaults."""

    slug: str
    domain: str
    root: str = ""
    user: str = DEFAULT_USER
    keep: int = DEFAULT_KEEP
    cert: str = ""
    cert_key: str = ""
    celery: bool = True
    auth_mode: str = "jwt"
    #: What deploy.sh asks gunicorn for before nginx sends it traffic.
    ready_path: str = "/readyz"
    #: A public site (karni_site): each release renders every page once (karni_site_seed).
    site: bool = False
    #: One process without Redis or Celery (KARNI_SINGLE_PROCESS): one gunicorn worker with
    #: threads, no worker or beat unit.
    single_process: bool = False
    #: The project's games (``game/<slug>/``), served at ``/play/<slug>/``.
    games: tuple[str, ...] = ()
    #: The game ``/`` goes to: a game-first project's one game.
    front_door: str | None = None
    #: The staff app (``frontend/``), built for ``/app/`` and served there.
    app: bool = False
    #: ``www.<domain>`` answers too, with a redirect to the domain.
    www: bool = False
    #: The nightly backup: ``backup.service`` and ``backup.timer``.
    backups: bool = True
    #: ``certbot``: deploy.sh gets the certificates from Let's Encrypt. ``manual``: yours.
    certs: str = "certbot"

    @property
    def www_name(self) -> str:
        return f"www.{self.domain}" if self.www else ""

    @property
    def app_root(self) -> str:
        return self.root or f"/srv/{self.slug}"

    @property
    def certificate(self) -> str:
        return self.cert or f"/etc/letsencrypt/live/{self.domain}/fullchain.pem"

    @property
    def certificate_key(self) -> str:
        return self.cert_key or f"/etc/letsencrypt/live/{self.domain}/privkey.pem"

    @property
    def units(self) -> list[str]:
        return ["web", "worker", "beat"] if self.celery and not self.single_process else ["web"]

    @property
    def timers(self) -> list[str]:
        """Units a systemd timer starts: the nightly backup."""
        return ["backup"] if self.backups else []


def validate(options: Options) -> Options:
    """``options`` when each value fits a path, a user name or a count, else ``C106``."""
    for flag, value in (
        ("--root", options.app_root),
        ("--cert", options.certificate),
        ("--cert-key", options.certificate_key),
    ):
        if value == "/" or not _PATH.match(value) or "//" in value or "/../" in f"{value}/":
            raise CliError(
                f"{flag} {value!r} is not an absolute path. Give one such as /srv/"
                f"{options.slug} (letters, digits, '.', '_', '-' and '/').",
                code="C106",
            )
    if not _USER.match(options.user):
        raise CliError(
            f"--user {options.user!r} is not a user name. Give the user the units run as, "
            f"such as {DEFAULT_USER}, the user nginx runs as on Debian and Ubuntu.",
            code="C106",
        )
    if options.keep < 2:
        raise CliError(
            f"--keep {options.keep}: keep 2 or more releases, so there is one to roll back to.",
            code="C106",
        )
    return options


_GAME_FUNCTIONS = """\
# build_games <release dir>: npm builds each game in game/ whose dist/ did not come with
# the source. It needs Node.js 20.19 or later and npm on this server.
build_games() {
  local dir slug
  for dir in "$1"/game/*/; do
    [ -f "${dir}package.json" ] || continue
    slug="$(basename "$dir")"
    if [ -f "${dir}dist/index.html" ]; then
      echo "   game $slug: its dist/ came with the source"
      continue
    fi
    need npm "the game $slug is built with npm: install Node.js 20.19 or later, or run npm run build in game/$slug/ before deploy.sh copies the project."
    if [ -f "${dir}package-lock.json" ]; then
      (cd "$dir" && npm ci --no-audit --no-fund)
    else
      (cd "$dir" && npm install --no-audit --no-fund)
    fi
    (cd "$dir" && npm run build)
    echo "   game $slug: built"
  done
}

"""

_GAME_LOCATIONS = """\

# The games (game/<slug>/: {games}), each at /play/<slug>/. Every release publishes
# their builds to @ROOT@/shared/web/play/, so only the builds are served, never a
# game's source. A build's assets carry their content's hash in their names.
location /play/ {{
    alias @ROOT@/shared/web/play/;
    include @ROOT@/shared/web/karni-headers.conf;
    add_header Cache-Control $@APP_ID@_play_cache;
}}
"""

_APP_FUNCTIONS = """\
# build_app <release dir>: npm builds the staff app (frontend/) for /app/, unless its dist/
# came with the source. It needs Node.js 20.19 or later and npm on this server.
build_app() {
  local dir="$1/frontend/"
  [ -f "${dir}package.json" ] || return 0
  if [ -f "${dir}dist/index.html" ]; then
    echo "   staff app: its dist/ came with the source"
    return 0
  fi
  need npm "the staff app (frontend/) is built with npm: install Node.js 20.19 or later, or run npm run build -- --base=/app/ in frontend/ before deploy.sh copies the project."
  if grep -q '"node_modules/@karni/ui"' "${dir}package-lock.json" 2>/dev/null; then
    (cd "$dir" && npm ci --no-audit --no-fund)
  else
    (cd "$dir" && npm install --no-audit --no-fund)
  fi
  (cd "$dir" && npm run build -- --base=/app/)
  echo "   staff app: built for /app/"
}

"""

_APP_LOCATIONS = """\

# The staff app (frontend/), built for /app/. Every release publishes its build to
# @ROOT@/shared/web/app/. A route of the app (a reload, a link) answers with its
# index.html, which is never cached. Its assets carry their content's hash: a year.
location = /app {
    return 301 /app/;
}
location /app/ {
    alias @ROOT@/shared/web/app/;
    try_files $uri $uri/ /app/index.html;
    include @ROOT@/shared/web/karni-headers.conf;
    add_header Cache-Control "no-cache" always;
}
location /app/assets/ {
    alias @ROOT@/shared/web/app/assets/;
    include @ROOT@/shared/web/karni-headers.conf;
    add_header Cache-Control "public, max-age=31536000, immutable" always;
    access_log off;
}
"""

_WWW_SERVER = """\

# www.@DOMAIN@ goes to the domain itself, one address for every page. The certificate
# names both (deploy.sh asks Let's Encrypt for -d @DOMAIN@ -d @WWW@).
server {
    listen 443 ssl;
    listen [::]:443 ssl;
    server_name @WWW@;

    ssl_certificate     @CERT@;
    ssl_certificate_key @CERT_KEY@;

    return 301 https://@DOMAIN@$request_uri;
}
"""

_GAME_MAP = """\

# A game's assets (/play/<slug>/assets/) carry their content's hash: a year. Its page: no-cache.
map $uri $@APP_ID@_play_cache {
    "~^/play/[^/]+/assets/" "public, max-age=31536000, immutable";
    default "no-cache";
}
"""


def _publish_web(options: Options) -> str:
    """deploy.sh's ``publish_web``: the headers snippet, the staff app and the games' builds."""
    builds = []
    if options.app:
        builds.append("the staff app")
    if options.games:
        builds.append("the games")
    lines = [
        "# publish_web <release dir>: what nginx serves from $ROOT/shared/web/, from that release:",
        "# karni-headers.conf, the security headers Django sends, from the release's settings"
        + (f", and {' and '.join(builds)}'s build" if builds else "")
        + ".",
        "# manage.py karni_publish_web --server nginx (karni publish nginx) writes them. An",
        "# earlier build's files stay a week, for pages still open.",
        "publish_web() {",
    ]
    if options.games:
        lines += ['  local dir="$1" game slug']
    else:
        lines += ['  local dir="$1"']
    lines += ['  local args=(--server nginx --root "$ROOT/shared/web" --app "")']
    if options.app:
        lines += [
            '  if [ -f "$dir/frontend/dist/index.html" ]; then',
            '    args=(--server nginx --root "$ROOT/shared/web" --app frontend/dist)',
            "  fi",
        ]
    if options.games:
        lines += [
            '  for game in "$dir"/game/*/; do',
            '    [ -f "${game}dist/index.html" ] || continue',
            '    slug="$(basename "$game")"',
            '    args+=(--front "play/$slug=game/$slug/dist")',
            "  done",
        ]
    lines += [
        '  manage "$dir" karni_publish_web "${args[@]}" >/dev/null || return 1',
        '  echo "   published to $ROOT/shared/web/"',
        "}",
        "",
        "",
    ]
    return "\n".join(lines)


def _fill(name: str, options: Options) -> str:
    text = (_TEMPLATES / name).read_text(encoding="utf-8")
    values = {
        "slug": options.slug,
        "domain": options.domain,
        "root": options.app_root,
        "user": options.user,
        "keep": str(options.keep),
        "cert": options.certificate,
        "cert_key": options.certificate_key,
        "units": " ".join(options.units),
        "timers": " ".join(options.timers),
        "certs": options.certs,
        "ready_path": options.ready_path,
        "server_kind": (
            "one process, its threads share the cache"
            if options.single_process
            else "uvicorn workers"
        ),
        "server": (
            "config.wsgi:application \\\n    --workers 1 --worker-class gthread --threads 4"
            if options.single_process
            else "config.asgi:application -k uvicorn_worker.UvicornWorker"
        ),
        "concurrency": (
            "# One process (KARNI_SINGLE_PROCESS): the cache and the throttles live in it, so\n"
            "# --workers 1 below stays 1. Its threads serve requests side by side.\n"
            "Environment=WEB_CONCURRENCY=1"
            if options.single_process
            else "# Worker processes, about two per CPU core. WEB_CONCURRENCY in the .env replaces it.\n"
            "Environment=WEB_CONCURRENCY=2"
        ),
        "seed_step": (
            "  # Every page rendered once: the defaults its templates give are stored now,\n"
            "  # not on a visitor's request.\n"
            '  manage "$rel" karni_site_seed\n'
            if options.site
            else ""
        ),
        "games_step": (
            ('  build_games "$rel"\n' if options.games else "")
            + ('  build_app "$rel"\n' if options.app else "")
        ),
        "games_functions": (_GAME_FUNCTIONS if options.games else "")
        + (_APP_FUNCTIONS if options.app else ""),
        "app_locations": _APP_LOCATIONS if options.app else "",
        "publish_web": _publish_web(options),
        "www_name": " @WWW@" if options.www else "",
        "www_server": _WWW_SERVER if options.www else "",
        "www": options.www_name,
        "games_map": _GAME_MAP if options.games else "",
        "games_locations": (
            _GAME_LOCATIONS.format(games=", ".join(options.games)) if options.games else ""
        ),
        "front_door": (
            "\n# The front door of a game-first project: its game.\n"
            f"location = / {{\n    return 302 /play/{options.front_door}/;\n}}\n"
            if options.front_door is not None and options.front_door in options.games
            else ""
        ),
    }
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def env_example(
    options: Options,
    email: list[str],
    static: list[str] | None = None,
    app: list[str] | None = None,
) -> str:
    """The text of ``deploy/env.example``. ``email`` holds the sections shared with compose:
    the email, and the public site's for a project with karni-site. ``app`` holds the staff
    app's address."""
    root = options.app_root
    static = static or []
    out = [
        f"# Production environment for {options.slug} on one server with systemd and nginx.",
        "# `karni make deploy systemd-nginx` wrote it. The first run of deploy/deploy.sh writes",
        f"# it to {root}/shared/.env with a new SECRET_KEY, KARNI_ADMIN_PATH and database",
        "# password (and its own Redis database), and stops while a value is still empty: fill",
        "# it in there, then run deploy.sh again. deploy.sh never writes over that file. The",
        "# units read it, and `karni check --deploy` refuses to start while a value is unsafe.",
        "",
        "# --- The site -------------------------------------------------------------------",
        "DJANGO_ENV=prod",
        f"PROJECT_NAME={options.slug}",
        f"ALLOWED_HOSTS={options.domain}",
        f"CSRF_TRUSTED_ORIGINS=https://{options.domain}",
        "# 50 or more random characters, for example the output of:",
        '#   python3 -c "import secrets; print(secrets.token_urlsafe(50))"',
        "SECRET_KEY=",
        "# The admin's path, with a trailing slash, somewhere nobody guesses, for example:",
        "#   python3 -c \"import secrets; print('staff-' + secrets.token_hex(4) + '/')\"",
        "KARNI_ADMIN_PATH=",
        f"KARNI_AUTH_MODE={options.auth_mode}",
        *(app or []),
        "# The proxies in front of Django, for the client's address in rate limits: nginx.",
        "# Behind a CDN or a load balancer as well, 2.",
        "KARNI_NUM_PROXIES=1",
        "# Copy here any other setting this project changed in .env (registration, roles,",
        "# KARNI_CSP for a font or analytics host, Sentry).",
        "",
        *email,
        "",
        "# --- Database and Redis ---------------------------------------------------------",
        "# PostgreSQL on this server: deploy.sh creates the role and the database when they are",
        "# not there, with this password. Letters and digits need no escaping in the URL.",
        f"DATABASE_URL=postgres://{options.slug}:<password>@127.0.0.1:5432/{options.slug}",
    ]
    if options.single_process:
        out += [
            "# One process, no Redis and no Celery worker: the cache in memory, tasks run in the",
            "# process, the probes leave the broker and the worker out, and karni.W501 is quiet",
            "# while WEB_CONCURRENCY is 1. No scheduled task runs (there is no beat).",
            "KARNI_SINGLE_PROCESS=True",
            "WEB_CONCURRENCY=1",
        ]
    else:
        out += [
            "# Redis on this server: the cache"
            + (" and the Celery broker" if options.celery else "")
            + ". Each site on the server has its own database (/0, /1, ...).",
            "REDIS_URL=redis://127.0.0.1:6379/0",
        ]
    if not options.celery and not options.single_process:
        out += [
            "# No Celery worker runs, so /health/ready/ checks the database and the cache only.",
            "KARNI_HEALTH_CHECKS=karni.health.checks.check_database,karni.health.checks.check_cache",
        ]
    out += [
        "",
        "# --- Files ----------------------------------------------------------------------",
        "# Uploads and collected static files, which nginx serves from disk.",
        "KARNI_STORAGE=local",
        f"MEDIA_ROOT={root}/shared/media",
        f"STATIC_ROOT={root}/shared/static",
        *static,
        "",
    ]
    if options.backups:
        out += [
            "# --- Backups (docs/deploy.md#backups-without-docker-experimental) -----------------------------",
            "# backup.timer backs up the database and the uploads every night into this folder,",
            "# and keeps the newest KARNI_BACKUP_KEEP. `sudo deploy/deploy.sh --backup` runs one",
            "# now, `sudo deploy/deploy.sh --restore-check` proves the newest one restores.",
            f"KARNI_BACKUP_DIR={root}/shared/backups",
            "KARNI_BACKUP_KEEP=7",
            "# Copies off this server, which a backup only on the server is not. With rsync to a",
            "# folder of another machine (rsync on both, an ssh key the units' user can read):",
            f"# KARNI_BACKUP_RSYNC_TARGET=backup@backups.example.com:/srv/backups/{options.slug}/",
            f"# KARNI_BACKUP_RSYNC_SSH=ssh -i /etc/karni/{options.slug}-backup-key",
            "# Or to a bucket (any S3-compatible service, boto3 installed in the project):",
            "# KARNI_BACKUP_S3_BUCKET=",
            "# AWS_ACCESS_KEY_ID=",
            "# AWS_SECRET_ACCESS_KEY=",
            "# AWS_S3_ENDPOINT_URL=",
            "",
        ]
    if not options.single_process:
        out += [
            "# --- Sizing -----------------------------------------------------------------------",
            "# gunicorn worker processes, about two per CPU core:",
            "# WEB_CONCURRENCY=2",
        ]
    if options.celery and not options.single_process:
        out.append("# KARNI_WORKER_CONCURRENCY=2")
    return "\n".join(out).rstrip("\n") + "\n"


def _games_readme(options: Options) -> list[str]:
    if not options.games:
        return []
    door = (
        [f"`/` goes to `/play/{options.front_door}/`, the game being the project's front door.", ""]
        if options.front_door is not None and options.front_door in options.games
        else []
    )
    return [
        "## The games",
        "",
        f"Each release builds the games in `game/` ({', '.join(options.games)}) with npm",
        "(`npm ci`, or `npm install` until a game has a package-lock.json, then `npm run",
        "build`), and publishes each build to",
        f"`{options.app_root}/shared/web/play/<slug>/`, which nginx serves at `/play/<slug>/`.",
        "So the server needs Node.js 20.19 or later and npm (a distribution's own package",
        "may be older). Without them, build each game where you deploy from (`npm run",
        "build` in `game/<slug>/`): a game whose `dist/` comes with the project is not built",
        "again. A rollback publishes the builds of the release it goes back to.",
        "",
        *door,
    ]


def _backups_readme(options: Options) -> list[str]:
    if not options.backups:
        return []
    root = options.app_root
    return [
        "## Backups",
        "",
        f"`{options.slug}-backup.timer` backs up the database (pg_dump) and the uploads every",
        f"night into `{root}/shared/backups/` and keeps the newest `KARNI_BACKUP_KEEP`. A",
        "backup on the server is lost with the server: set `KARNI_BACKUP_RSYNC_TARGET` (rsync",
        "to another machine) or `KARNI_BACKUP_S3_BUCKET` in the `.env` for a copy off it.",
        "",
        "```sh",
        "sudo deploy/deploy.sh --backup          # one now",
        "sudo deploy/deploy.sh --restore-check   # the newest, restored into a scratch database, serves the pages",
        f"systemctl list-timers {options.slug}-backup.timer",
        "```",
        "",
        "The restore check creates a scratch database, so the database role may create",
        "databases (`createuser --createdb` below, or `ALTER ROLE ... CREATEDB`).",
        "",
    ]


def _app_readme(options: Options) -> list[str]:
    if not options.app:
        return []
    return [
        "## The staff app",
        "",
        "Each release builds the staff app (`frontend/`) for `/app/` with npm (`npm ci`,",
        "then `npm run build -- --base=/app/`) and publishes the build to",
        f"`{options.app_root}/shared/web/app/`, which nginx serves at `/app/`. So the server",
        "needs Node.js 20.19 or later and npm. On a small server, build it where you deploy",
        "from instead (`npm run build -- --base=/app/` in `frontend/`): a `frontend/dist/`",
        "that comes with the project is not built again.",
        "",
    ]


def readme(options: Options) -> str:
    """The text of ``deploy/README.md``."""
    slug, root, domain = options.slug, options.app_root, options.domain
    names = f"-d {domain} -d {options.www_name}" if options.www else f"-d {domain}"
    vhost = (
        f"The vhost, as `/etc/nginx/sites-available/{slug}.conf`"
        + (f", with `{options.www_name}` sent to `{domain}`" if options.www else "")
        + "."
    )
    units = ", ".join(f"`{slug}-{unit}`" for unit in options.units)
    redis = "" if options.single_process else " redis-server"
    packages = f"python3 python3-venv nginx postgresql{redis} curl certbot"
    services = (
        "PostgreSQL on the same server. It is one process (`KARNI_SINGLE_PROCESS`): no Redis,"
        " no Celery worker, tasks run in the web process."
        if options.single_process
        else "PostgreSQL and Redis on the same server."
    )
    unit_rows = [f"| `web.service` | gunicorn, the web process, as `{slug}-web.service`. |"]
    if options.backups:
        backup_row = (
            f"| `backup.service`, `backup.timer` | The nightly backup of the database and the "
            f"uploads, as `{slug}-backup.service` and `{slug}-backup.timer`. |"
        )
        unit_rows.append(backup_row)
    if options.celery:
        unit_rows += [
            f"| `worker.service` | the Celery worker, as `{slug}-worker.service`. |",
            f"| `beat.service` | Celery beat, as `{slug}-beat.service`. Run exactly one. |",
        ]
    return "\n".join(
        [
            f"# Deploying {slug} with systemd and nginx",
            "",
            "`karni make deploy systemd-nginx` wrote this folder, and every file in it is",
            "yours to edit. It runs the project on one Linux server without Docker: the",
            f"processes under systemd ({units}), nginx in front with TLS, and {services}",
            "Karni's docs/deploy.md has the whole walk-through.",
            "",
            "| File | What it is |",
            "|---|---|",
            "| `deploy.sh` | The deploy, run on the server: a new release, its checks and migrations, the switch, the units, nginx. `--rollback` and `--list` too. |",
            *unit_rows,
            f"| `nginx.conf` | {vhost} |",
            f"| `nginx-locations.conf` | The locations, as `/etc/nginx/snippets/{slug}-locations.conf`: static files, uploads, the app. |",
            "| `karni-acme.conf` | Port 80 for Let's Encrypt, shared by the sites on the server, installed by the first. |",
            f"| `env.example` | Every production value. The first deploy copies it to `{root}/shared/.env`. |",
            "",
            "The units and the vhost hold `@APP@`, `@ROOT@` and the like. `deploy.sh` fills",
            "them in from the values at its top (the app's name, the domain, the folder, the",
            "user the units run as, the releases kept, the certificate), so change a value",
            "there. `DEPLOY_<NAME>` in the environment replaces one for a single run.",
            "",
            "## What deploy.sh touches",
            "",
            f"- `{root}/`: `releases/<id>/` (one folder per deploy), `current` (a link to the",
            "  running release), `shared/.env`, `shared/media/` (uploads), `shared/static/`",
            "  (collectstatic), `shared/web/` (the security headers for nginx and the built",
            "  front ends, from `manage.py karni_publish_web --server nginx`) and",
            "  `shared/installed/` (a copy of each unit and vhost it installed).",
            f"- `/etc/systemd/system/{slug}-*.service`.",
            f"- `/etc/nginx/sites-available/{slug}.conf` and its link in `sites-enabled/`, and",
            f"  `/etc/nginx/snippets/{slug}-locations.conf`.",
            "- Its line in `/etc/karni/sites`, the PostgreSQL role and database of its",
            "  `DATABASE_URL`, and with `CERTS=certbot` its certificates and, once for every",
            "  site, `karni-acme.conf` in `sites-available/`.",
            "",
            "Nothing else: other sites on the server, their vhosts and their units stay as",
            "they are. `nginx -t` runs before every reload. When it fails, deploy.sh puts the",
            "previous vhost back, or removes its link when there was none, and stops without",
            "reloading nginx. It writes `shared/.env` once and never writes over it.",
            "",
            "## Changes made on the server",
            "",
            "A unit or the vhost changed on the server by hand (a redirect added to the",
            "vhost, say) is not written over: the next deploy stops before it changes",
            "anything, shows the change as a diff and names `C900`. Put the change into the",
            "file in `deploy/` (the values deploy.sh fills in are `@DOMAIN@`, `@ROOT@` and the",
            "like), commit it, and deploy again. `--force` replaces the server's file instead,",
            "and keeps its copy in `shared/installed/`.",
            "",
            "```sh",
            "deploy/deploy.sh --check                  # compare the server's files with deploy/",
            "sudo deploy/deploy.sh --force             # deploy over a change made by hand",
            "```",
            "",
            "## Prepare the server, once",
            "",
            "```sh",
            f"sudo apt install {packages}",
            "sudo rm /etc/nginx/sites-enabled/default   # port 80 is the sites' shared server",
            "```",
            "",
            "deploy.sh creates the PostgreSQL role and database `DATABASE_URL` names (with",
            "`CREATEDB`, for the restore check), and gets the certificates from Let's Encrypt",
            f"({names}) through port 80. The server address's certificate needs certbot 5",
            "or later. With `CERTS=manual` at the top of `deploy.sh`, `CERT` and `CERT_KEY` are",
            "a certificate you provide instead.",
            "",
            f"The units run as `{options.user}`. With `www-data`, the user nginx runs as on",
            "Debian and Ubuntu, nginx can open gunicorn's socket.",
            "",
            "## The first deploy",
            "",
            "From the project's folder on your machine, over ssh:",
            "",
            "```sh",
            "karni deploy vps root@203.0.113.10        # copies the project there, runs deploy.sh",
            "```",
            "",
            "Or put the project on the server, for example with git, and run the script there:",
            "",
            "```sh",
            f"git clone https://git.example.com/you/{slug}.git && cd {slug}",
            f"sudo DEPLOY_IP=203.0.113.10 deploy/deploy.sh   # writes {root}/shared/.env",
            f"sudo editor {root}/shared/.env            # fill in any value still empty",
            "sudo deploy/deploy.sh                     # the release, the units, nginx",
            "```",
            "",
            "## Several sites on one server",
            "",
            "Until the domain points to the server, the site answers at the server's address on",
            "a port of its own, `https://<IP>:<port>/` (the first free one from 8441, or",
            "`DEPLOY_IP_PORT`), with a certificate for the address. Once the domain points",
            "there, the next deploy gets its certificate and serves it (and sends `www.` to",
            "it), and the address sends each request to the domain. Each site has its own",
            "folder, virtual environments, database, Redis database, units and vhost;",
            "`/etc/karni/sites` lists them. `karni deploy move` moves the site to another",
            "server with its database and uploads, and its `.env`, so its admin path stays.",
            "",
            *_backups_readme(options),
            *_app_readme(options),
            *_games_readme(options),
            "## Updates",
            "",
            "```sh",
            "git pull && sudo deploy/deploy.sh",
            "```",
            "",
            "Each run is a new release. When the web process does not answer",
            f"`{options.ready_path}` with 200 on its socket, the run stops before nginx, and",
            "says which release `--rollback` goes back to.",
            "",
            "## Rollback",
            "",
            "```sh",
            "deploy/deploy.sh --list                   # the releases, the current one marked",
            "sudo deploy/deploy.sh --rollback          # the release before the current one",
            "sudo deploy/deploy.sh --rollback <id>     # a release --list shows",
            "```",
            "",
            "A rollback runs no migration. When the earlier code cannot run with the newer",
            "migrations, reverse them first, with the newer release's code:",
            f"`cd {root}/current && sudo -u {options.user} .venv/bin/python manage.py migrate <app> <migration>`.",
            "",
            "## Logs",
            "",
            "```sh",
            f"journalctl -u {slug}-web -f",
            f"tail -f /var/log/nginx/{slug}.error.log",
            "```",
            "",
        ]
    )


def files(
    options: Options,
    email: list[str],
    static: list[str] | None = None,
    app: list[str] | None = None,
) -> dict[str, str]:
    """Every file of ``deploy/`` by its path in the project."""
    found = {
        SCRIPT: _fill("deploy.sh", options),
        **{f"{FOLDER}/{unit}.service": _fill(f"{unit}.service", options) for unit in options.units},
        **{
            f"{FOLDER}/{timer}.{kind}": _fill(f"{timer}.{kind}", options)
            for timer in options.timers
            for kind in ("service", "timer")
        },
        f"{FOLDER}/nginx.conf": _fill("nginx.conf", options),
        f"{FOLDER}/nginx-locations.conf": _fill("nginx-locations.conf", options),
        f"{FOLDER}/karni-acme.conf": _fill("karni-acme.conf", options),
        f"{FOLDER}/env.example": env_example(options, email, static, app),
        f"{FOLDER}/README.md": readme(options),
    }
    return found


def plan(
    ws: Workspace,
    options: Options,
    email: list[str],
    static: list[str] | None = None,
    app: list[str] | None = None,
) -> None:
    """Plan the ``deploy/`` folder into ``ws``. ``email``, ``static`` and ``app`` are sections
    of the environment file shared with compose."""
    for path, text in files(validate(options), email, static, app).items():
        ws.create(path, text)


def make_executable(ws: Workspace) -> None:
    """``chmod +x deploy/deploy.sh`` once it is written."""
    script = ws.path(SCRIPT)
    if script.is_file():
        script.chmod(script.stat().st_mode | 0o111)
