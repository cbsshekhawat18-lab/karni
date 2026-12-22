#!/usr/bin/env bash
# Deploy {{slug}} on this server: its processes under systemd, behind nginx.
# `karni make deploy systemd-nginx` wrote this file, and it is yours to edit.
# deploy/README.md says how to prepare the server and what each step does.
#
#   sudo deploy/deploy.sh                    deploy this folder as a new release
#   sudo deploy/deploy.sh --rollback         switch back to the release before the current one
#   sudo deploy/deploy.sh --rollback <id>    switch to that release
#   deploy/deploy.sh --list                  the releases on this server, the current one marked
#   deploy/deploy.sh --check                 compare the server's files with deploy/, change nothing
#   sudo deploy/deploy.sh --force            deploy over files changed on the server by hand
#   sudo deploy/deploy.sh --backup           back up the database and the uploads now
#   sudo deploy/deploy.sh --restore-check    restore the newest backup into a scratch database
#                                            and check the pages against it
#   sudo deploy/deploy.sh --restore <name>   put a backup back over this site (karni deploy move)
#
# It touches only its own paths: $ROOT (releases/, shared/, current), the units
# <app>-<unit>.service in $SYSTEMD_DIR, <app>.conf in nginx's sites-available with its
# link in sites-enabled, and snippets/<app>-locations.conf. It writes $ROOT/shared/.env
# once, from deploy/env.example with a new SECRET_KEY, admin path and database password,
# and never writes over it or deletes it afterwards. It runs `nginx -t` before every
# reload, and takes its own vhost out again when the test fails. Running it again is
# safe, and every step that fails stops the run with a message.
#
# Several sites share one server: each has its own folder, virtual environments,
# database, units and vhost, its line in $SITES (its port on the server's address and its
# Redis database), and the port-80 server for Let's Encrypt is one for all of them
# (karni-acme.conf). With CERTS=certbot, deploy.sh gets the certificates itself: one for
# the server's address (IP), so the site answers at https://<IP>:<IP_PORT>/ before its
# domain points here, and the domain's (with www.) once it does.
#
# It keeps a copy of each unit and vhost it installs in $ROOT/shared/installed/. When one
# of them was changed on the server since (by hand), it stops before changing anything and
# shows the change (C900): put it into deploy/, or run with --force, which keeps the
# server's copy beside the record.
set -euo pipefail

# The defaults `karni make deploy systemd-nginx` wrote. DEPLOY_<NAME> in the environment
# replaces one for a run (sudo DEPLOY_KEEP=10 deploy/deploy.sh).
APP="${DEPLOY_APP:-{{slug}}}"
DOMAIN="${DEPLOY_DOMAIN:-{{domain}}}"
ROOT="${DEPLOY_ROOT:-{{root}}}"
RUN_AS="${DEPLOY_RUN_AS:-{{user}}}"
KEEP="${DEPLOY_KEEP:-{{keep}}}"
CERT="${DEPLOY_CERT:-{{cert}}}"
CERT_KEY="${DEPLOY_CERT_KEY:-{{cert_key}}}"
# www.<domain>, sent to the domain by the vhost. Empty when the vhost has no www. server.
WWW="${DEPLOY_WWW:-{{www}}}"
# certbot: deploy.sh gets the certificates from Let's Encrypt (the domain's at CERT, and
# the server address's), through the port-80 server all sites here share. manual: CERT
# and CERT_KEY are yours to provide.
CERTS="${DEPLOY_CERTS:-{{certs}}}"
CERTBOT="${DEPLOY_CERTBOT:-certbot}"
# An address for Let's Encrypt's notices. Empty: none.
EMAIL="${DEPLOY_EMAIL:-}"
# The server's public IPv4 address: the site answers at https://<IP>:<IP_PORT>/ until its
# domain points here (karni deploy vps gives it). Empty: the one this site had, if any.
IP="${DEPLOY_IP:-}"
# This site's port on that address. Empty: the one it had, else the first free from 8441.
IP_PORT="${DEPLOY_IP_PORT:-}"
# The sites deploy.sh installed on this server, one line each.
SITES="${DEPLOY_SITES:-/etc/karni/sites}"
# Where Let's Encrypt's challenge files are served from on port 80.
ACME_ROOT="${DEPLOY_ACME_ROOT:-/var/www/karni-acme}"
# yes: deploy.sh installs the shared port-80 server. no: the server's own port-80 default
# server serves $ACME_ROOT at /.well-known/acme-challenge/.
ACME_SERVER="${DEPLOY_ACME_SERVER:-yes}"
LETSENCRYPT="${DEPLOY_LETSENCRYPT:-/etc/letsencrypt}"
# auto: deploy.sh creates the PostgreSQL role and database of DATABASE_URL when it runs as
# root (as the postgres user). yes: also as another user, with that user's psql. no: never.
CREATE_DATABASE="${DEPLOY_CREATE_DATABASE:-auto}"
# The release's revision when the folder is no git checkout (karni deploy vps gives it).
REVISION="${DEPLOY_REVISION:-}"
UNITS="${DEPLOY_UNITS:-{{units}}}"
# Units a systemd timer starts (<name>.service and <name>.timer): the nightly backup.
TIMERS="${DEPLOY_TIMERS:-{{timers}}}"
PYTHON="${DEPLOY_PYTHON:-python3}"
SYSTEMD_DIR="${DEPLOY_SYSTEMD_DIR:-/etc/systemd/system}"
NGINX_DIR="${DEPLOY_NGINX_DIR:-/etc/nginx}"
SOCKET="${DEPLOY_SOCKET:-/run/$APP/gunicorn.sock}"
HEALTH_PATH="${DEPLOY_HEALTH_PATH:-{{ready_path}}}"
HEALTH_TRIES="${DEPLOY_HEALTH_TRIES:-30}"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
LOCK=""
trap 'rm -rf "$TMP"; if [ -n "$LOCK" ]; then rmdir "$LOCK" 2>/dev/null || true; fi' EXIT
RELEASE=""
code=""
FORCE=""
# The parts of nginx.conf this server serves (its "#> <part>" lines): set by modes.
SERVE_DOMAIN=""
SERVE_IP=""
IP_CERT=""
IP_CERT_KEY=""
ACME_READY=""

say() { printf '\n== %s\n' "$*"; }
fail() {
  printf '\ndeploy.sh: %s\n' "$*" >&2
  exit 1
}
need() { command -v "$1" >/dev/null 2>&1 || fail "$1 is not installed. $2"; }
as_root() { [ "$(id -u)" = 0 ]; }

usage() {
  sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'
}

# Runs a command as the user the units run as (root runs it as RUN_AS, anyone else as
# themselves), so the files it writes belong to the site, not to root.
as_user() {
  if as_root && [ "$RUN_AS" != root ]; then
    if command -v runuser >/dev/null 2>&1; then
      runuser -u "$RUN_AS" -- "$@"
    else
      sudo -u "$RUN_AS" -- "$@"
    fi
  else
    "$@"
  fi
}

# manage <release dir> <arguments>: that release's manage.py, with the server's .env.
manage() {
  local dir="$1"
  shift
  (cd "$dir" && as_user ./.venv/bin/python manage.py "$@")
}

# One deploy or rollback at a time.
lock() {
  mkdir -p "$ROOT"
  mkdir "$ROOT/.deploy.lock" 2>/dev/null || fail "another deploy.sh runs in $ROOT (or one was killed: then remove $ROOT/.deploy.lock)."
  LOCK="$ROOT/.deploy.lock"
}

# The release folders in $ROOT/releases, oldest first: with `all`, those whose build
# stopped half way too.
release_folders() {
  [ -d "$ROOT/releases" ] || return 0
  local path name
  for path in "$ROOT"/releases/*; do
    [ -d "$path" ] || continue
    name="$(basename "$path")"
    case "$name" in
      [0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]*)
        if [ "${1:-}" = all ] || [ -f "$path/.built" ]; then
          printf '%s\n' "$name"
        fi
        ;;
    esac
  done | sort
}

# The releases whose build finished, oldest first.
releases() { release_folders; }

# The newest release before the current one that answered its health check: what
# --rollback goes back to.
last_good() {
  local cur id found=""
  cur="$(current)"
  for id in $(releases); do
    [ "$id" = "$cur" ] && break
    if [ -f "$ROOT/releases/$id/.live" ]; then
      found="$id"
    fi
  done
  printf '%s' "$found"
}

current() {
  if [ -L "$ROOT/current" ]; then
    basename "$(readlink "$ROOT/current")"
  fi
}

# render <template> <file>: the template with this server's values in place of @NAME@, and
# of its parts ("#> <part>" to "#< <part>") only those this server serves.
render() {
  local app_id parts="" ip_only="" ip_moved=""
  app_id="$(printf '%s' "$APP" | tr -c 'A-Za-z0-9_' '_')"
  if [ -z "$WWW" ] && grep -q '@WWW@' "$1"; then
    fail "$1 names @WWW@, and WWW is empty. Set WWW at the top of deploy/deploy.sh, or take the www. server out of $1."
  fi
  if [ -n "$SERVE_IP" ]; then
    if [ -n "$SERVE_DOMAIN" ]; then ip_moved=1; else ip_only=1; fi
  fi
  [ -n "$SERVE_DOMAIN" ] || parts="$parts/^#> domain\$/,/^#< domain\$/d;"
  [ -n "$ip_only" ] || parts="$parts/^#> ip\$/,/^#< ip\$/d;"
  [ -n "$ip_moved" ] || parts="$parts/^#> ip-moved\$/,/^#< ip-moved\$/d;"
  sed -e "$parts/^#[<>] [a-z-]*\$/d" \
    -e "s|@APP_ID@|$app_id|g" -e "s|@APP@|$APP|g" -e "s|@DOMAIN@|$DOMAIN|g" -e "s|@ROOT@|$ROOT|g" \
    -e "s|@RUN_AS@|$RUN_AS|g" -e "s|@CERT@|$CERT|g" -e "s|@CERT_KEY@|$CERT_KEY|g" \
    -e "s|@WWW@|$WWW|g" -e "s|@IP@|$IP|g" -e "s|@IP_PORT@|$IP_PORT|g" -e "s|@IP_CERT@|$IP_CERT|g" \
    -e "s|@IP_CERT_KEY@|$IP_CERT_KEY|g" -e "s|@ACME_ROOT@|$ACME_ROOT|g" \
    -e "s|@NGINX_DIR@|$NGINX_DIR|g" "$1" >"$2"
  if grep -q '@[A-Z_]*@' "$2"; then
    fail "$1 names $(grep -o '@[A-Z_]*@' "$2" | head -n 1), a value deploy.sh does not know."
  fi
}

check_values() {
  local name value
  for name in APP DOMAIN ROOT RUN_AS CERT CERT_KEY; do
    eval "value=\$$name"
    [ -n "$value" ] || fail "$name is empty. Set it at the top of deploy/deploy.sh."
    case "$value" in
      *'|'* | *' '*) fail "$name is '$value': a value here has no space and no |." ;;
    esac
  done
  for name in WWW IP IP_PORT EMAIL ACME_ROOT LETSENCRYPT; do
    eval "value=\$$name"
    case "$value" in
      *'|'* | *' '*) fail "$name is '$value': a value here has no space and no |." ;;
    esac
  done
  case "$CERTS" in
    certbot | manual) ;;
    *) fail "CERTS is '$CERTS': give certbot (deploy.sh gets the certificates) or manual (CERT and CERT_KEY are yours)." ;;
  esac
  case "$IP" in
    '' | *[!0-9.]*) [ -z "$IP" ] || fail "IP is '$IP': give the server's public IPv4 address, such as 203.0.113.10." ;;
  esac
  case "$IP_PORT" in
    '') ;;
    *[!0-9]*) fail "IP_PORT is '$IP_PORT': give a port number, such as 8441." ;;
    *) [ "$IP_PORT" -gt 1024 ] && [ "$IP_PORT" -lt 65536 ] || fail "IP_PORT is $IP_PORT: give a port from 1025 to 65535." ;;
  esac
  case "$ROOT" in
    /*) ;;
    *) fail "ROOT is '$ROOT': give an absolute path, such as /srv/$APP." ;;
  esac
  case "$KEEP" in
    '' | *[!0-9]*) fail "KEEP is '$KEEP': give the number of releases to keep, 2 or more." ;;
  esac
  [ "$KEEP" -ge 2 ] || fail "KEEP is $KEEP: keep 2 or more releases, so there is one to roll back to."
}

preflight() {
  say "preflight"
  check_values
  need "$PYTHON" "Install Python 3.12 or later (python3 and python3-venv), or set DEPLOY_PYTHON."
  need nginx "Install nginx (apt install nginx)."
  need systemctl "This script runs units under systemd."
  need curl "Install curl: the health check asks the web process through its socket."
  if [ "$CERTS" = manual ]; then
    [ -r "$CERT" ] || fail "no certificate at $CERT. Get one first, for example
  sudo certbot certonly --nginx -d $DOMAIN
or set CERTS=certbot at the top of deploy/deploy.sh, and deploy.sh gets it."
    [ -r "$CERT_KEY" ] || fail "no certificate key at $CERT_KEY (see CERT_KEY at the top of deploy/deploy.sh)."
  else
    need "$CERTBOT" "Install certbot (apt install certbot), or set CERTS=manual with CERT and CERT_KEY. The certificate of the server's address needs certbot 5 or later (--ip-address)."
  fi
  if ! nginx -t >"$TMP/nginx-before.log" 2>&1; then
    cat "$TMP/nginx-before.log" >&2
    fail "nginx -t fails before this deploy changed anything. Fix that first: nothing was changed."
  fi
  echo "   nginx -t passes"
}

# The sites deploy.sh installed on this server: "<app> <root> <ip> <ip port> <redis db>"
# per line, "-" for none.
sites() {
  if [ -f "$SITES" ]; then
    cat "$SITES"
  fi
}

# other_ports: the ports the other sites here use (their lines in $SITES and the listen
# lines of the other vhosts in sites-enabled).
other_ports() {
  local file
  for file in "$NGINX_DIR"/sites-enabled/*; do
    [ -e "$file" ] || continue
    [ "$(basename "$file")" != "$APP.conf" ] || continue
    grep -oE '^[[:space:]]*listen[[:space:]]+[^;[:space:]]+' "$file" | sed -E 's/.*[^0-9]([0-9]+)$/\1/' || true
  done
  sites | awk -v app="$APP" '$1 != app && $4 != "-" {print $4}'
}

# site: this site's address and port on the server: IP and IP_PORT, else what $SITES holds
# for it, else (the port) the first one from 8441 no other site uses. Another site's port
# stops the run (C911).
site() {
  local own used
  own="$(sites | awk -v app="$APP" '$1 == app {print $3, $4}')"
  if [ -z "$IP" ] && [ -n "$own" ] && [ "${own% *}" != - ]; then
    IP="${own% *}"
  fi
  [ -n "$IP" ] || return 0
  used="$(other_ports | sort -u)"
  if [ -z "$IP_PORT" ] && [ -n "$own" ] && [ "${own#* }" != - ]; then
    IP_PORT="${own#* }"
  fi
  if [ -z "$IP_PORT" ]; then
    IP_PORT=8441
    while printf '%s\n' "$used" | grep -qxF "$IP_PORT"; do
      IP_PORT=$((IP_PORT + 1))
    done
  elif printf '%s\n' "$used" | grep -qxF "$IP_PORT"; then
    local free=8441
    while printf '%s\n' "$used" | grep -qxF "$free"; do
      free=$((free + 1))
    done
    fail "C911 port $IP_PORT on this server is another site's ($SITES, or a vhost in $NGINX_DIR/sites-enabled/). Give this site another one: DEPLOY_IP_PORT=$free (karni deploy vps --ip-port $free). Nothing was changed."
  fi
}

# free_redis: the first Redis database (0 to 15) no other site here uses. Empty when none.
free_redis() {
  local n=0 used
  used="$(sites | awk -v app="$APP" '$1 != app {print $5}')"
  while printf '%s\n' "$used" | grep -qxF "$n"; do
    n=$((n + 1))
  done
  if [ "$n" -le 15 ]; then
    printf '%s' "$n"
  fi
}

# register: this site's line in $SITES. Two sites on one Redis database would read each
# other's cache and run each other's tasks: that stops the run (C914).
register() {
  local db other
  db="$(envtool redis "$ROOT/shared/.env")"
  if [ -n "$db" ]; then
    other="$(sites | awk -v app="$APP" -v db="$db" '$1 != app && $5 == db {print $1}' | head -n 1)"
    if [ -n "$other" ]; then
      fail "C914 REDIS_URL in $ROOT/shared/.env names Redis database $db, which the site $other uses: they would share their cache and their tasks. Give this site its own (redis://127.0.0.1:6379/$(free_redis)), then deploy again."
    fi
  fi
  mkdir -p "$(dirname "$SITES")"
  {
    sites | awk -v app="$APP" '$1 != app'
    printf '%s %s %s %s %s\n' "$APP" "$ROOT" "${IP:--}" "${IP_PORT:--}" "${db:--}"
  } >"$TMP/sites"
  install -m 644 "$TMP/sites" "$SITES"
}

# envtool <command> <arguments>: reads and writes the server's .env (python3, no packages).
#   fill <env.example> <.env> <redis db>   the first .env, with new secrets; prints the
#                                          names still empty
#   redis <.env>                           REDIS_URL's database on this server, else nothing
#   sql <.env>                             the SQL that creates DATABASE_URL's role and
#                                          database on this server, else nothing
#   address <.env> <ip> <port> <file>      ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS with the
#                                          server's address
envtool() {
  "$PYTHON" - "$@" <<'PY'
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

HERE = {"", "localhost", "127.0.0.1", "::1"}


def read(path):
    values = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


def here(url):
    parts = urlsplit(url)
    return parts if url and (parts.hostname or "") in HERE else None


def literal(text):
    return "'" + text.replace("'", "''") + "'"


command, args = sys.argv[1], sys.argv[2:]
if command == "fill":
    example, target, db = args
    lines, empty = [], []
    for line in Path(example).read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and not line.startswith("#"):
            if key == "SECRET_KEY" and not value:
                value = secrets.token_urlsafe(50)
            elif key == "KARNI_ADMIN_PATH" and not value:
                value = f"staff-{secrets.token_hex(4)}/"
            elif key == "DATABASE_URL" and "<password>" in value:
                value = value.replace("<password>", secrets.token_hex(24))
            elif key == "REDIS_URL" and db and here(value):
                value = here(value)._replace(path=f"/{db}").geturl()
            if not value:
                empty.append(key)
            line = f"{key}={value}"
        lines.append(line)
    handle = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "w") as out:
        out.write("\n".join(lines) + "\n")
    print("\n".join(empty))
elif command == "redis":
    parts = here(read(args[0]).get("REDIS_URL", ""))
    if parts is not None:
        print(parts.path.strip("/") or "0")
elif command == "sql":
    url = read(args[0]).get("DATABASE_URL", "")
    parts = here(url)
    schemes = {"postgres", "postgresql", "pgsql", "postgis"}
    if parts is not None and parts.scheme in schemes and parts.username and parts.password:
        role, password = unquote(parts.username), unquote(parts.password)
        name = unquote(parts.path.lstrip("/")) or role
        if "<" not in password:
            print(
                f"SELECT format('CREATE ROLE %I LOGIN CREATEDB PASSWORD %L', {literal(role)}, "
                f"{literal(password)}) WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = "
                f"{literal(role)})\\gexec"
            )
            print(
                f"SELECT format('CREATE DATABASE %I OWNER %I', {literal(name)}, {literal(role)}) "
                f"WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = {literal(name)})\\gexec"
            )
elif command == "address":
    env, ip, port, target = args
    values = read(env)
    hosts = [h.strip() for h in values.get("ALLOWED_HOSTS", "").split(",") if h.strip()]
    origins = [o.strip() for o in values.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
    origin = f"https://{ip}:{port}"
    hosts += [] if ip in hosts else [ip]
    origins += [] if origin in origins else [origin]
    Path(target).write_text(
        "# deploy.sh writes this file at each deploy, after the .env, for the units: the .env's\n"
        "# hosts with the server's address, where the site answers until its domain points here.\n"
        f"ALLOWED_HOSTS={','.join(hosts)}\n"
        f"CSRF_TRUSTED_ORIGINS={','.join(origins)}\n"
    )
PY
}

as_postgres() {
  if as_root; then
    if command -v runuser >/dev/null 2>&1; then
      runuser -u postgres -- "$@"
    else
      sudo -u postgres -- "$@"
    fi
  else
    "$@"
  fi
}

# database: the PostgreSQL role and database DATABASE_URL names, when they are on this
# server and do not exist yet, with the URL's password. An existing one is left as it is.
database() {
  case "$CREATE_DATABASE" in
    no) return 0 ;;
    auto)
      if ! as_root; then
        echo "   not root: the role and database DATABASE_URL names are left to you (CREATE_DATABASE)"
        return 0
      fi
      ;;
  esac
  envtool sql "$ROOT/shared/.env" >"$TMP/database.sql"
  [ -s "$TMP/database.sql" ] || return 0
  if ! command -v psql >/dev/null 2>&1; then
    echo "   psql is not here: create the role and database DATABASE_URL names yourself (deploy/README.md)"
    return 0
  fi
  if ! as_postgres psql -X -q -v ON_ERROR_STOP=1 -d postgres <"$TMP/database.sql" >"$TMP/database.log" 2>&1; then
    cat "$TMP/database.log" >&2
    fail "C915 PostgreSQL did not create the role and database DATABASE_URL names in $ROOT/shared/.env (the error above). Check that PostgreSQL runs here, or create them yourself (deploy/README.md), then deploy again."
  fi
  echo "   PostgreSQL: the role and database of DATABASE_URL are there"
}

# modes: which parts of nginx.conf this server serves, from the certificates it has.
modes() {
  local name
  SERVE_DOMAIN=""
  SERVE_IP=""
  if [ -r "$CERT" ] && [ -r "$CERT_KEY" ]; then
    SERVE_DOMAIN=1
  fi
  if [ -n "$IP" ] && [ "$CERTS" = certbot ]; then
    name="ip-$(printf '%s' "$IP" | tr '.' '-')"
    IP_CERT="$LETSENCRYPT/live/$name/fullchain.pem"
    IP_CERT_KEY="$LETSENCRYPT/live/$name/privkey.pem"
    if [ -r "$IP_CERT" ] && [ -r "$IP_CERT_KEY" ]; then
      SERVE_IP=1
    fi
  fi
}

# acme_server: the port-80 server all sites here share (deploy/karni-acme.conf), installed
# by the first one, and never written over afterwards.
acme_server() {
  local available="$NGINX_DIR/sites-available/karni-acme.conf"
  local enabled="$NGINX_DIR/sites-enabled/karni-acme.conf"
  [ -z "$ACME_READY" ] || return 0
  ACME_READY=1
  mkdir -p "$ACME_ROOT/.well-known/acme-challenge"
  if [ "$ACME_SERVER" != yes ] || [ -L "$enabled" ]; then
    return 0
  fi
  [ -f "$SRC/deploy/karni-acme.conf" ] || fail "$SRC/deploy/karni-acme.conf is missing: run karni make deploy systemd-nginx --force in the project."
  mkdir -p "$NGINX_DIR/sites-available" "$NGINX_DIR/sites-enabled"
  render "$SRC/deploy/karni-acme.conf" "$TMP/karni-acme.conf"
  install -m 644 "$TMP/karni-acme.conf" "$available"
  ln -sfn "$available" "$enabled"
  if nginx -t >"$TMP/nginx-acme.log" 2>&1; then
    systemctl reload nginx
    echo "   port 80: the server Let's Encrypt asks, shared by the sites here, is installed"
    return 0
  fi
  cat "$TMP/nginx-acme.log" >&2
  rm -f "$enabled" "$available"
  fail "C910 nginx -t refused the shared port-80 server (the error above), so Let's Encrypt cannot reach this server, and it is taken out again. Another server is port 80's default, often the distribution's own: remove its link (sudo rm $NGINX_DIR/sites-enabled/default) and deploy again, or have it serve $ACME_ROOT at /.well-known/acme-challenge/ and set ACME_SERVER=no."
}

# certbot_get <name> <certbot arguments>: a certificate from Let's Encrypt, through the
# challenge files port 80 serves from $ACME_ROOT, kept as $LETSENCRYPT/live/<name>/.
# certbot's own timer renews it and reloads nginx.
certbot_get() {
  local name="$1" email=(--register-unsafely-without-email)
  shift
  if [ -n "$EMAIL" ]; then
    email=(--email "$EMAIL")
  fi
  if "$CERTBOT" certonly --webroot -w "$ACME_ROOT" --cert-name "$name" "$@" --non-interactive \
    --agree-tos "${email[@]}" --deploy-hook "systemctl reload nginx" >"$TMP/certbot.log" 2>&1; then
    return 0
  fi
  tail -n 5 "$TMP/certbot.log" | sed 's/^/     /' >&2
  return 1
}

# points_here: the domain (and www.) resolve to IP. Without an IP to compare, yes.
points_here() {
  local name
  [ -n "$IP" ] || return 0
  for name in "$DOMAIN" $WWW; do
    getent ahostsv4 "$name" 2>/dev/null | awk '{print $1}' | grep -qxF "$IP" || return 1
  done
}

# certificates: with CERTS=certbot, the server address's certificate, and the domain's once
# the domain points here. The site is served at whichever it has.
certificates() {
  say "certificates"
  modes
  if [ "$CERTS" = certbot ]; then
    if [ -n "$IP" ] && [ -z "$SERVE_IP" ]; then
      acme_server
      certbot_get "ip-$(printf '%s' "$IP" | tr '.' '-')" --ip-address "$IP" --preferred-profile shortlived \
        || fail "C913 Let's Encrypt gave no certificate for $IP (certbot's last lines above). Port 80 of $IP must reach this server's nginx, and certbot must be version 5 or later (--ip-address)."
      echo "   Let's Encrypt: a certificate for $IP"
    fi
    if [ -z "$SERVE_DOMAIN" ]; then
      case "$CERT" in
        "$LETSENCRYPT"/live/*/fullchain.pem) ;;
        *) fail "CERT is $CERT: with CERTS=certbot it is $LETSENCRYPT/live/<name>/fullchain.pem, where certbot keeps it." ;;
      esac
      if points_here; then
        acme_server
        if certbot_get "$(basename "$(dirname "$CERT")")" -d "$DOMAIN" ${WWW:+-d "$WWW"}; then
          echo "   Let's Encrypt: a certificate for $DOMAIN${WWW:+ and $WWW}"
        elif [ -n "$IP" ]; then
          echo "   Let's Encrypt gave no certificate for $DOMAIN yet: the site stays at https://$IP:$IP_PORT/"
        fi
      else
        echo "   $DOMAIN${WWW:+ and $WWW} do not point to $IP yet: the site is at https://$IP:$IP_PORT/ until they do, then deploy again"
      fi
    fi
    modes
  fi
  if [ -z "$SERVE_DOMAIN$SERVE_IP" ]; then
    fail "C912 there is no certificate for $DOMAIN ($CERT), and no server address to serve the site at until there is one. Point $DOMAIN to this server and deploy again, or give the server's address (DEPLOY_IP=<address>, which karni deploy vps gives), or set CERTS=manual with CERT and CERT_KEY."
  fi
  [ -z "$SERVE_DOMAIN" ] || echo "   $DOMAIN: $CERT"
  if [ -n "$SERVE_IP" ]; then
    echo "   https://$IP:$IP_PORT/: $IP_CERT"
  fi
}

# address_env: while the site answers at the server's address, $ROOT/shared/address.env adds
# the address to the .env's ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS for the units (they read
# it after the .env). Otherwise it is not there.
address_env() {
  if [ -z "$SERVE_IP" ]; then
    rm -f "$ROOT/shared/address.env"
    return 0
  fi
  envtool address "$ROOT/shared/.env" "$IP" "$IP_PORT" "$TMP/address.env"
  install -m 640 "$TMP/address.env" "$ROOT/shared/address.env"
  if as_root; then
    chown "root:$RUN_AS" "$ROOT/shared/address.env"
  fi
}

shared() {
  mkdir -p "$ROOT/releases" "$ROOT/shared/media" "$ROOT/shared/static" "$ROOT/shared/web" \
    "$ROOT/shared/installed" "$ROOT/shared/backups"
  if [ ! -e "$ROOT/shared/.env" ]; then
    [ -f "$SRC/deploy/env.example" ] || fail "$SRC/deploy/env.example is missing: run karni make deploy systemd-nginx in the project."
    (umask 077 && envtool fill "$SRC/deploy/env.example" "$ROOT/shared/.env" "$(free_redis)" >"$TMP/empty")
    if as_root; then
      chown "root:$RUN_AS" "$ROOT/shared/.env"
      chmod 640 "$ROOT/shared/.env"
    fi
    if grep -q . "$TMP/empty"; then
      fail "wrote $ROOT/shared/.env from deploy/env.example, with a new SECRET_KEY, admin path and database password. Fill in the values still empty there ($(grep . "$TMP/empty" | tr '\n' ' ' | sed 's/ $//')), then run deploy.sh again. It never writes over that file."
    fi
    echo "   wrote $ROOT/shared/.env from deploy/env.example, with a new SECRET_KEY, admin path and database password"
  else
    echo "   $ROOT/shared/.env is there, left as it is"
  fi
  if as_root; then
    chown -R "$RUN_AS:$RUN_AS" "$ROOT/shared/media" "$ROOT/shared/static" "$ROOT/shared/web"
    chown "$RUN_AS:$RUN_AS" "$ROOT/shared/backups"
    chmod 750 "$ROOT/shared/backups"
  fi
}

# Copies the project into a new release folder, without what never runs on the server:
# version control, virtual environments, local data and the .env files.
copy_source() {
  "$PYTHON" - "$SRC" "$1" <<'PY'
import shutil
import sys
from pathlib import Path

source, target = Path(sys.argv[1]), Path(sys.argv[2])
TOP = {".git", ".venv", "venv", "data", ".karni", "node_modules"}
ANYWHERE = {"__pycache__", "node_modules", ".pytest_cache", ".ruff_cache", ".mypy_cache"}


def ignore(folder: str, names: list[str]) -> list[str]:
    top = Path(folder) == source
    return [
        name
        for name in names
        if name in ANYWHERE
        or name.endswith(".pyc")
        or name == ".env"
        or name.startswith(".env.")
        or (top and name in TOP)
    ]


shutil.copytree(source, target, ignore=ignore, symlinks=True, dirs_exist_ok=True)
PY
}

{{games_functions}}{{publish_web}}build() {
  local id rev rel old
  [ -f "$SRC/manage.py" ] || fail "$SRC has no manage.py: run deploy/deploy.sh from the project's deploy/ folder."
  id="$(date -u +%Y%m%d%H%M%S)"
  rev=""
  if command -v git >/dev/null 2>&1 && git -C "$SRC" rev-parse --short HEAD >/dev/null 2>&1; then
    rev="$(git -C "$SRC" rev-parse --short HEAD)"
    id="$id-$rev"
  elif [ -n "$REVISION" ]; then
    case "$REVISION" in
      *[!0-9a-f]*) fail "REVISION is '$REVISION': give a git revision, such as 3f2a91c." ;;
    esac
    id="$id-$REVISION"
  fi
  rel="$ROOT/releases/$id"
  [ ! -e "$rel" ] || fail "release $id exists already. Wait a second and run deploy.sh again."
  for old in $(release_folders all); do
    if [ ! -f "$ROOT/releases/$old/.built" ]; then
      rm -rf "${ROOT:?}/releases/$old"
      echo "   removed $old, whose build stopped half way"
    fi
  done
  say "release $id"
  mkdir -p "$rel"
  copy_source "$rel"
  printf '%s\n' "$id" >"$rel/REVISION"
  echo "   copied $SRC"

  say "python environment"
  "$PYTHON" -m venv "$rel/.venv"
  "$rel/.venv/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip
  "$rel/.venv/bin/python" -m pip install --quiet --disable-pip-version-check "$rel"
  ln -s "$ROOT/shared/.env" "$rel/.env"
  echo "   installed the project's dependencies into $rel/.venv"

  say "deploy checks, migrations, static files"
  manage "$rel" karni_check --deploy --no-cache
  manage "$rel" migrate --noinput
  manage "$rel" collectstatic --noinput -v 0
{{seed_step}}{{games_step}}  publish_web "$rel"
  touch "$rel/.built"
  RELEASE="$id"
}

install_units() {
  local release="$1" unit template target changed=""
  mkdir -p "$SYSTEMD_DIR"
  for unit in $UNITS; do
    template="$release/deploy/$unit.service"
    [ -f "$template" ] || fail "$template is missing: run karni make deploy systemd-nginx --force in the project."
    target="$SYSTEMD_DIR/$APP-$unit.service"
    render "$template" "$TMP/$unit.service"
    if ! cmp -s "$TMP/$unit.service" "$target"; then
      install -m 644 "$TMP/$unit.service" "$target"
      changed=1
    fi
    remember "$TMP/$unit.service" "$APP-$unit.service"
  done
  local timer kind
  for timer in $TIMERS; do
    for kind in service timer; do
      template="$release/deploy/$timer.$kind"
      [ -f "$template" ] || fail "$template is missing: run karni make deploy systemd-nginx --force in the project."
      target="$SYSTEMD_DIR/$APP-$timer.$kind"
      render "$template" "$TMP/$timer.$kind"
      if ! cmp -s "$TMP/$timer.$kind" "$target"; then
        install -m 644 "$TMP/$timer.$kind" "$target"
        changed=1
      fi
      remember "$TMP/$timer.$kind" "$APP-$timer.$kind"
    done
  done
  if [ -n "$changed" ]; then
    systemctl daemon-reload
  fi
  for unit in $UNITS; do
    systemctl enable --quiet "$APP-$unit.service"
  done
  for timer in $TIMERS; do
    systemctl enable --quiet --now "$APP-$timer.timer"
  done
}

healthy() {
  local tries=0
  while [ "$tries" -lt "$HEALTH_TRIES" ]; do
    code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 --unix-socket "$SOCKET" \
      -H "Host: $DOMAIN" -H "X-Forwarded-Proto: https" "http://localhost$HEALTH_PATH" || true)"
    [ "$code" = 200 ] && return 0
    tries=$((tries + 1))
    sleep 1
  done
  return 1
}

install_vhost() {
  local release="$1" available enabled snippet backup="" snippet_backup="" was_enabled="" outcome
  available="$NGINX_DIR/sites-available/$APP.conf"
  enabled="$NGINX_DIR/sites-enabled/$APP.conf"
  snippet="$NGINX_DIR/snippets/$APP-locations.conf"
  render "$release/deploy/nginx.conf" "$TMP/nginx.conf"
  render "$release/deploy/nginx-locations.conf" "$TMP/nginx-locations.conf"
  if [ -L "$enabled" ] && cmp -s "$TMP/nginx.conf" "$available" \
    && cmp -s "$TMP/nginx-locations.conf" "$snippet"; then
    remember "$TMP/nginx.conf" "$APP.conf"
    remember "$TMP/nginx-locations.conf" "$APP-locations.conf"
    echo "   nginx: the vhost is unchanged"
    return 0
  fi
  mkdir -p "$NGINX_DIR/sites-available" "$NGINX_DIR/sites-enabled" "$NGINX_DIR/snippets"
  if [ -f "$available" ]; then
    backup="$TMP/nginx.conf.before"
    cp "$available" "$backup"
  fi
  if [ -f "$snippet" ]; then
    snippet_backup="$TMP/nginx-locations.conf.before"
    cp "$snippet" "$snippet_backup"
  fi
  if [ -L "$enabled" ]; then
    was_enabled=1
  fi
  install -m 644 "$TMP/nginx-locations.conf" "$snippet"
  install -m 644 "$TMP/nginx.conf" "$available"
  ln -sfn "$available" "$enabled"
  if nginx -t >"$TMP/nginx-test.log" 2>&1; then
    systemctl reload nginx
    remember "$TMP/nginx.conf" "$APP.conf"
    remember "$TMP/nginx-locations.conf" "$APP-locations.conf"
    echo "   nginx: vhost installed, nginx -t passed, nginx reloaded"
    return 0
  fi
  cat "$TMP/nginx-test.log" >&2
  if [ -n "$snippet_backup" ]; then
    install -m 644 "$snippet_backup" "$snippet"
  else
    rm -f "$snippet"
  fi
  if [ -n "$backup" ] && [ -n "$was_enabled" ]; then
    install -m 644 "$backup" "$available"
    outcome="the previous vhost is back in place"
  else
    rm -f "$enabled"
    if [ -n "$backup" ]; then
      install -m 644 "$backup" "$available"
    fi
    outcome="the vhost is unhooked (its link in sites-enabled is removed)"
  fi
  if nginx -t >/dev/null 2>&1; then
    outcome="$outcome, and nginx -t passes again, so the other sites keep working"
  else
    outcome="$outcome, but nginx -t still fails, for a reason outside this site"
  fi
  fail "nginx -t refused deploy/nginx.conf: $outcome. nginx was not reloaded, and the app runs the new release."
}

# The files deploy.sh installs, one per line: "<template in deploy/> <target> <record name>".
installed_files() {
  local unit kind
  for unit in $UNITS; do
    printf '%s %s %s\n' "$unit.service" "$SYSTEMD_DIR/$APP-$unit.service" "$APP-$unit.service"
  done
  for unit in $TIMERS; do
    for kind in service timer; do
      printf '%s %s %s\n' "$unit.$kind" "$SYSTEMD_DIR/$APP-$unit.$kind" "$APP-$unit.$kind"
    done
  done
  printf '%s %s %s\n' nginx.conf "$NGINX_DIR/sites-available/$APP.conf" "$APP.conf"
  printf '%s %s %s\n' nginx-locations.conf "$NGINX_DIR/snippets/$APP-locations.conf" "$APP-locations.conf"
}

# remember <file> <record name>: the copy of what this deploy installed, which the next one
# compares the server's file with.
remember() {
  mkdir -p "$ROOT/shared/installed"
  if ! cmp -s "$1" "$ROOT/shared/installed/$2"; then
    install -m 644 "$1" "$ROOT/shared/installed/$2"
  fi
}

# drift <release dir> [report]: each installed file that differs both from what the last
# deploy installed and from what <release dir>/deploy/ writes now, that is a change made
# on this server by hand, with its diff. With `report`, every file's state. Returns 1 when
# one was changed by hand. Before the first record, the current release's deploy/ files
# stand for what the last deploy installed.
drift() {
  local dir="$1" mode="${2:-}" template target name record new found=0
  while read -r template target name; do
    [ -f "$dir/deploy/$template" ] || continue
    if [ ! -f "$target" ]; then
      [ "$mode" = report ] && echo "   new:       $target"
      continue
    fi
    new="$TMP/drift.$name"
    render "$dir/deploy/$template" "$new"
    record="$ROOT/shared/installed/$name"
    if [ ! -f "$record" ] && [ -f "$ROOT/current/deploy/$template" ]; then
      record="$TMP/drift.$name.current"
      render "$ROOT/current/deploy/$template" "$record"
    fi
    if cmp -s "$target" "$new"; then
      [ "$mode" = report ] && echo "   unchanged: $target"
    elif [ -f "$record" ] && cmp -s "$target" "$record"; then
      [ "$mode" = report ] && echo "   to update: $target (deploy/$template changed)"
    else
      found=1
      echo "   changed on this server by hand: $target"
      echo "   (- what deploy/$template writes, + what the server has)"
      diff -u "$new" "$target" | tail -n +3 | sed 's/^/     /' || true
    fi
  done < <(installed_files)
  return "$found"
}

# guard <release dir>: stop before anything changes when a file the deploy writes was
# changed on this server by hand, unless --force, which keeps the server's copy.
guard() {
  local dir="$1" template target name kept
  if drift "$dir" >"$TMP/drift.log"; then
    return 0
  fi
  cat "$TMP/drift.log" >&2
  if [ -z "$FORCE" ]; then
    fail "C900 a file deploy.sh installs was changed on this server by hand, and this deploy would undo it (the diff above). Put the change into deploy/ and deploy again, or run deploy.sh --force to replace it (the server's copy is kept in $ROOT/shared/installed/). Nothing was changed."
  fi
  while read -r template target name; do
    [ -f "$target" ] || continue
    if ! cmp -s "$target" "$TMP/drift.$name" && ! cmp -s "$target" "$ROOT/shared/installed/$name"; then
      kept="$ROOT/shared/installed/$name.by-hand.$(date -u +%Y%m%d%H%M%S)"
      cp "$target" "$kept"
    fi
  done < <(installed_files)
  echo "   --force: the server's copies are kept in $ROOT/shared/installed/ (*.by-hand.*)"
}

# activate <release id>: point current at it, install its units and vhost, restart.
activate() {
  local id="$1" rel
  rel="$ROOT/releases/$id"
  say "switching to $id"
  ln -sfn "releases/$id" "$ROOT/current.next"
  "$PYTHON" -c 'import os, sys; os.replace(sys.argv[1], sys.argv[2])' "$ROOT/current.next" "$ROOT/current"
  install_units "$rel"
  local unit
  for unit in $UNITS; do
    systemctl restart "$APP-$unit.service"
  done
  if ! healthy; then
    if command -v journalctl >/dev/null 2>&1; then
      journalctl -u "$APP-web.service" -n 40 --no-pager >&2 || true
    fi
    local back="There is no earlier release to go back to." good
    good="$(last_good)"
    if [ -n "$good" ]; then
      back="sudo deploy/deploy.sh --rollback switches back to $good."
    fi
    fail "the web process did not answer $HEALTH_PATH with 200 (last answer: ${code:-none}). $back"
  fi
  touch "$rel/.live"
  echo "   $APP-web answers $HEALTH_PATH with 200"
  say "nginx"
  install_vhost "$rel"
}

prune() {
  local count excess old cur good
  cur="$(current)"
  good="$(last_good)"
  count="$(releases | wc -l | tr -d ' ')"
  excess=$((count - KEEP))
  [ "$excess" -gt 0 ] || return 0
  say "keeping the newest $KEEP releases"
  for old in $(releases | head -n "$excess"); do
    if [ "$old" = "$cur" ] || [ "$old" = "$good" ]; then
      continue
    fi
    rm -rf "${ROOT:?}/releases/$old"
    echo "   removed release $old"
  done
}

list() {
  local cur id
  cur="$(current)"
  if [ -z "$(releases)" ]; then
    echo "No releases in $ROOT/releases yet."
    return 0
  fi
  for id in $(releases); do
    if [ "$id" = "$cur" ]; then
      echo "* $id (current)"
    elif [ -f "$ROOT/releases/$id/.live" ]; then
      echo "  $id"
    else
      echo "  $id (never answered its health check)"
    fi
  done
}

rollback() {
  local target="${1:-}" cur
  cur="$(current)"
  [ -n "$cur" ] || fail "no current release in $ROOT: nothing to roll back."
  if [ -z "$target" ]; then
    target="$(last_good)"
    [ -n "$target" ] || fail "no release before $cur answered its health check: nothing to roll back to (deploy.sh --list shows the releases)."
  fi
  [ -f "$ROOT/releases/$target/.built" ] || fail "no release $target in $ROOT/releases (deploy.sh --list shows them)."
  [ "$target" != "$cur" ] || fail "$target is the current release already."
  guard "$ROOT/releases/$target"
  say "rolling back from $cur to $target"
  manage "$ROOT/releases/$target" collectstatic --noinput -v 0
  if ! publish_web "$ROOT/releases/$target"; then
    echo "   $target cannot publish the web files: the ones in $ROOT/shared/web/ stay"
  fi
  activate "$target"
  say "rolled back to $target"
  echo "Migrations that $cur applied stay in the database. If $target cannot run with them,"
  echo "reverse them with $cur's code first (manage.py migrate <app> <migration>), then roll back."
}

# backups <karni_backup arguments>: manage.py karni_backup in the running release, with the
# server's .env and $ROOT/shared/backups unless the .env names another folder.
backups() {
  local cur
  cur="$(current)"
  [ -n "$cur" ] || fail "no current release in $ROOT: deploy first."
  (cd "$ROOT/current" && as_user env KARNI_BACKUP_DIR="${KARNI_BACKUP_DIR:-$ROOT/shared/backups}" \
    ./.venv/bin/python manage.py karni_backup "$@")
}

# restore <name>: backup <name> (in $ROOT/shared/backups, or off the server) put back over
# this site's database and uploads, with the units stopped, then the migrations of the
# running release. karni deploy move runs it on the new server.
restore() {
  local name="${1:-}" unit
  [ -n "$name" ] || fail "--restore needs a backup's name (karni backup list shows them), or latest."
  [ -n "$(current)" ] || fail "no current release in $ROOT: deploy first, then restore."
  say "restoring $name over $APP"
  for unit in $UNITS; do
    systemctl stop "$APP-$unit.service"
  done
  if ! backups restore "$name" --clean --media-root "$ROOT/shared/media"; then
    for unit in $UNITS; do
      systemctl start "$APP-$unit.service"
    done
    fail "the restore of $name failed (above, E521): the units run again on the database as it is."
  fi
  manage "$ROOT/current" migrate --noinput
  for unit in $UNITS; do
    systemctl start "$APP-$unit.service"
  done
  healthy || fail "the web process did not answer $HEALTH_PATH with 200 after the restore (last answer: ${code:-none})."
  say "restored $name"
}

check() {
  check_values
  site
  modes
  say "the server's files against deploy/"
  if drift "$SRC" report; then
    echo "   no file was changed on this server by hand"
    return 0
  fi
  echo "C900 a deploy would stop here: put each change above into deploy/, or deploy with --force." >&2
  return 1
}

main() {
  if [ "${1:-}" = --force ]; then
    FORCE=1
    shift
  fi
  case "${1:-}" in
    "")
      preflight
      lock
      site
      shared
      modes
      guard "$SRC"
      register
      database
      certificates
      address_env
      build
      activate "$RELEASE"
      prune
      say "deployed $RELEASE"
      if [ -n "$SERVE_DOMAIN" ]; then
        echo "https://$DOMAIN/"
      else
        echo "https://$IP:$IP_PORT/"
      fi
      ;;
    --rollback)
      preflight
      lock
      site
      modes
      rollback "${2:-}"
      ;;
    --restore)
      lock
      site
      restore "${2:-}"
      ;;
    --list)
      list
      ;;
    --check)
      check
      ;;
    --backup)
      backups run
      ;;
    --restore-check)
      shift
      backups restore-check "$@"
      ;;
    -h | --help)
      usage
      ;;
    *)
      usage >&2
      exit 2
      ;;
  esac
}

main "$@"
