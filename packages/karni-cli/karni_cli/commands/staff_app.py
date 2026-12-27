"""Experimental. ``karni add staff-app``: the staff app for a project made without one.

``karni new --no-staff-app`` (or a site made before the staff app existed)
leaves ``frontend/`` out. Adding it later writes what ``karni new`` would have
written, in place:

* ``frontend/``, rendered from the project template with the project's name
  and @karni/ui spec (a local checkout or the npm range, as ``karni new``);
* the ``frontend`` service and its ``node_modules`` volume in
  ``docker-compose.yml``;
* the design's theme: ``KARNI_THEME_CSS = "karni-theme.css"`` (the admin's
  file while there was no staff app) moves to ``frontend/src/karni-theme.css``,
  the default both the staff app and the admin read;
* ``docker-compose.prod.yml``, ``Caddyfile`` and ``.env.prod.example`` serve
  the app at ``/app/``, when they are still what ``karni new`` wrote;
* the site's logo, name and favicon on the app (:mod:`karni_cli.staffbrand`);
* a complete ``package-lock.json`` (:func:`karni_cli.scaffold.lock_frontend`);
* AGENTS.md, which then names the staff app.

It does not change how people sign in. A site made by Karni 0.8.0 or later
signs in with the admin's session (``KARNI_AUTH_MODE=session``), so one
sign-in serves the admin and the app. An older site keeps ``jwt``, and the
command says how to opt in (:func:`sign_in_line`).

It runs again safely: a project that has ``frontend/package.json`` is left
as it is.

Override / escape hatch: every file it writes is the project's own. Change
any of them, or write ``frontend/`` yourself from a ``karni new`` project.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Final

import typer

from karni_cli import scaffold, staffbrand
from karni_cli.project import CliError, require_project

#: The names ``karni add`` takes for it.
NAMES: Final = frozenset({"staff-app", "staff_app"})
COMPOSE: Final = "docker-compose.yml"
SETTINGS: Final = "config/settings.py"
ROOT_THEME: Final = "karni-theme.css"
APP_THEME: Final = "frontend/src/karni-theme.css"
#: The block the template writes for a project without a staff app.
_THEME_BLOCK = re.compile(
    r"\n*# No staff app \(frontend/\): the admin wears the design's colours and fonts from\n"
    r"(?:#.*\n)*"
    r'KARNI_THEME_CSS = "karni-theme\.css"\n'
)
_SESSION_DEFAULT = re.compile(
    r'^KARNI_AUTH_MODE\s*=\s*os\.environ\.get\(\s*"KARNI_AUTH_MODE"\s*,\s*"session"\s*\)',
    re.MULTILINE,
)
_DESCRIPTION = re.compile(r"^(?P<name>.+), a Karni project\.$")


def _project_facts(project: Path) -> tuple[str, str, str]:
    """The project's name, slug and kind, as ``karni new`` recorded them in pyproject.toml."""
    from karni_cli import kinds

    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    data = tomllib.loads(text).get("project", {})
    slug = str(data.get("name") or project.name)
    found = _DESCRIPTION.match(str(data.get("description") or ""))
    name = found["name"] if found else slug.replace("_", " ").title()
    return name, slug, kinds.recorded_kind(text) or "site"


def _render(project: Path, workdir: Path) -> tuple[Path, str]:
    """The template rendered for ``project`` under ``workdir``; the folder and the UI spec."""
    from cookiecutter.main import cookiecutter  # lazy: heavy import

    from karni_cli.commands.new import prepare_ui_source

    name, slug, kind = _project_facts(project)
    source = scaffold.resolve_ui_source_for(project)
    if source is not None:
        prepare_ui_source(source)
    spec = scaffold.ui_spec(source, project)
    cookiecutter(
        str(scaffold.resolve_template()),
        no_input=True,
        extra_context={
            "project_name": name,
            "project_slug": slug,
            "karni_ui": spec,
            "karni_ui_mount": scaffold.ui_mount_target(spec),
            "kind": kind,
            "staff_app": "yes",
        },
        output_dir=str(workdir),
    )
    return workdir / slug, spec


def _block(text: str, head: str) -> list[str] | None:
    """The lines of the top-level compose service ``head`` (``  frontend:``), or ``None``."""
    lines = text.splitlines()
    if head not in lines:
        return None
    start = lines.index(head)
    end = start + 1
    while end < len(lines) and not re.match(r"^(  \S|\S)", lines[end]):
        end += 1
    while lines[end - 1].strip() == "":
        end -= 1
    return lines[start:end]


def with_frontend_service(text: str, rendered: str) -> str | None:
    """``docker-compose.yml`` with the template's ``frontend`` service, ``None`` if there.

    The service goes last among the services, and its ``frontend_node_modules``
    volume last among the volumes.
    """
    if re.search(r"^  frontend:\s*$", text, re.MULTILINE):
        return None
    service = _block(rendered, "  frontend:")
    if service is None:
        return None
    lines = text.rstrip("\n").splitlines()
    try:
        volumes = lines.index("volumes:")
    except ValueError:
        return "\n".join([*lines, "", *service, "", "volumes:", "  frontend_node_modules:"]) + "\n"
    head = lines[:volumes]
    while head and head[-1].strip() == "":
        head.pop()
    tail = lines[volumes:]
    return "\n".join([*head, "", *service, "", *tail, "  frontend_node_modules:"]) + "\n"


def _compose(project: Path, rendered: Path) -> list[str]:
    path = project / COMPOSE
    if not path.is_file():
        return []
    template = (rendered / COMPOSE).read_text(encoding="utf-8")
    updated = with_frontend_service(path.read_text(encoding="utf-8"), template)
    if updated is None:
        return []
    path.write_text(updated, encoding="utf-8")
    return [f"{COMPOSE}: the frontend service (Vite at http://localhost:5173)"]


def _theme(project: Path) -> list[str]:
    """Move the admin's theme to where the staff app and the admin both read it."""
    from karni_cli.uitheme import frontend as frontend_mod
    from karni_cli.uitheme import wiring

    settings = project / SETTINGS
    text = settings.read_text(encoding="utf-8") if settings.is_file() else ""
    found = _THEME_BLOCK.search(text)
    if found is None:
        return []
    settings.write_text(text[: found.start()] + "\n" + text[found.end() :], encoding="utf-8")
    lines = [f"{SETTINGS}: KARNI_THEME_CSS left out, so the admin reads {APP_THEME} (the default)"]
    root_theme, app_theme = project / ROOT_THEME, project / APP_THEME
    if root_theme.is_file() and not app_theme.is_file():
        app_theme.write_text(root_theme.read_text(encoding="utf-8"), encoding="utf-8")
        root_theme.unlink()
        lines.append(f"{ROOT_THEME}: moved to {APP_THEME}")
    if app_theme.is_file():
        edit = wiring.theme_import(frontend_mod.locate(project / "frontend"), app_theme)
        if edit.done and edit.content and edit.file is not None:
            edit.file.write_text(edit.content, encoding="utf-8")
        lines.append(f"frontend/{edit.message}" if edit.done else edit.message)
    return lines


def _deploy(project: Path) -> list[str]:
    """The production stack serves the app, when its files are as ``karni new`` wrote them."""
    from karni_cli.generators import deploy
    from karni_cli.generators.core import Workspace

    files = (deploy.COMPOSE_FILE, deploy.CADDYFILE, deploy.ENV_EXAMPLE)
    if not all((project / name).is_file() for name in files):
        return []
    options = deploy.defaults(Workspace(project))
    before = Workspace(project, force=True)
    try:
        deploy.plan(before, replace(options, app_path=None, app_domain=None))
    except CliError:
        return []
    planned = {before.rel(path): after for path, _old, after in before.changes()}
    if any(
        planned.get(name) is not None
        and planned[name] != (project / name).read_text(encoding="utf-8")
        for name in files
    ):
        kept = (
            f"{deploy.COMPOSE_FILE} and {deploy.CADDYFILE}: changed since karni new, so left as "
            "they are. `karni make deploy compose --force` writes them again with the staff app "
            "at /app/."
        )
        return [kept]
    after = Workspace(project, force=True)
    deploy.plan(after, options)
    for path, _old, content in after.changes():
        path.write_text(content, encoding="utf-8")
    return [f"{deploy.COMPOSE_FILE}, {deploy.CADDYFILE}: the staff app at /app/"]


def auth_mode(project: Path) -> str:
    """The KARNI_AUTH_MODE a project runs with when .env does not set one."""
    from karni_cli.generators.deploy import _env_value

    example = project / ".env.example"
    text = example.read_text(encoding="utf-8") if example.is_file() else ""
    value = _env_value(text, "KARNI_AUTH_MODE")
    if value:
        return value
    settings = project / SETTINGS
    source = settings.read_text(encoding="utf-8") if settings.is_file() else ""
    return "session" if _SESSION_DEFAULT.search(source) else "jwt"


def sign_in_line(project: Path) -> str:
    """One line on how staff sign in to the new app."""
    if auth_mode(project) == "session":
        return (
            "sign-in: session (KARNI_AUTH_MODE=session), one sign-in for the admin and "
            "the staff app"
        )
    return (
        "sign-in: this project uses KARNI_AUTH_MODE=jwt, so the staff app has a sign-in of its "
        "own. For one sign-in with the admin, set KARNI_AUTH_MODE=session in .env, "
        ".env.example and the production environment "
        "(docs/public-site.md#one-sign-in-experimental)."
    )


def add() -> None:
    """Write the staff app and say what comes next, in a few lines."""
    from karni_cli.commands.add import _refresh_adapters
    from karni_cli.commands.new import lock_line

    project = require_project()
    frontend = project / "frontend"
    if (frontend / "package.json").is_file():
        typer.echo("frontend/: the staff app is there already. Nothing was changed.")
        return
    if frontend.exists() and any(frontend.iterdir()):
        raise CliError(
            "frontend/ holds files but no package.json, so it is not a staff app karni can "
            "add to. Move it away (or delete it), then run karni add staff-app again.",
            code="C920",
        )
    with tempfile.TemporaryDirectory(prefix="karni-staff-app-") as workdir:
        rendered, spec = _render(project, Path(workdir))
        shutil.copytree(rendered / "frontend", frontend, dirs_exist_ok=True)
        scaffold.remove_bytecode(frontend)
        lines = [f"frontend/: the staff app, as karni new writes it (@karni/ui {spec})"]
        lines += _compose(project, rendered)
    lines += _theme(project)
    lines += _deploy(project)
    lines += staffbrand.apply(project)
    lines.append(lock_line(frontend))
    lines.append(sign_in_line(project))
    for line in lines:
        typer.echo(line)
    _refresh_adapters(project)
    typer.echo("Next:")
    typer.echo("  (cd frontend && npm install)  # then npm run dev: http://localhost:5173")
    typer.echo("  karni make page <resource> --resource <resource>  # a screen per model")
