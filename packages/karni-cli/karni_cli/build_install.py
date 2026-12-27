"""Experimental. ``karni build`` installs what is missing before it needs it.

- Python: a module or extra karni.yaml adds is in pyproject.toml but not in the
  project's own ``.venv`` (:func:`install_python`, the install ``karni new`` ran).
- Frontend: ``frontend/node_modules`` missing, or older than
  ``package-lock.json``, runs ``npm ci``. A lock that leaves out a package of
  ``package.json`` (a module karni.yaml added), or no lock, or a ``package.json``
  changed since, runs ``npm install``, which writes the lock.

Each prints one line.

Override / escape hatch: ``KARNI_BUILD_INSTALL=0`` leaves both to you. Without
a ``.venv`` in the project nothing is installed into another environment, and a
build that runs the project under docker installs nothing either.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
from pathlib import Path

from karni_cli import scaffold
from karni_cli import venv as venv_mod
from karni_cli.project import CliError

__all__ = ["ENV_SWITCH", "command", "enabled", "install_frontend", "install_python"]

ENV_SWITCH = "KARNI_BUILD_INSTALL"
_FALSY = frozenset({"0", "false", "no", "off"})
#: npm writes it on every install, so its time is the time of the last one.
MARKER = Path("node_modules") / ".package-lock.json"
_FLAGS = ["--no-audit", "--no-fund"]


def enabled() -> bool:
    return os.environ.get(ENV_SWITCH, "").strip().lower() not in _FALSY


def _newer(path: Path, than: float) -> bool:
    return path.is_file() and path.stat().st_mtime > than


def lock_is_behind(frontend: Path) -> bool:
    """Whether package.json names a package its lock does not: ``npm ci`` refuses it."""
    try:
        package = json.loads((frontend / "package.json").read_text(encoding="utf-8"))
        lock = json.loads((frontend / "package-lock.json").read_text(encoding="utf-8"))
        root = lock["packages"][""]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return any(
        set(package.get(group) or {}) - set(root.get(group) or {})
        for group in ("dependencies", "devDependencies")
    )


def command(frontend: Path) -> list[str] | None:
    """The npm command ``frontend`` needs now, ``None`` when node_modules is current."""
    if not (frontend / "package.json").is_file():
        return None
    lock = frontend / "package-lock.json"
    modules = frontend / "node_modules"
    marker = frontend / MARKER
    ci = ["npm", "ci", *_FLAGS] if lock.is_file() else ["npm", "install", *_FLAGS]
    if lock_is_behind(frontend):
        return ["npm", "install", *_FLAGS]  # it writes the lock, so npm ci works again
    if not modules.is_dir():
        return ci
    installed = (marker if marker.is_file() else modules).stat().st_mtime
    if _newer(lock, installed):
        return ci
    if _newer(frontend / "package.json", installed):
        return ["npm", "install", *_FLAGS]
    return None


def install_python(project: Path) -> str | None:
    """Install the project's dependencies into its ``.venv``; the line that says so.

    ``None`` when it was not done: switched off, or the project has no ``.venv``.

    :raises CliError: ``C286`` when the install fails.
    """
    if not enabled() or not (project / venv_mod.VENV / "bin" / "python").exists():
        return None
    failure = venv_mod.sync_venv(project, uv=shutil.which("uv"), checkout=venv_mod.checkout_root())
    if failure is not None:
        raise CliError(
            f"the project's dependencies could not be installed into {venv_mod.VENV}: {failure}",
            code="C286",
        )
    return f"pyproject.toml into {venv_mod.VENV}"


def install_frontend(project: Path) -> str | None:
    """Install ``project``'s frontend packages when needed; the line that says so.

    :raises CliError: ``C286`` when npm is missing or the install fails.
    """
    frontend = project / "frontend"
    argv = command(frontend) if enabled() else None
    if argv is None:
        return None
    proc = scaffold.run_npm(argv, frontend)
    if proc.returncode != 0 and proc.returncode != 127 and argv[1] == "ci":
        argv = ["npm", "install", *_FLAGS]  # a lock package.json has outgrown
        proc = scaffold.run_npm(argv, frontend)
    if proc.returncode == 127:
        raise CliError(
            "npm is not on PATH, so frontend/node_modules cannot be installed. Install Node "
            f"(it brings npm), or set {ENV_SWITCH}=0 to install it yourself.",
            code="C286",
        )
    if proc.returncode != 0:
        said = [
            line.removeprefix("npm error").strip()
            for line in (proc.stderr + "\n" + proc.stdout).splitlines()
            if line.startswith("npm error") and "complete log" not in line
        ]
        reason = next((line for line in said if line and not line.startswith("code ")), "")
        raise CliError(
            f"`{' '.join(argv[:2])}` failed in frontend/: {reason or f'exit {proc.returncode}'}",
            code="C286",
        )
    with contextlib.suppress(OSError):  # npm may leave the marker older than the lock
        os.utime(frontend / MARKER)
    return f"`{' '.join(argv[:2])}` in frontend/"
