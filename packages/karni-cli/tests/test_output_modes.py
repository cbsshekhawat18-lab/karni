"""``karni --quiet`` and ``karni --json``: the output modes every command shares.

A command's own ``--quiet`` or ``--json`` is the same switch, the envelope
carries the codes, an error is never hidden, and the detail lines a command
marks drop out under ``--quiet`` (each file written, a model's field table).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import typer
from typer.testing import CliRunner

from karni_cli import output
from karni_cli.main import app

from .conftest import TEMPLATE

DESIGNS = Path(__file__).parent / "fixtures" / "designs"


def _run(*args: str) -> Any:
    return CliRunner().invoke(app, list(args))


def _karni(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """The real command in a fresh process: its exit code, stdout and stderr as a shell sees them."""
    return subprocess.run(
        [sys.executable, "-m", "karni_cli.main", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_global_flags_turn_on_each_commands_own_flags() -> None:
    root = typer.main.get_command(app)
    quiet = output.flag_defaults(root, quiet=True, as_json=False)
    assert quiet["check"] == {"quiet": True} and quiet["doctor"] == {"quiet": True}
    assert "rules" not in quiet  # no --quiet of its own: nothing to turn on
    as_json = output.flag_defaults(root, quiet=False, as_json=True)
    assert as_json["rules"]["as_json"] is True
    assert as_json["design"]["analyze"] == {"as_json": True}
    assert "check" not in as_json


def test_json_of_a_command_with_its_own_json_is_that_json_in_the_envelope() -> None:
    own = _run("rules", "--explain", "K101", "--json")
    wrapped = _run("--json", "rules", "--explain", "K101")
    assert own.exit_code == 0 and wrapped.exit_code == 0, wrapped.output
    found = json.loads(wrapped.output)
    assert found["command"] == "rules" and found["ok"] is True and found["exit_code"] == 0
    assert found["data"] == json.loads(own.output)
    assert found["codes"] == ["K101"] and "note" not in found


def test_json_of_a_command_without_its_own_says_so() -> None:
    found = json.loads(_run("--json", "rules", "--procedure", "new-model").output)
    # rules has --json, so its own JSON is the data
    assert found["data"]["name"] == "new-model"
    plain = _run("--json", "config", "list")
    assert plain.exit_code == 0, plain.output
    found = json.loads(plain.output)
    assert found["command"] == "config list" and found["ok"] is True
    assert found["note"] == output.TEXT_NOTE
    assert found["lines"] and all(isinstance(line, str) for line in found["lines"])


def test_an_error_carries_its_code_under_json_and_quiet(tmp_path: Path) -> None:
    plain = _karni(tmp_path, "make", "model", "Note", "title:str")
    quiet = _karni(tmp_path, "--quiet", "make", "model", "Note", "title:str")
    assert plain.returncode == quiet.returncode == 1
    assert "C001" in plain.stderr and quiet.stderr == plain.stderr  # --quiet never hides it
    as_json = _karni(tmp_path, "--json", "make", "model", "Note", "title:str")
    assert as_json.returncode == 1 and as_json.stderr == ""
    found = json.loads(as_json.stdout)  # one object on stdout, nothing else
    assert found["ok"] is False and found["exit_code"] == 1 and found["codes"] == ["C001"]
    assert found["lines"][0].startswith("error: C001: No manage.py found")


def test_json_reports_a_usage_error_and_refuses_a_live_command(tmp_path: Path) -> None:
    unknown = _karni(tmp_path, "--json", "make", "model")
    found = json.loads(unknown.stdout)
    assert unknown.returncode == found["exit_code"] == 2 and found["ok"] is False
    assert any(line.startswith("error: ") for line in found["lines"])
    live = _karni(tmp_path, "--json", "serve")
    found = json.loads(live.stdout)
    assert live.returncode == 1 and found["codes"] == ["C014"]


def test_the_flags_change_nothing_without_them() -> None:
    for args in (["rules"], ["rules", "--procedure", "site-from-design"], ["config", "list"]):
        assert _run(*args).output == _run(*args).output  # deterministic
    # A command's own flag alone works as before.
    assert json.loads(_run("rules", "--explain", "K101", "--json").output)["code"] == "K101"


def test_quiet_analysis_is_a_line_per_model_and_decision(tmp_path: Path) -> None:
    design = tmp_path / "design"
    shutil.copytree(DESIGNS / "school", design)
    full = _run("design", "analyze", str(design))
    quiet = _run("--quiet", "design", "analyze", str(design))
    assert full.exit_code == quiet.exit_code == 0, quiet.output
    assert "  slug      slug:title" in full.output  # the field table
    assert "  slug      slug:title" not in quiet.output
    assert "Teacher: 3 row(s), on teachers.html, confidence 1.00, 6 field(s)" in quiet.output
    assert "  1. Course.featured: " in quiet.output and "     - chosen by hand" not in quiet.output
    commands = [line for line in full.output.splitlines() if "karni make model" in line]
    assert commands and all(line in quiet.output for line in commands)  # nothing to act on lost
    assert len(quiet.output) < len(full.output) / 2


def test_quiet_new_from_a_design_prints_one_line_per_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    design = tmp_path / "design"
    shutil.copytree(DESIGNS / "bakery", design)
    args = ["new", "Crumb Site", "--design", str(design), "--no-staff-app", "--no-git"]
    full = CliRunner().invoke(app, [*args, "-o", str(tmp_path / "full")])
    quiet = CliRunner().invoke(app, ["--quiet", *args, "-o", str(tmp_path / "quiet")])
    assert full.exit_code == quiet.exit_code == 0, quiet.output
    assert "created  website/views.py" in full.output and "copied   " in full.output
    assert "created  " not in quiet.output and "copied   " not in quiet.output
    assert "\nwrote " in quiet.output and " file(s): " in quiet.output
    assert "copied 7 file(s) of the design into website/static/website/" in quiet.output
    # A warning stays, and so does the one step of the procedure.
    warning = "images: the size of 1 could not be read from its file"
    assert warning in full.output and warning in quiet.output
    for out in (full.output, quiet.output):
        assert "  4. Answer every decision in the map." in out
        assert "Steps 5 to 12: `karni rules --procedure site-from-design`" in out
        assert "  5. " not in out
    assert len(quiet.output) < len(full.output) * 0.6


def test_quiet_keeps_every_note_that_asks_for_something(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What Karni could not do, a file it kept and pages that disagree are not detail."""
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    made = _run("new", "Plain Site", "--no-staff-app", "--kind", "site", "-o", str(tmp_path))
    assert made.exit_code == 0, made.output
    project = tmp_path / "plain_site"
    settings = project / "config" / "settings.py"
    text = settings.read_text()
    middleware = "karni_site.middleware.RedirectMiddleware"
    lines = [line for line in text.splitlines() if middleware not in line]
    settings.write_text("\n".join(lines).replace("# karni:middleware", "# mine") + "\n")
    design = tmp_path / "design"
    shutil.copytree(DESIGNS / "bakery", design)
    monkeypatch.chdir(project)
    first = _run("--quiet", "import", "design", str(design), "--app", "website", "--editable")
    assert first.exit_code == 0, first.output
    assert f"add {middleware!r} to MIDDLEWARE" in first.output
    theme = project / "karni-theme.css"
    theme.write_text(theme.read_text() + "/* the project's own */\n")
    css = design / "css" / "site.css"
    css.write_text(css.read_text() + "\nbody { background: #fafafa; color: #112233; }\n")
    again = _run("--quiet", "import", "design", str(design), "--app", "website")
    assert again.exit_code == 0, again.output
    assert "admin theme: kept karni-theme.css, edited since Karni wrote it." in again.output
    # The import's own notes on a page stay, and its counts go.
    academy = _run("--quiet", "import", "design", str(DESIGNS / "academy"), "--editable", "--force")
    assert academy.exit_code == 0, academy.output
    assert "  - index.html:12: the navigation's links that differ in markup" in academy.output
    assert "editable: " not in academy.output
