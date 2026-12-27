"""Experimental. The project's own virtualenv: ``karni new`` makes ``.venv`` and installs it.

``karni new`` ends by making ``<project>/.venv`` with the interpreter ``--python``
names (default: the one running karni) and installing into it the project
(``-e .``), its ``dev`` dependency group (pytest, pytest-django) and karni-cli,
so ``karni`` and ``.venv/bin/karni`` work in the project at once and every
runner finds the project's interpreter (:func:`karni_cli.project.venv_python`).

* With ``uv`` on PATH: ``uv venv`` and ``uv pip install``. Without it: ``python
  -m venv`` and the new environment's ``pip``.
* When this karni-cli runs from a Karni checkout (a development install), karni,
  karni-cli and each Karni module the project lists are installed from that
  checkout, in editable mode, because the release the project names may not be
  published yet. Otherwise everything comes from the package index.
* When a step fails (no network, no index, a missing interpreter), the half-made
  ``.venv`` is removed, so no command picks up a broken interpreter, and the
  message (``C852``) gives the command to run once the network is back. The
  project itself is complete either way.

Override / escape hatch: ``karni new --no-venv``, or ``KARNI_NEW_VENV=0`` in the
environment (CI jobs that bring their own environment), skips the step.
:func:`make_venv` takes the ``runner`` that runs each command, so a test or a
wrapper can replace it.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from karni_cli.project import CliError

__all__ = [
    "DEFAULT_PYTHON",
    "ENV_SWITCH",
    "VENV",
    "Outcome",
    "Runner",
    "checkout_root",
    "enabled",
    "install_commands",
    "interpreter",
    "make_venv",
    "python_version",
    "run",
]

#: The folder, inside the project, that every runner looks for first.
VENV = ".venv"
#: The Dockerfile's ``PYTHON_VERSION`` when the interpreter does not say its version.
DEFAULT_PYTHON = "3.12"
#: ``KARNI_NEW_VENV=0`` (or false, no, off) makes ``--no-venv`` the default.
ENV_SWITCH = "KARNI_NEW_VENV"
_FALSY = frozenset({"0", "false", "no", "off"})
#: How long one command may take: an install from a slow index, not a hang.
TIMEOUT = 900

Runner = Callable[[Sequence[str], Path], "subprocess.CompletedProcess[str]"]


def run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        stdin=subprocess.DEVNULL,
        timeout=TIMEOUT,
    )


def enabled(environ: Mapping[str, str] | None = None) -> bool:
    """The default of ``--venv/--no-venv``: on, unless ``KARNI_NEW_VENV`` turns it off."""
    env = os.environ if environ is None else environ
    return env.get(ENV_SWITCH, "").strip().lower() not in _FALSY


def checkout_root(start: Path | None = None) -> Path | None:
    """The Karni checkout this karni-cli runs from, ``None`` for an installed release."""
    for parent in (start or Path(__file__).resolve()).parents:
        if (parent / "packages" / "karni" / "pyproject.toml").is_file() and (
            parent / "packages" / "karni-cli" / "pyproject.toml"
        ).is_file():
            return parent
    return None


def _checkout_path(root: Path, name: str) -> Path | None:
    """Where a first-party distribution lives in a checkout, ``None`` when it is not there."""
    for candidate in (root / "packages" / name, root / "modules" / name):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return None


def _project_requirements(project: Path) -> tuple[list[Requirement], list[str]]:
    """The project's dependencies (parsed) and its ``dev`` group, as written."""
    data = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    parsed: list[Requirement] = []
    for text in data.get("project", {}).get("dependencies", []):
        try:
            parsed.append(Requirement(str(text)))
        except InvalidRequirement:
            continue
    dev = [
        str(item)
        for item in data.get("dependency-groups", {}).get("dev", [])
        if isinstance(item, str)
    ]
    return parsed, dev


def install_commands(
    project: Path,
    python: str,
    *,
    uv: str | None,
    checkout: Path | None,
    cli_range: str,
) -> list[list[str]]:
    """The commands that make ``.venv`` and install the project, in order."""
    target = str(project / VENV)
    venv_python = str(project / VENV / "bin" / "python")
    local: list[str] = []
    if checkout is not None:
        requirements, _ = _project_requirements(project)
        names = ["karni-cli", *(str(canonicalize_name(r.name)) for r in requirements)]
        extras = {str(canonicalize_name(r.name)): sorted(r.extras) for r in requirements}
        for name in dict.fromkeys(names):
            path = _checkout_path(checkout, name)
            if path is None:
                continue
            extra = f"[{','.join(extras[name])}]" if extras.get(name) else ""
            local += ["-e", f"{path}{extra}"]
    _, dev = _project_requirements(project)
    cli = [] if checkout is not None else [f"karni-cli{cli_range}"]
    packages = [*local, "-e", ".", *dev, *cli]
    if uv is not None:
        return [
            [uv, "venv", "--quiet", "--python", python, target],
            [uv, "pip", "install", "--quiet", "--python", venv_python, *packages],
        ]
    return [
        [python, "-m", "venv", target],
        [venv_python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *packages],
    ]


@dataclass(frozen=True)
class Outcome:
    """What the step did: ``ok``, and the line ``karni new`` prints."""

    ok: bool
    message: str


def _reason(result: subprocess.CompletedProcess[str]) -> str:
    """The line of a failed command that says why: pip's or uv's first error, else its last line."""
    lines = [
        line.strip(" \t│╰─>×").strip()
        for line in (result.stderr or result.stdout or "").splitlines()
    ]
    lines = [line for line in lines if line]
    errors = [
        line
        for line in lines
        if line.lower().startswith("error:") and "subprocess-exited-with-error" not in line
    ]
    if errors:
        return errors[0]
    useful = [line for line in lines if not line.startswith(("[notice]", "note:", "hint:"))]
    return useful[-1] if useful else f"exit status {result.returncode}"


def python_version(python: str) -> str:
    """``major.minor`` of the interpreter ``python`` names (a version is its own answer)."""
    if _is_version(python):
        return python
    if python == sys.executable:
        return f"{sys.version_info.major}.{sys.version_info.minor}"
    result = run([python, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"], Path.cwd())
    return result.stdout.strip() if result.returncode == 0 else ""


def _is_version(text: str) -> bool:
    parts = text.split(".")
    return 1 <= len(parts) <= 3 and all(part.isdigit() for part in parts)


def interpreter(python: str | None, *, uv: str | None) -> str:
    """The interpreter ``--python`` names, as the tool takes it.

    uv takes a version (``3.14``) and finds or installs it. venv needs a path,
    so a version becomes ``python3.14`` on PATH. ``None`` is the interpreter
    running karni.
    """
    if not python:
        return sys.executable
    if _is_version(python) and uv is None:
        found = shutil.which(f"python{python}")
        if found is None:
            raise CliError(
                f"--python {python}: there is no python{python} on PATH. Install it, give its "
                "path (--python /usr/bin/python3.14), or install uv, which finds or installs it.",
                code="C106",
            )
        return found
    return python


def make_venv(
    project: Path,
    *,
    python: str,
    uv: str | None,
    checkout: Path | None,
    runner: Runner | None = None,
) -> Outcome:
    """Make ``project/.venv`` with ``python`` and install the project into it.

    :param python: the interpreter (:func:`interpreter`).
    :param uv: the uv to use, ``None`` for venv and pip (``shutil.which("uv")``).
    :param checkout: the Karni checkout to install from (:func:`checkout_root`),
        ``None`` for the package index.
    :param runner: runs one command in a folder, :func:`run` by default: the escape
        hatch a test or a wrapper replaces.
    """
    from karni_cli import pins

    project = project.resolve()  # each command runs in the project: no path relative to here
    line = pins.cli_line()
    commands = install_commands(
        project,
        python,
        uv=uv,
        checkout=checkout,
        cli_range=line.range() if line is not None else "",
    )
    target = project / VENV
    existed = target.exists()
    for command in commands:
        try:
            result = (runner or run)(command, project)
        except (OSError, subprocess.SubprocessError) as exc:
            result = subprocess.CompletedProcess(command, 1, "", str(exc))
        if result.returncode != 0:
            if not existed:
                shutil.rmtree(target, ignore_errors=True)
            again = " && ".join(shlex.join(_relative(c, project)) for c in commands)
            # Not raised: the project is complete, so karni new goes on and exits 0.
            problem = CliError(
                f"the project's {VENV} could not be made ({_reason(result)}). The project is "
                f"complete. karni new --no-venv skips this step. Once the network is back, "
                f"run in it: {again}",
                code="C852",
            )
            return Outcome(False, str(problem))
    how = "uv" if uv is not None else "venv and pip"
    source = f", Karni from the checkout at {checkout}" if checkout is not None else ""
    return Outcome(
        True,
        f"Made {VENV} ({how}{source}) with the project, its dev group and karni-cli: karni "
        f"runs the project's commands in it, and {VENV}/bin/karni is the command itself. "
        "--no-venv skips this step.",
    )


def sync_venv(
    project: Path,
    *,
    uv: str | None,
    checkout: Path | None,
    runner: Runner | None = None,
) -> str | None:
    """Install ``project`` again into its ``.venv`` (``karni build``, after pyproject.toml grew).

    ``None`` on success, else why it failed, in one line.
    """
    from karni_cli import pins

    project = project.resolve()
    line = pins.cli_line()
    command = install_commands(
        project,
        sys.executable,
        uv=uv,
        checkout=checkout,
        cli_range=line.range() if line is not None else "",
    )[-1]
    try:
        result = (runner or run)(command, project)
    except (OSError, subprocess.SubprocessError) as exc:
        return str(exc)
    return None if result.returncode == 0 else _reason(result)


def _relative(command: Sequence[str], project: Path) -> list[str]:
    """``command`` with the project's own paths written relative to it, as typed in it."""
    prefix = str(project) + os.sep
    return [part.removeprefix(prefix) for part in command]
