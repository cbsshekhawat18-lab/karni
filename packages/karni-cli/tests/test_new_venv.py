"""karni new makes the project's .venv and installs the project into it (karni_cli.venv).

Every test replaces the command runner with a fake that records the commands and
makes the files a real run would, so no test reaches the network or makes a venv.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from karni_cli import venv
from karni_cli.main import app
from karni_cli.project import CliError

from .conftest import REPO_ROOT, TEMPLATE


class FakeRunner:
    """Records each command and answers as told; a venv command makes .venv/bin/python."""

    def __init__(self, fail_on: str | None = None, error: str = "") -> None:
        self.commands: list[list[str]] = []
        self.fail_on = fail_on
        self.error = error

    def __call__(self, command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        argv = list(command)
        self.commands.append(argv)
        if "venv" in argv:
            target = Path(argv[-1])
            (target / "bin").mkdir(parents=True, exist_ok=True)
            (target / "bin" / "python").write_text("")
        if self.fail_on is not None and self.fail_on in argv:
            return subprocess.CompletedProcess(argv, 1, "", self.error)
        return subprocess.CompletedProcess(argv, 0, "", "")


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeRunner:
    runner = FakeRunner()
    monkeypatch.setattr(venv, "run", runner)
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    monkeypatch.delenv(venv.ENV_SWITCH, raising=False)
    return runner


def _no_uv(monkeypatch: pytest.MonkeyPatch) -> None:
    real = venv.shutil.which
    monkeypatch.setattr(venv.shutil, "which", lambda name: None if name == "uv" else real(name))


def test_new_makes_the_venv_and_installs_the_project(
    runner, fake: FakeRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_uv(monkeypatch)
    result = runner.invoke(app, ["new", "Venv App", "--kind", "app", "-o", str(tmp_path)])

    assert result.exit_code == 0, result.output
    project = tmp_path / "venv_app"
    made, installed = fake.commands
    assert made == [sys.executable, "-m", "venv", str(project / ".venv")]
    assert installed[:4] == [str(project / ".venv" / "bin" / "python"), "-m", "pip", "install"]
    assert ["-e", "."] == installed[installed.index(".") - 1 : installed.index(".") + 1]
    assert "pytest" in installed and "pytest-django" in installed
    assert "Made .venv (venv and pip" in result.output
    assert (project / ".venv" / "bin" / "python").exists()


def test_from_a_checkout_karni_and_the_modules_the_project_lists_are_editable(
    runner, fake: FakeRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_uv(monkeypatch)
    result = runner.invoke(app, ["new", "Venv Site", "--kind", "site", "-o", str(tmp_path)])

    assert result.exit_code == 0, result.output
    installed = fake.commands[-1]
    editable = [installed[i + 1] for i, part in enumerate(installed) if part == "-e"]
    assert str(REPO_ROOT / "packages" / "karni") in editable
    assert str(REPO_ROOT / "packages" / "karni-cli") in editable
    assert f"{REPO_ROOT / 'modules' / 'karni-site'}[images]" in editable
    assert "." in editable
    assert "Karni from the checkout at" in result.output


def test_an_installed_release_installs_from_the_index(tmp_path: Path) -> None:
    project = tmp_path / "p"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        '[project]\nname = "p"\ndependencies = ["karni>=0.8,<0.9", "gunicorn"]\n'
        '[dependency-groups]\ndev = ["pytest"]\n'
    )

    commands = venv.install_commands(
        project, "/usr/bin/python3.14", uv=None, checkout=None, cli_range=">=0.8,<0.9"
    )

    assert commands[0] == ["/usr/bin/python3.14", "-m", "venv", str(project / ".venv")]
    assert commands[1][-4:] == ["-e", ".", "pytest", "karni-cli>=0.8,<0.9"]


def test_uv_makes_the_venv_when_it_is_on_path(tmp_path: Path) -> None:
    project = tmp_path / "p"
    project.mkdir()
    (project / "pyproject.toml").write_text('[project]\nname = "p"\ndependencies = []\n')

    made, installed = venv.install_commands(
        project, "3.14", uv="/bin/uv", checkout=None, cli_range=">=0.8,<0.9"
    )

    assert made == ["/bin/uv", "venv", "--quiet", "--python", "3.14", str(project / ".venv")]
    assert installed[:4] == ["/bin/uv", "pip", "install", "--quiet"]
    assert installed[installed.index("--python") + 1] == str(project / ".venv" / "bin" / "python")


def test_offline_the_half_made_venv_is_removed_and_the_message_says_what_to_run(
    runner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    failing = FakeRunner(
        fail_on="install",
        error="ERROR: Could not find a version that satisfies the requirement gunicorn",
    )
    monkeypatch.setattr(venv, "run", failing)
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    monkeypatch.delenv(venv.ENV_SWITCH, raising=False)
    _no_uv(monkeypatch)

    result = runner.invoke(app, ["new", "Offline App", "--kind", "app", "-o", str(tmp_path)])

    assert result.exit_code == 0, result.output
    project = tmp_path / "offline_app"
    assert (project / "manage.py").exists()
    assert not (project / ".venv").exists()
    assert "C852: the project's .venv could not be made" in result.output
    assert "Could not find a version that satisfies the requirement gunicorn" in result.output
    assert "python -m venv .venv && .venv/bin/python -m pip install" in result.output.replace(
        sys.executable, "python"
    )
    assert "errors/#c852" in result.output


def test_no_venv_and_the_environment_switch_skip_the_step(
    runner, fake: FakeRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flagged = runner.invoke(app, ["new", "Flag App", "--no-venv", "-o", str(tmp_path)])
    monkeypatch.setenv(venv.ENV_SWITCH, "0")
    switched = runner.invoke(app, ["new", "Env App", "-o", str(tmp_path)])

    assert flagged.exit_code == 0 and switched.exit_code == 0
    assert fake.commands == []
    assert not (tmp_path / "flag_app" / ".venv").exists()


def test_the_dockerfile_uses_the_venvs_python(
    runner, fake: FakeRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(venv.shutil, "which", lambda name: "/bin/uv" if name == "uv" else None)

    result = runner.invoke(app, ["new", "Py App", "--python", "3.14", "-o", str(tmp_path)])

    assert result.exit_code == 0, result.output
    dockerfile = (tmp_path / "py_app" / "Dockerfile").read_text()
    assert "ARG PYTHON_VERSION=3.14" in dockerfile
    assert "FROM python:${PYTHON_VERSION}-slim AS base" in dockerfile
    assert "FROM python:${PYTHON_VERSION}-slim AS prod" in dockerfile
    assert fake.commands[0][:5] == ["/bin/uv", "venv", "--quiet", "--python", "3.14"]


def test_a_python_version_without_uv_needs_that_python_on_path(
    runner, fake: FakeRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(venv.shutil, "which", lambda name: None)

    result = runner.invoke(app, ["new", "Py App", "--python", "3.99", "-o", str(tmp_path)])

    assert isinstance(result.exception, CliError)
    assert result.exception.code == "C106"
    assert "no python3.99 on PATH" in str(result.exception)
    assert not (tmp_path / "py_app").exists()


def test_a_project_made_in_the_current_folder_gets_its_venv_inside_it(
    runner, fake: FakeRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``karni new X`` with no -o: the commands run in the project, so no path is relative."""
    _no_uv(monkeypatch)
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["new", "Here App", "--kind", "app"])

    assert result.exit_code == 0, result.output
    project = (tmp_path / "here_app").resolve()
    assert fake.commands[0][-1] == str(project / ".venv")
    assert fake.commands[1][0] == str(project / ".venv" / "bin" / "python")
    assert (project / ".venv" / "bin" / "python").exists()
