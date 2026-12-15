"""``karni mail test``: the arguments it passes to ``manage.py karni_mail_test``."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from karni_cli import project as project_mod
from karni_cli.commands import mail as mail_mod
from karni_cli.main import app


@pytest.fixture
def calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    seen: list[list[str]] = []

    def run_manage(project: Path, args: list[str], **kwargs: Any) -> Any:
        seen.append(args)
        return subprocess.CompletedProcess(args, 1 if "--probe" in args else 0)

    monkeypatch.setattr(mail_mod, "require_project", lambda: tmp_path)
    monkeypatch.setattr(project_mod, "run_manage", run_manage)
    return seen


def test_the_address_and_the_sender_go_through(calls: list[list[str]]) -> None:
    result = CliRunner().invoke(app, ["mail", "test", "owner@example.com", "--from", "a@b.example"])
    assert result.exit_code == 0, result.output
    assert calls == [["karni_mail_test", "owner@example.com", "--from", "a@b.example"]]


def test_the_exit_code_is_the_command_s(calls: list[list[str]]) -> None:
    result = CliRunner().invoke(app, ["mail", "test", "--probe"])
    assert result.exit_code == 1 and calls == [["karni_mail_test", "--probe"]]
