"""The staff app of a site: ``karni add staff-app``, its lock, its brand and its menu.

* ``karni add staff-app`` writes, in a site made with ``--no-staff-app``, what
  ``karni new`` would have written: frontend/, the compose service, the theme
  where both the app and the admin read it, the production stack at /app/.
  It runs again safely.
* ``karni new`` completes the staff app's package-lock.json (``npm install
  --package-lock-only``), so ``npm ci`` accepts it.
* The staff app wears the design's name, logo and favicon, not the scaffold's
  placeholder square, project name and favicon.svg.
* A site's staff app is light only, with no theme switch and no theme script.
* The menu names each model's page after its verbose_name_plural.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from karni_cli import scaffold, staffbrand
from karni_cli.commands import staff_app
from karni_cli.main import app
from karni_cli.project import CliError

from .conftest import TEMPLATE

DESIGNS = Path(__file__).parent / "fixtures" / "designs"


def _new(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> Path:
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    result = CliRunner().invoke(app, ["new", *args, "--no-git", "-o", str(tmp_path)])
    assert result.exit_code == 0, f"{result.output}\n{result.exception!r}"
    return tmp_path / args[0].lower().replace(" ", "_")


def _add(project: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.chdir(project)
    result = CliRunner().invoke(app, ["add", "staff-app"])
    assert result.exit_code == 0, f"{result.output}\n{result.exception!r}"
    return result.output


def _site_without_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return _new(
        tmp_path, monkeypatch, "Plain Bakery", "--no-staff-app", "--design", str(DESIGNS / "bakery")
    )


def test_add_staff_app_writes_what_karni_new_would_have(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _site_without_app(tmp_path, monkeypatch)
    assert not (project / "frontend").exists()
    theme = (project / "karni-theme.css").read_text()
    out = _add(project, monkeypatch)
    frontend = project / "frontend"
    assert (frontend / "package.json").is_file() and (frontend / "src" / "layout.tsx").is_file()
    assert '"name": "plain_bakery-frontend"' in (frontend / "package.json").read_text()
    compose = (project / "docker-compose.yml").read_text()
    assert "\n  frontend:\n    build:\n      context: ./frontend\n" in compose
    assert compose.rstrip().endswith("  frontend_node_modules:")
    # The design's theme moves to where the staff app and the admin both read it.
    assert not (project / "karni-theme.css").exists()
    assert (frontend / "src" / "karni-theme.css").read_text() == theme
    assert 'import "./karni-theme.css";' in (frontend / "src" / "main.tsx").read_text()
    assert "KARNI_THEME_CSS" not in (project / "config" / "settings.py").read_text()
    # The production stack serves the app at /app/, as karni new writes it for a staff app.
    assert "handle /app/* {" in (project / "Caddyfile").read_text()
    assert "AGENTS.md: refreshed" in out
    assert (
        "Staff also have the React staff app in `frontend/`" in (project / "AGENTS.md").read_text()
    )
    # Once is enough: a second run changes nothing.
    before = {path: path.read_bytes() for path in project.rglob("*") if path.is_file()}
    assert "the staff app is there already. Nothing was changed." in _add(project, monkeypatch)
    after = {path: path.read_bytes() for path in project.rglob("*") if path.is_file()}
    assert after == before


def test_add_staff_app_keeps_a_production_stack_edited_by_hand(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _site_without_app(tmp_path, monkeypatch)
    caddyfile = project / "Caddyfile"
    caddyfile.write_text(caddyfile.read_text() + "# mine\n")
    out = _add(project, monkeypatch)
    assert "changed since karni new, so left as they are" in out
    assert caddyfile.read_text().endswith("# mine\n")


def test_add_staff_app_refuses_a_frontend_folder_that_is_not_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _site_without_app(tmp_path, monkeypatch)
    (project / "frontend").mkdir()
    (project / "frontend" / "notes.txt").write_text("mine")
    monkeypatch.chdir(project)
    result = CliRunner().invoke(app, ["add", "staff-app"])
    assert isinstance(result.exception, CliError) and result.exception.code == "C920"
    assert (project / "frontend" / "notes.txt").read_text() == "mine"


def test_the_staff_app_wears_the_designs_name_logo_and_favicon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _new(tmp_path, monkeypatch, "Crumb Site", "--design", str(DESIGNS / "bakery"))
    frontend = project / "frontend"
    layout = (frontend / "src" / "layout.tsx").read_text()
    assert 'className="h-6 w-6 rounded-md bg-primary"' not in layout  # the placeholder square
    assert "{`${import.meta.env.BASE_URL}logo.svg`}" in layout and '{"Crumb & Co"}' in layout
    assert "Crumb Site" not in layout
    index = (frontend / "index.html").read_text()
    assert "<title>Crumb &amp; Co</title>" in index and "placeholder" not in index
    logo = project / "website" / "static" / "website" / "img" / "logo.svg"
    assert (frontend / "public" / "logo.svg").read_bytes() == logo.read_bytes()
    assert (frontend / "public" / "favicon.svg").read_bytes() == logo.read_bytes()
    # Brand it again: nothing to say, nothing changed.
    assert staffbrand.apply(project) == []
    assert (frontend / "src" / "layout.tsx").read_text() == layout


def test_a_layout_edited_by_hand_keeps_its_own_brand(tmp_path: Path) -> None:
    frontend = tmp_path / "frontend"
    (frontend / "src").mkdir(parents=True)
    (frontend / "package.json").write_text("{}")
    (frontend / "src" / "layout.tsx").write_text("export default function AppLayout() {}\n")
    logo = tmp_path / "logo.png"
    logo.write_bytes(b"png")
    lines = staffbrand.apply(tmp_path, staffbrand.Brand(name="North Hall", logo=logo))
    assert "staff app: public/logo.png: the site's logo" in lines
    assert any("edited since karni new" in line for line in lines)
    assert (
        frontend / "src" / "layout.tsx"
    ).read_text() == "export default function AppLayout() {}\n"


def test_karni_new_completes_the_lock_so_npm_ci_accepts_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], Path]] = []

    def fake_npm(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        calls.append((argv, cwd))
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(scaffold, "run_npm", fake_npm)
    monkeypatch.setenv("KARNI_UI_SRC", "")
    project = _new(tmp_path, monkeypatch, "Lock Site", "--kind", "site")
    assert (scaffold.LOCK_COMMAND, project / "frontend") in calls


def test_a_lock_npm_cannot_complete_is_said_in_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def offline(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            argv,
            1,
            stdout="",
            stderr="npm error code ENOTFOUND\nnpm error network getaddrinfo ENOTFOUND registry\n"
            "npm error A complete log of this run can be found in: /x.log\n",
        )

    monkeypatch.setattr(scaffold, "run_npm", offline)
    assert scaffold.lock_frontend(tmp_path) == "network getaddrinfo ENOTFOUND registry"


@pytest.mark.parametrize(("kind", "light"), [("site", True), ("app", False)])
def test_a_sites_staff_app_is_light_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, light: bool
) -> None:
    frontend = _new(tmp_path, monkeypatch, "Theme Check", "--kind", kind) / "frontend"
    app_tsx = (frontend / "src" / "App.tsx").read_text()
    vite = (frontend / "vite.config.ts").read_text()
    assert ('<ThemeProvider only="light">' in app_tsx) is light
    assert ('karniTheme({ only: "light" })' in vite) is light
    assert ("karniTheme()" in vite) is not light
    assert "{%" not in app_tsx + vite


def test_the_menu_names_a_models_page_after_its_verbose_name_plural(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = _new(tmp_path, monkeypatch, "Menu Check") / "frontend" / "src" / "layout.tsx"
    text = layout.read_text()
    assert "const label = useRouteLabel();" in text and "        label,\n" in text


def test_the_names_karni_add_takes() -> None:
    assert {"staff-app", "staff_app"} == staff_app.NAMES
