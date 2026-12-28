"""Short help when a program reads ``karni ... --help``, the full help at a terminal.

The budgets pin what a coding agent pays on its first steps: every character
printed is read again on each later step.
"""

from __future__ import annotations

import io
from typing import Any

import pytest
import typer
from typer.testing import CliRunner

from karni_cli import helptext
from karni_cli.main import ROOT_SHORT_COMMANDS, app

ROOT_BUDGET = 2_500
NEW_BUDGET = 5_000
BOXES = ("╭", "│", "╰")


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch) -> CliRunner:
    monkeypatch.delenv(helptext.HELP_ENV, raising=False)
    return CliRunner()


def _help(runner: CliRunner, *argv: str, env: dict[str, str] | None = None) -> str:
    result = runner.invoke(app, list(argv), env=env)
    assert result.exit_code == 0, result.output
    return result.output


def test_root_help_is_short_and_leads_to_an_app(runner: CliRunner) -> None:
    text = _help(runner, "--help")
    assert len(text) < ROOT_BUDGET, len(text)
    assert not any(box in text for box in BOXES)
    path = [
        'karni recipes list --match "<the request>"',
        'karni new "<Name>" --recipe <recipe> --here',
        "karni build",
        "karni test",
    ]
    places = [text.index(step) for step in path]
    assert places == sorted(places)
    assert "\nnew: " in text and "\ncontent: " in text
    assert "Full help: karni --help-all" in text


def test_new_help_is_short(runner: CliRunner) -> None:
    text = _help(runner, "new", "--help")
    assert len(text) < NEW_BUDGET, len(text)
    assert not any(box in text for box in BOXES)
    assert "--recipe TEXT: Start the app from a recipe" in text
    assert 'Example: karni new "Corner Shop" --recipe shop' in text
    assert "Every kind has the API" not in text  # the second paragraph is in --help-all


def test_help_all_and_the_env_var_give_the_full_help(runner: CliRunner) -> None:
    full = _help(runner, "new", "--help-all")
    assert "Every kind has the API" in full and len(full) > NEW_BUDGET
    assert "Every kind has the API" in _help(
        runner, "new", "--help", env={helptext.HELP_ENV: "full"}
    )
    assert _help(runner, "--help", env={helptext.HELP_ENV: "short"}).startswith("Usage: karni ")


def test_a_terminal_keeps_the_full_help() -> None:
    class Terminal(io.StringIO):
        def isatty(self) -> bool:
            return True

    assert not helptext.wants_short(["--help"], stream=Terminal())
    assert helptext.wants_short(["--help"], stream=io.StringIO())
    assert not helptext.wants_short(["new", "--help-all"], stream=io.StringIO())


def test_help_all_after_a_double_dash_is_passed_through() -> None:
    assert helptext.without_help_all(["new", "--help-all"]) == ["new", "--help"]
    args = ["test", "--", "--help-all"]
    assert helptext.without_help_all(args) == args
    assert helptext.wants_short(args, stream=io.StringIO())


def test_every_command_has_its_short_line() -> None:
    root = typer.main.get_command(app)
    visible = {name for name, cmd in root.commands.items() if not cmd.hidden}  # type: ignore[attr-defined]
    assert visible == set(ROOT_SHORT_COMMANDS)


def _paths(command: Any, path: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    out = [path]
    for name, sub in getattr(command, "commands", {}).items():
        if not sub.hidden:
            out += _paths(sub, (*path, name))
    return out


def test_every_command_prints_plain_short_help(runner: CliRunner) -> None:
    for path in _paths(typer.main.get_command(app)):
        text = _help(runner, *path, "--help")
        assert text.startswith("Usage: karni"), path
        assert not any(box in text for box in BOXES), path
        assert "\\[" not in text, path


def test_first_sentence() -> None:
    assert helptext.first_sentence("Run it. It wraps `x`.") == "Run it"
    assert helptext.first_sentence("A list (e.g. a b). Then") == "A list (e.g. a b)"
    assert helptext.first_sentence("Pages ... (`karni make --list`)") == (
        "Pages ... (`karni make --list`)"
    )
    assert helptext.first_sentence(None) == ""
    assert helptext.first_sentence("Lists them.\n\nblank shows it") == "Lists them"
    assert helptext.first_sentence("Copies it. --no-copy leaves it") == "Copies it"
