"""``karni deploy vps`` and ``karni deploy move``: the commands they run, with a stand-in shell.

Nothing connects to a server: :func:`karni_cli.commands.deploy.shell` is replaced by a shell
that records each command and answers as a test says. The copy of the project is checked
for real with the local ``tar``: what it packs, and what it leaves out.
"""

from __future__ import annotations

import io
import subprocess
import sys
import tarfile
from collections.abc import Sequence
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from karni_cli.commands import deploy
from karni_cli.main import app
from karni_cli.project import CliError

SCRIPT = """#!/usr/bin/env bash
APP="${DEPLOY_APP:-clinic_hours}"
DOMAIN="${DEPLOY_DOMAIN:-clinic.example.com}"
ROOT="${DEPLOY_ROOT:-/srv/clinic_hours}"
"""


class FakeShell:
    """Records each command. ``answers`` maps a piece of a command to (status, output)."""

    def __init__(self, answers: dict[str, tuple[int, str]] | None = None) -> None:
        self.calls: list[str] = []
        self.answers = answers or {}

    def _answer(self, line: str) -> tuple[int, str]:
        for piece, answer in self.answers.items():
            if piece in line:
                return answer
        return 0, ""

    def run(self, argv: Sequence[str]) -> int:
        line = " ".join(argv)
        self.calls.append(f"run {line}")
        return self._answer(line)[0]

    def capture(self, argv: Sequence[str]) -> tuple[int, str]:
        line = " ".join(argv)
        self.calls.append(f"capture {line}")
        return self._answer(line)

    def pipe(self, source: Sequence[str], target: Sequence[str]) -> int:
        line = f"{' '.join(source)} | {' '.join(target)}"
        self.calls.append(f"pipe {line}")
        return self._answer(line)[0]


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "clinic_hours"
    (root / "deploy").mkdir(parents=True)
    (root / "manage.py").write_text("# manage\n")
    (root / "deploy" / "deploy.sh").write_text(SCRIPT)
    monkeypatch.chdir(root)
    return root


def _with(monkeypatch: pytest.MonkeyPatch, fake: FakeShell) -> FakeShell:
    monkeypatch.setattr(deploy, "shell", lambda print_only: fake)
    return fake


def _invoke(*args: str) -> Result:
    return CliRunner().invoke(app, ["deploy", *args])


def test_vps_copies_the_project_runs_deploy_sh_and_removes_the_copy(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _with(monkeypatch, FakeShell())
    result = _invoke("vps", "root@203.0.113.10")
    assert result.exit_code == 0, result.output
    pipe, run, clean = fake.calls
    source, target = pipe.removeprefix("pipe ").split(" | ")
    assert source == f"{sys.executable} -m karni_cli.pack {project}"
    ssh = "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new root@203.0.113.10"
    assert target.startswith(f"{ssh} mkdir -p /srv/clinic_hours/incoming/")
    incoming = target.split("mkdir -p ", 1)[1].split(" ", 1)[0]
    assert target.endswith(f"&& tar -xf - -C {incoming}")
    assert run == f"run {ssh} env DEPLOY_IP=203.0.113.10 bash {incoming}/deploy/deploy.sh"
    assert clean == f"run {ssh} rm -rf {incoming}"


def test_vps_as_another_user_runs_through_sudo_with_its_options(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _with(monkeypatch, FakeShell())
    result = _invoke(
        "vps",
        "deploy@server.example.net",
        "--ip",
        "198.51.100.20",
        "--ip-port",
        "8450",
        "--key",
        "/etc/karni/deploy_key",
        "--check",
    )
    assert result.exit_code == 0, result.output
    run = fake.calls[1]
    assert "-i /etc/karni/deploy_key deploy@server.example.net sudo -n bash -c " in run
    assert "'env DEPLOY_IP=198.51.100.20 DEPLOY_IP_PORT=8450 bash " in run
    assert run.endswith("/deploy/deploy.sh --check'")


def test_vps_to_a_host_name_gives_no_address(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _with(monkeypatch, FakeShell())
    assert _invoke("vps", "root@server.example.net").exit_code == 0
    assert "DEPLOY_IP" not in fake.calls[1]


def test_vps_names_the_git_revision(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (project / ".git").mkdir()
    fake = _with(monkeypatch, FakeShell({"rev-parse": (0, "3f2a91c\n")}))
    assert _invoke("vps", "root@203.0.113.10").exit_code == 0
    assert "DEPLOY_REVISION=3f2a91c bash" in fake.calls[-2]


def test_a_deploy_that_stops_keeps_its_status_and_still_removes_the_copy(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _with(monkeypatch, FakeShell({"deploy/deploy.sh": (1, "")}))
    result = _invoke("vps", "root@203.0.113.10")
    assert result.exit_code == 1
    assert (
        fake.calls[-1].startswith("run ssh")
        and " rm -rf /srv/clinic_hours/incoming/" in (fake.calls[-1])
    )


def test_a_copy_that_fails_is_c917_and_runs_nothing(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _with(monkeypatch, FakeShell({"tar -xf": (255, "")}))
    result = _invoke("vps", "root@203.0.113.10")
    assert isinstance(result.exception, CliError) and result.exception.code == "C917"
    assert "Copying the project on root@203.0.113.10 failed" in str(result.exception)
    assert len(fake.calls) == 1


def test_without_deploy_sh_it_says_to_make_it(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (project / "deploy" / "deploy.sh").unlink()
    fake = _with(monkeypatch, FakeShell())
    result = _invoke("vps", "root@203.0.113.10")
    assert isinstance(result.exception, CliError) and result.exception.code == "C916"
    assert "karni make deploy systemd-nginx" in str(result.exception)
    assert fake.calls == []


@pytest.mark.parametrize("host", ["-oProxyCommand=evil", "root@server; reboot", "a b"])
def test_a_host_that_is_no_host_is_refused(
    project: Path, monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    fake = _with(monkeypatch, FakeShell())
    result = _invoke("vps", "--", host)
    assert isinstance(result.exception, CliError) and result.exception.code == "C106"
    assert fake.calls == []


def test_print_shows_the_commands_and_runs_nothing(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("--print ran a command")

    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    result = _invoke("vps", "root@203.0.113.10", "--print")
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0].startswith(f"{sys.executable} -m karni_cli.pack ")
    assert "'env DEPLOY_IP=203.0.113.10 bash /srv/clinic_hours/incoming/" in lines[1]


def test_the_copy_leaves_out_secrets_version_control_and_local_data(project: Path) -> None:
    """The stream python -m karni_cli.pack writes, for real: what goes to the server."""
    for name in (
        ".env",
        ".env.prod",
        "app/.env.local",
        ".git/HEAD",
        "node_modules/x/index.js",
        "frontend/node_modules/y/index.js",
        "data/db.sqlite3",
        "app/__pycache__/m.cpython-312.pyc",
    ):
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text("never shipped\n")
    (project / "deploy" / "env.example").write_text("SECRET_KEY=\n")
    (project / "app" / "data").mkdir(parents=True)
    (project / "app" / "data" / "kept.json").write_text("{}\n")
    (project / "frontend" / "package.json").write_text("{}\n")
    packed = subprocess.run(
        [sys.executable, "-m", "karni_cli.pack", str(project)], capture_output=True, check=True
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        names = set(tar.getnames())
        assert tar.getmember("deploy/deploy.sh").isfile()
    assert {
        "manage.py",
        "deploy/deploy.sh",
        "deploy/env.example",
        "app/data/kept.json",
        "frontend/package.json",
    } <= names, "a folder named data below the top is the project's"
    for left_out in (".env", ".env.prod", "app/.env.local", ".git", "node_modules", "data"):
        assert not any(n == left_out or n.startswith(f"{left_out}/") for n in names), left_out
    assert not any("node_modules" in n or "__pycache__" in n for n in names)


BACKED_UP = "karni-backup: backup 20261026T030000Z written to /srv/clinic_hours/shared/backups\n"


def test_move_backs_up_copies_deploys_and_restores(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _with(monkeypatch, FakeShell({"--backup": (0, BACKED_UP)}))
    result = _invoke("move", "root@203.0.113.10", "root@198.51.100.20")
    assert result.exit_code == 0, result.output
    old = "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new root@203.0.113.10"
    new = "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new root@198.51.100.20"
    check, backed, copy, ship, deployed, clean, restored = fake.calls
    assert check == f"capture {new} test ! -e /srv/clinic_hours/shared/.env"
    assert backed == f"capture {old} /srv/clinic_hours/current/deploy/deploy.sh --backup"
    assert copy == (
        f"pipe {old} tar -C /srv/clinic_hours/shared -cf - .env backups/20261026T030000Z"
        f" | {new} mkdir -p /srv/clinic_hours/shared && tar -xf - -C /srv/clinic_hours/shared"
    )
    assert ship.startswith(f"pipe {sys.executable} -m karni_cli.pack") and new in ship
    assert deployed.startswith(f"run {new} env DEPLOY_IP=198.51.100.20 bash ")
    assert clean.startswith(f"run {new} rm -rf /srv/clinic_hours/incoming/")
    assert restored == (
        f"run {new} /srv/clinic_hours/current/deploy/deploy.sh --restore 20261026T030000Z"
    )
    assert "Point its domain to 198.51.100.20" in result.output
    assert "root@203.0.113.10 still runs it" in result.output


def test_move_onto_a_server_that_runs_the_site_is_refused(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _with(monkeypatch, FakeShell({"test ! -e": (1, "")}))
    result = _invoke("move", "root@203.0.113.10", "root@198.51.100.20")
    assert isinstance(result.exception, CliError) and result.exception.code == "C919"
    assert len(fake.calls) == 1, "nothing was backed up or copied"


def test_move_without_a_backup_copies_nothing(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _with(monkeypatch, FakeShell({"--backup": (1, "karni-backup: E521 backup failed\n")}))
    result = _invoke("move", "root@203.0.113.10", "root@198.51.100.20")
    assert isinstance(result.exception, CliError) and result.exception.code == "C918"
    assert not any(call.startswith(("pipe", "run")) for call in fake.calls)


def test_move_stops_when_the_new_deploy_stops(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The backup answers first, then deploy.sh in the copy stops with its own status.
    fake = _with(monkeypatch, FakeShell({"--backup": (0, BACKED_UP), "/deploy/deploy.sh": (3, "")}))
    result = _invoke("move", "root@203.0.113.10", "root@198.51.100.20")
    assert result.exit_code == 3
    assert not any("--restore" in call for call in fake.calls)
