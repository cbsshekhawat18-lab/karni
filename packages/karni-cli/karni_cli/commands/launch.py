"""``karni launch --domain example.org``: run the site launch checklist, then open the site.

:mod:`karni_cli.launch` holds the checks and the file changes.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping
from pathlib import Path

import typer

from karni_cli import launch as launch_mod
from karni_cli import project as project_mod
from karni_cli.project import CliError, require_project


def _domain(value: str) -> str:
    domain = value.strip().lower().removeprefix("https://").removeprefix("http://").rstrip("/")
    if not domain or "/" in domain or " " in domain or "." not in domain:
        raise CliError(f"--domain {value!r} is not a domain: write example.org.", code="C891")
    return domain.removeprefix("www.")


def _manage(project: Path, docker: bool | None, service: str) -> launch_mod.Manage:
    mode = project_mod.resolve_execution(project, docker, service)

    def manage(args: list[str], values: Mapping[str, str]) -> subprocess.CompletedProcess[str]:
        cmd = project_mod.python_command(
            project, ["manage.py", *args], docker=mode == "docker", service=service
        )
        if mode == "docker":
            # The container has the server's environment. Only what the launch writes is
            # added, so no secret of the file shows in the process list.
            at = cmd.index("exec") + 1
            added = [part for key in launch_mod.WRITES for part in ("-e", f"{key}={values[key]}")]
            return project_mod.run_process(cmd[:at] + added + cmd[at:], cwd=project, capture=True)
        env = {**os.environ, **values}
        return project_mod.run_process(cmd, cwd=project, capture=True, env=env)

    return manage


def launch(
    domain: str = typer.Option("", "--domain", help="The site's domain: example.org."),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="List what is missing and what would be written. Nothing changes."
    ),
    env_file: Path | None = typer.Option(
        None, "--env-file", help="The server's environment file (default .env.prod, else .env)."
    ),
    undo: bool = typer.Option(
        False, "--undo", help="Put back the values the last launch changed in the file."
    ),
    docker: bool | None = typer.Option(None, "--docker/--no-docker"),
    service: str = typer.Option("django", "--service", envvar="KARNI_COMPOSE_SERVICE"),
) -> None:
    """Check a public site before launch, then let search engines in.

    It runs the site launch checklist (docs/site-launch.md): the environment file, the
    hosts and DNS, the certificate of the domain and its www name, the live robots.txt and
    sitemap, settings that would override the launch, `karni check --deploy`, and the
    site's own checks (form email, robots.txt and the sitemap as launched, placeholder
    text, empty details). When nothing is missing it writes KARNI_SITE_ALLOW_INDEXING=True,
    SECURE_HSTS_SECONDS=31536000 and KARNI_SITE_URL in the environment file. It never
    restarts or deploys anything. --undo puts the previous values back.
    """
    project = require_project()
    path = (env_file if env_file is not None else launch_mod.default_env_file(project)).resolve()
    if undo:
        try:
            restored, kept = launch_mod.undo(project, path)
        except LookupError as exc:
            raise CliError(str(exc).capitalize(), code="C896") from exc
        for key, value in restored.items():
            typer.echo(f"{key}: {'removed' if value is None else 'back to ' + value}")
        if kept:
            typer.echo(f"left as they are, changed since the launch: {', '.join(kept)}")
        typer.echo(f"undone in {path}. Restart the site so it reads the file again.")
        return
    if not domain:
        raise CliError("karni launch needs --domain example.org.", code="C891")
    name = _domain(domain)
    try:
        outcome = launch_mod.run(
            project,
            name,
            env_file=path,
            network=launch_mod.SocketNetwork(),
            manage=_manage(project, docker, service),
            dry_run=dry_run,
        )
    except OSError as exc:  # the file is the server's: another user may own it
        raise CliError(f"{path} cannot be read or written: {exc}.", code="C891") from exc
    for missing in outcome.missing:
        typer.echo(missing.line())
    shown = ", ".join(f"{k}={v}" for k, v in outcome.written.items())
    if dry_run:
        typer.echo(
            f"would write in {path.name}: {shown}" if shown else f"{path.name} is launched already."
        )
        typer.echo(
            f"dry run: {len(outcome.missing)} thing(s) missing before launch at {name}. "
            "Nothing changed."
        )
        raise typer.Exit(1 if outcome.missing else 0)
    if outcome.missing:
        raise CliError(
            f"{len(outcome.missing)} thing(s) missing before launch at {name}, listed above. "
            "Nothing changed.",
            code="C890",
        )
    if not outcome.written:
        typer.echo(f"{path.name} is launched already: nothing to write.")
        return
    typer.echo(f"wrote in {path.name}: {shown}")
    typer.echo(
        "Restart the site so it reads them (the deploy you use, or "
        "`docker compose -f docker-compose.prod.yml --env-file .env.prod up -d`). "
        "`karni launch --undo` puts the previous values back."
    )
