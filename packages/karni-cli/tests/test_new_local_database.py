"""``karni new``: the local database (:mod:`karni_cli.localdb`) and the short output.

The probe is faked: no test connects to a PostgreSQL.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from karni_cli import envfile, localdb
from karni_cli.main import app
from karni_cli.project import CliError

from .conftest import TEMPLATE


@pytest.fixture(autouse=True)
def _templates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv(localdb.ENV_SWITCH, raising=False)


def _no_postgres(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(localdb, "postgres_reachable", lambda: False)


def _new(runner: CliRunner, tmp_path: Path, *args: str) -> Any:
    result = runner.invoke(app, ["new", "Acme Board", "-o", str(tmp_path), "--no-git", *args])
    assert result.exit_code == 0, result.output
    return result


def test_without_a_postgresql_the_env_runs_on_python_alone(
    runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_postgres(monkeypatch)
    result = _new(runner, tmp_path)
    project = tmp_path / "acme_board"
    env = envfile.parse((project / ".env").read_text())
    assert env["DATABASE_URL"] == "sqlite:///data/db.sqlite3"
    assert env["KARNI_SINGLE_PROCESS"] == "True"
    assert "REDIS_URL" not in env
    assert (project / "data").is_dir()
    said = [line for line in result.output.splitlines() if line.startswith("Database:")]
    assert len(said) == 1 and "SQLite" in said[0]
    assert "karni serve --local" in result.output
    assert "docker compose up" not in result.output  # it would bring the SQLite .env along
    assert "cp .env.example .env" not in result.output


def test_with_a_postgresql_nothing_changes(runner: CliRunner, tmp_path: Path) -> None:
    result = _new(runner, tmp_path)
    assert not (tmp_path / "acme_board" / ".env").exists()
    assert "cp .env.example .env" in result.output and "Database:" not in result.output


@pytest.mark.parametrize(("choice", "written"), [("sqlite", True), ("postgres", False)])
def test_database_decides_without_asking_the_machine(
    runner: CliRunner,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    choice: str,
    written: bool,
) -> None:
    def asked() -> bool:
        raise AssertionError("probed")

    monkeypatch.setattr(localdb, "postgres_reachable", asked)
    _new(runner, tmp_path, "--database", choice)
    assert (tmp_path / "acme_board" / ".env").exists() is written


def test_the_environment_switch_and_a_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    _no_postgres(monkeypatch)
    assert localdb.use_sqlite() is True
    monkeypatch.setenv(localdb.ENV_SWITCH, "postgres")
    assert localdb.use_sqlite() is False
    assert localdb.use_sqlite("sqlite") is True  # the option wins
    monkeypatch.delenv(localdb.ENV_SWITCH)
    monkeypatch.setenv("DATABASE_URL", "postgres://x@127.0.0.1:1/x")
    assert localdb.use_sqlite() is False  # the environment would win over .env anyway
    with pytest.raises(CliError, match="C106|not one of"):
        localdb.use_sqlite("mysql")


def test_an_env_that_is_there_stays(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("MINE=1\n")
    assert localdb.write_env(tmp_path) is None
    assert (tmp_path / ".env").read_text() == "MINE=1\n"


def test_the_output_is_short_and_verbose_has_the_rest(
    runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_postgres(monkeypatch)
    short = _new(runner, tmp_path / "a", "--recipe", "booking").output
    long = _new(runner, tmp_path / "b", "--recipe", "booking", "--verbose").output
    assert len(short.replace(str(tmp_path.resolve()), "")) < 900, len(short)
    assert len(long) > len(short) + 500
    assert "bookings/models.py" in long and "bookings/models.py" not in short


def test_a_build_names_a_few_of_the_files_it_wrote_unless_verbose() -> None:
    from karni_cli.builder.run import Result

    names = ", ".join(f"shop/file_{number}.py" for number in range(23))
    result = Result("karni.yaml")
    step = result.step("files")
    step.status, step.summary = "done", f"48 written: 25 Karni's, 23 the project's ({names})"
    short = result.text()
    assert "shop/file_5.py" in short and "shop/file_6.py" not in short
    assert "17 more: --verbose lists them" in short
    assert "shop/file_22.py" in result.text(verbose=True)
    assert result.as_dict()["steps"][1]["summary"] == step.summary  # --json keeps them all
