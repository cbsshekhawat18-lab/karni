"""Experimental. ``karni deploy vps`` and ``karni deploy move``: a site on a server of its own
or shared.

Both run ``deploy/deploy.sh`` (``karni make deploy systemd-nginx``) on the server over ssh,
so the server's setup has one description, the project's ``deploy/`` folder:

* ``vps HOST`` copies the project to ``<root>/incoming/<time>/`` on the server (a tar
  stream over ssh, :mod:`karni_cli.pack`, without version control, virtual environments,
  local data or ``.env`` files),
  runs its ``deploy.sh`` as root with the server's address, and removes the copy. With a
  domain that does not point to the server yet, the site answers at
  ``https://<address>:<port>/``, and the next run after the domain points there serves
  the domain.
* ``move FROM TO`` backs the site up on FROM (``deploy.sh --backup``), copies that backup
  and the site's ``.env`` to TO (so its secret key and admin path stay), deploys there
  and restores the backup (``deploy.sh --restore``). FROM keeps running until you stop it.

Override / escape hatch: ``--print`` shows every command instead of running it, the
module's :func:`shell` is the one place commands run (a test replaces it), and every step
on the server is deploy.sh's, which is the project's to edit.
"""

from __future__ import annotations

import re
import shlex
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import typer

from karni_cli.project import CliError, require_project
from karni_cli.remote import Printer, Runner, Server, Shell, valid_host

__all__ = ["deploy_app", "move", "ship_and_deploy", "vps"]

deploy_app = typer.Typer(
    help="Run the project on a server over ssh, with deploy/ (karni make deploy systemd-nginx).",
    no_args_is_help=True,
)

_VALUE = re.compile(r'^(?P<name>[A-Z_]+)="\$\{DEPLOY_(?P=name):-(?P<value>[^}]*)\}"$', re.MULTILINE)
_BACKUP = re.compile(r"backup (\d{8}T\d{6}Z) written")


def shell(print_only: bool) -> Shell:
    """Where the commands run: this machine, or the terminal only (``--print``)."""
    return Printer() if print_only else Runner()


@dataclass(frozen=True)
class Site:
    """The project's deploy/: the app's name and folder on the server, from deploy.sh."""

    project: Path
    app: str
    root: str

    @property
    def script(self) -> str:
        return f"{self.root}/current/deploy/deploy.sh"


def site() -> Site:
    """The project's site, from the values at the top of deploy/deploy.sh, else ``C916``."""
    project = require_project()
    script = project / "deploy" / "deploy.sh"
    if not script.is_file():
        raise CliError(
            "This project has no deploy/deploy.sh: run karni make deploy systemd-nginx "
            "--domain <domain> first, commit deploy/, then deploy again.",
            code="C916",
        )
    values = {m["name"]: m["value"] for m in _VALUE.finditer(script.read_text(encoding="utf-8"))}
    app, root = values.get("APP", ""), values.get("ROOT", "")
    if not app or not root.startswith("/"):
        raise CliError(
            "deploy/deploy.sh names no APP or no absolute ROOT at its top: run karni make "
            "deploy systemd-nginx --force, or set them there.",
            code="C916",
        )
    return Site(project, app, root)


def _server(host: str, key: str | None) -> Server:
    if not valid_host(host):
        raise CliError(
            f"{host!r} is not a server: give user@host, such as root@203.0.113.10.",
            code="C106",
        )
    return Server(host.strip(), key or "")


def _step(status: int, what: str, host: str) -> None:
    if status != 0:
        raise CliError(
            f"{what} on {host} failed (exit status {status}, its output is above).",
            code="C917",
        )


def _revision(sh: Shell, project: Path) -> str:
    if not (project / ".git").exists():
        return ""
    status, out = sh.capture(["git", "-C", str(project), "rev-parse", "--short", "HEAD"])
    found = out.strip()
    return found if status == 0 and re.fullmatch(r"[0-9a-f]{4,40}", found) else ""


def ship_and_deploy(
    sh: Shell,
    where: Site,
    server: Server,
    *,
    ip: str = "",
    ip_port: int | None = None,
    check: bool = False,
    now: datetime | None = None,
) -> int:
    """Copy the project to the server, run its deploy.sh there, remove the copy.

    Returns deploy.sh's exit status (its own message and code say why it stopped).
    """
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%d%H%M%S")
    incoming = f"{where.root}/incoming/{stamp}"
    # The project as a tar stream, without what never goes to a server (karni_cli.pack).
    source = [sys.executable, "-m", "karni_cli.pack", str(where.project)]
    unpack = f"mkdir -p {shlex.quote(incoming)} && tar -xf - -C {shlex.quote(incoming)}"
    _step(sh.pipe(source, server.ssh(server.sudo(unpack))), "Copying the project", server.host)
    values = []
    if ip or server.ip:
        values.append(f"DEPLOY_IP={ip or server.ip}")
    if ip_port is not None:
        values.append(f"DEPLOY_IP_PORT={ip_port}")
    revision = _revision(sh, where.project)
    if revision:
        values.append(f"DEPLOY_REVISION={revision}")
    run = " ".join(
        ["env", *values, "bash", shlex.quote(f"{incoming}/deploy/deploy.sh")]
        + (["--check"] if check else [])
    )
    status = sh.run(server.ssh(server.sudo(run)))
    sh.run(server.ssh(server.sudo(f"rm -rf {shlex.quote(incoming)}")))
    return status


@deploy_app.command("vps")
def vps(
    host: str = typer.Argument(..., help="The server: user@host, such as root@203.0.113.10."),
    ip: str | None = typer.Option(
        None, "--ip", help="The server's public IPv4 address (default: HOST's, when an address)."
    ),
    ip_port: int | None = typer.Option(
        None,
        "--ip-port",
        help="The site's port on that address (default: the one it had, else the first "
        "free one from 8441).",
    ),
    key: str | None = typer.Option(None, "--key", help="The ssh key (ssh -i)."),
    check: bool = typer.Option(
        False, "--check", help="Compare the server's files with deploy/ only (deploy.sh --check)."
    ),
    print_only: bool = typer.Option(
        False, "--print", help="Print each command instead of running it."
    ),
) -> None:
    """Deploy this project to a server over ssh, beside any other sites there.

    It copies the project to the server (without .git, virtual environments,
    local data or .env files) and runs deploy/deploy.sh there as root: a new
    release, the site's own database, units and nginx vhost, and the
    certificates from Let's Encrypt. Until the domain points to the server,
    the site answers at https://<address>:<port>/, each site on its own port.
    Run it again once the domain points there, and the domain is served, with
    www. sent to it. The user must be root, or may run sudo without a password.
    Run `karni make deploy systemd-nginx` first.

    Example: karni deploy vps root@203.0.113.10
    """
    where = site()
    server = _server(host, key)
    status = ship_and_deploy(
        shell(print_only), where, server, ip=ip or "", ip_port=ip_port, check=check
    )
    raise typer.Exit(status)


@deploy_app.command("move")
def move(
    source: str = typer.Argument(..., help="The server the site runs on now: user@host."),
    target: str = typer.Argument(..., help="The server it moves to: user@host."),
    ip: str | None = typer.Option(
        None, "--ip", help="The new server's public IPv4 address (default: TARGET's)."
    ),
    ip_port: int | None = typer.Option(
        None, "--ip-port", help="The site's port on the new server's address."
    ),
    key: str | None = typer.Option(None, "--key", help="The ssh key for both servers."),
    print_only: bool = typer.Option(
        False, "--print", help="Print each command instead of running it."
    ),
) -> None:
    """Move this site to another server with its database, uploads and .env.

    It backs the site up on SOURCE (deploy.sh --backup), copies that backup
    and the site's .env to TARGET, so the secret key, the admin path and the
    database password stay, deploys there with karni deploy vps, and restores
    the backup over the new database and uploads (deploy.sh --restore). Until
    the domain points to TARGET, the site there answers at its address on its
    own port. SOURCE is not changed and keeps running.

    Example: karni deploy move root@203.0.113.10 root@198.51.100.20
    """
    where = site()
    old, new = _server(source, key), _server(target, key)
    sh = shell(print_only)
    printing = isinstance(sh, Printer)
    shared = f"{where.root}/shared"
    status, _ = sh.capture(new.ssh(new.sudo(f"test ! -e {shlex.quote(shared + '/.env')}")))
    if status != 0:
        raise CliError(
            f"{new.host} has {where.app} already ({shared}/.env is there): karni deploy "
            "move copies nothing over a site that runs.",
            code="C919",
        )
    status, out = sh.capture(old.ssh(old.sudo(f"{shlex.quote(where.script)} --backup")))
    names = _BACKUP.findall(out)
    if printing:
        names = names or ["<backup>"]
    if status != 0 or not names:
        raise CliError(
            f"{old.host} made no backup of {where.app} (deploy.sh --backup, its output is "
            "above). Nothing was copied.",
            code="C918",
        )
    name = names[-1]
    pack = f"tar -C {shlex.quote(shared)} -cf - .env {shlex.quote('backups/' + name)}"
    unpack = f"mkdir -p {shlex.quote(shared)} && tar -xf - -C {shlex.quote(shared)}"
    _step(
        sh.pipe(old.ssh(old.sudo(pack)), new.ssh(new.sudo(unpack))),
        f"Copying the backup {name} and the .env to {new.host}",
        old.host,
    )
    status = ship_and_deploy(sh, where, new, ip=ip or "", ip_port=ip_port)
    if status != 0:
        raise typer.Exit(status)
    status = sh.run(new.ssh(new.sudo(f"{shlex.quote(where.script)} --restore {name}")))
    if status != 0:
        raise typer.Exit(status)
    if not printing:
        typer.echo(
            f"\n{where.app} runs on {new.host} with the backup {name} of {old.host}.\n"
            f"Point its domain to {new.address}, then run karni deploy vps {new.host} again "
            f"for the domain's certificate.\n{old.host} still runs it: once the domain points "
            f"to {new.address}, stop it there (sudo systemctl disable --now '{where.app}-*')."
        )
