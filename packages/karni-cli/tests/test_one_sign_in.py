"""One sign-in for a site: the staff app shares the admin's session.

* A new site signs in with the session (``KARNI_AUTH_MODE=session``): in
  .env.example, in the production env file and as the settings' default, so
  signing in to the admin signs in to the staff app at /app/, and signing out
  of one signs out of both.
* A new app keeps JWT, as before.
* ``karni add staff-app`` changes no one's sign-in. It says which one the
  project uses, and for an older site on JWT, how to opt in.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from karni_cli.commands import staff_app
from karni_cli.main import app

from .conftest import TEMPLATE

SESSION_DEFAULT = 'KARNI_AUTH_MODE = os.environ.get("KARNI_AUTH_MODE", "session")'


def _new(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> Path:
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    result = CliRunner().invoke(app, ["new", *args, "--no-git", "-o", str(tmp_path)])
    assert result.exit_code == 0, f"{result.output}\n{result.exception!r}"
    return tmp_path / args[0].lower().replace(" ", "_")


def _env(project: Path, name: str) -> str | None:
    text = (project / name).read_text()
    match = re.search(r"^KARNI_AUTH_MODE=(.*)$", text, re.MULTILINE)
    return match.group(1) if match else None


def _add(project: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.chdir(project)
    result = CliRunner().invoke(app, ["add", "staff-app"])
    assert result.exit_code == 0, f"{result.output}\n{result.exception!r}"
    return result.output


def test_a_new_site_signs_in_with_the_admins_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _new(tmp_path, monkeypatch, "Corner Bakery", "--kind", "site")
    assert _env(project, ".env.example") == "session"
    assert _env(project, ".env.prod.example") == "session"
    settings = (project / "config" / "settings.py").read_text()
    # Above the call, which computes the apps and middleware from it.
    assert settings.index(SESSION_DEFAULT) < settings.index("karni_settings(globals())")
    assert "\nimport os\nfrom pathlib import Path\n" in settings
    compile(settings, "settings.py", "exec")
    assert staff_app.auth_mode(project) == "session"


def test_a_new_app_keeps_jwt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _new(tmp_path, monkeypatch, "Field Notes", "--kind", "app")
    assert _env(project, ".env.example") == "jwt"
    assert _env(project, ".env.prod.example") == "jwt"
    settings = (project / "config" / "settings.py").read_text()
    assert "KARNI_AUTH_MODE =" not in settings
    assert "import os" not in settings and '"""\n\nfrom pathlib import Path\n' in settings
    assert staff_app.auth_mode(project) == "jwt"


def test_add_staff_app_to_a_new_site_says_one_sign_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _new(tmp_path, monkeypatch, "Plain Bakery", "--kind", "site", "--no-staff-app")
    assert _env(project, ".env.example") == "session"
    out = _add(project, monkeypatch)
    assert "sign-in: session (KARNI_AUTH_MODE=session), one sign-in for the admin and" in out


def test_add_staff_app_leaves_an_older_sites_jwt_and_says_how_to_opt_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _new(tmp_path, monkeypatch, "Old Bakery", "--kind", "site", "--no-staff-app")
    # As a site made before 0.8.0: JWT in .env.example, no default in the settings.
    example = project / ".env.example"
    example.write_text(
        example.read_text().replace("KARNI_AUTH_MODE=session", "KARNI_AUTH_MODE=jwt")
    )
    settings = project / "config" / "settings.py"
    settings.write_text(settings.read_text().replace(SESSION_DEFAULT, ""))
    out = _add(project, monkeypatch)
    assert _env(project, ".env.example") == "jwt"
    assert "KARNI_AUTH_MODE =" not in settings.read_text()
    assert "uses KARNI_AUTH_MODE=jwt, so the staff app has a sign-in of its" in out
    assert "set KARNI_AUTH_MODE=session in .env, .env.example and the production" in " ".join(
        out.split()
    )


def test_the_settings_default_decides_when_env_example_says_nothing(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "settings.py").write_text(SESSION_DEFAULT + "\n")
    assert staff_app.auth_mode(tmp_path) == "session"
    (tmp_path / "config" / "settings.py").write_text("karni_settings(globals())\n")
    assert staff_app.auth_mode(tmp_path) == "jwt"
