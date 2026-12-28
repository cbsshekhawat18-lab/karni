"""``karni build`` installs what is missing (:mod:`karni_cli.build_install`). Fake runners."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from karni_cli import build_install, scaffold
from karni_cli import venv as venv_mod
from karni_cli.project import CliError


class Npm:
    """Stands for ``scaffold.run_npm``: records each command, answers with ``codes``."""

    def __init__(self, frontend: Path, *codes: int) -> None:
        self.frontend, self.codes = frontend, list(codes)
        self.ran: list[str] = []

    def __call__(self, argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        self.ran.append(argv[1])
        code = self.codes.pop(0) if self.codes else 0
        if code == 0:
            (self.frontend / "node_modules").mkdir(exist_ok=True)
            (self.frontend / build_install.MARKER).write_text("{}")
        return subprocess.CompletedProcess(argv, code, "", "npm error network refused\n")


@pytest.fixture
def frontend(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv(build_install.ENV_SWITCH, raising=False)
    folder = tmp_path / "frontend"
    folder.mkdir()
    (folder / "package.json").write_text("{}")
    (folder / "package-lock.json").write_text("{}")
    return folder


def _npm(monkeypatch: pytest.MonkeyPatch, frontend: Path, *codes: int) -> Npm:
    fake = Npm(frontend, *codes)
    monkeypatch.setattr(scaffold, "run_npm", fake)
    return fake


def _touch(path: Path, ahead: float) -> None:
    stamp = path.stat().st_mtime + ahead
    os.utime(path, (stamp, stamp))


def test_missing_then_current_then_outdated(
    frontend: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    npm = _npm(monkeypatch, frontend)
    project = frontend.parent
    assert build_install.install_frontend(project) == "`npm ci` in frontend/"
    assert build_install.install_frontend(project) is None
    _touch(frontend / "package-lock.json", 100)
    assert build_install.install_frontend(project) == "`npm ci` in frontend/"
    assert npm.ran == ["ci", "ci"]


def test_without_a_lock_and_when_ci_refuses_it(
    frontend: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    npm = _npm(monkeypatch, frontend, 1, 0)
    assert build_install.install_frontend(frontend.parent) == "`npm install` in frontend/"
    assert npm.ran == ["ci", "install"]
    (frontend / "package-lock.json").unlink()
    _touch(frontend / "package.json", 10_000_000_000 - frontend.stat().st_mtime)
    assert build_install.command(frontend) == ["npm", "install", "--no-audit", "--no-fund"]


@pytest.mark.parametrize(
    ("codes", "said"), [((127,), "npm is not on PATH"), ((1, 1), "network refused")]
)
def test_a_failure_is_one_line(
    frontend: Path, monkeypatch: pytest.MonkeyPatch, codes: tuple[int, ...], said: str
) -> None:
    _npm(monkeypatch, frontend, *codes)
    with pytest.raises(CliError, match=said) as raised:
        build_install.install_frontend(frontend.parent)
    assert raised.value.code == "C286" and "\n" not in raised.value.message


def test_switched_off_and_without_a_frontend(
    frontend: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    npm = _npm(monkeypatch, frontend)
    assert build_install.install_frontend(tmp_path / "elsewhere") is None
    monkeypatch.setenv(build_install.ENV_SWITCH, "0")
    assert build_install.install_frontend(frontend.parent) is None
    assert npm.ran == []


def test_python_goes_into_the_projects_own_venv_only(
    frontend: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = frontend.parent
    (project / "pyproject.toml").write_text('[project]\ndependencies = ["karni-payments"]\n')
    assert build_install.install_python(project) is None  # no .venv: nothing is installed
    (project / ".venv" / "bin").mkdir(parents=True)
    (project / ".venv" / "bin" / "python").write_text("")
    ran: list[list[str]] = []
    code = [0]

    def run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        ran.append(list(command))
        return subprocess.CompletedProcess(command, code[0], "", "error: no such package\n")

    monkeypatch.setattr(venv_mod, "run", run)
    assert build_install.install_python(project) == "pyproject.toml into .venv"
    assert len(ran) == 1 and "install" in ran[0] and "venv" not in ran[0][1:3]
    code[0] = 1
    with pytest.raises(CliError, match="no such package"):
        build_install.install_python(project)


def test_a_package_the_lock_lacks_runs_install_which_writes_it(frontend: Path) -> None:
    (frontend / "package.json").write_text('{"dependencies": {"react": "1", "@karni/ui": "1"}}')
    (frontend / "package-lock.json").write_text(
        '{"packages": {"": {"dependencies": {"react": "1"}}}}'
    )
    (frontend / "node_modules").mkdir()
    assert build_install.lock_is_behind(frontend)
    assert build_install.command(frontend) == ["npm", "install", "--no-audit", "--no-fund"]
    (frontend / "package-lock.json").write_text(
        '{"packages": {"": {"dependencies": {"react": "1", "@karni/ui": "1"}}}}'
    )
    assert not build_install.lock_is_behind(frontend)


def test_a_recipe_with_image_fields_needs_the_images_extra() -> None:
    from karni_cli import recipes
    from karni_cli.builder.run import EXTRA_IMPORTS, feature_extras
    from karni_cli.spec.validate import validate_text

    shop = recipes.load(installed=False).get("shop")
    assert shop is not None
    report = validate_text(shop.spec(), databases={"default": "postgresql"})
    assert report.spec is not None, report.issues
    assert "images" in feature_extras(report.spec) and EXTRA_IMPORTS["images"] == "PIL"
