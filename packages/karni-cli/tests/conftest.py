from __future__ import annotations

import importlib
import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NoReturn

import pytest
from typer.testing import CliRunner

REPO_ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = REPO_ROOT / "templates" / "project"
MODULES = (
    "karni-payments",
    "karni-approvals",
    "karni-impersonation",
    "karni-site",
    "karni-charts",
    "karni-reports",
    "karni-ai",
    "karni-storage",
    "karni-commerce",
    "karni-game",
)
#: Set where every module is installed (CI's Python jobs): a test that needs a
#: module fails without it instead of skipping, so the coverage cannot drop out.
REQUIRE_MODULES = os.environ.get("KARNI_REQUIRE_MODULES") == "1"


def require_modules(*projects: str) -> None:
    """Skip the test, naming what to install, unless every optional module in ``projects`` is."""
    from importlib.metadata import PackageNotFoundError, distribution

    missing = []
    for project in projects or MODULES:
        try:
            distribution(project)
        except PackageNotFoundError:
            missing.append(project)
    if not missing:
        return
    install = " ".join(f"-e modules/{project}" for project in missing)
    reason = (
        f"needs {', '.join(missing)}, not installed. Install with: pip install {install} "
        "(make install installs every module)"
    )
    if REQUIRE_MODULES:
        pytest.fail(f"{reason}. KARNI_REQUIRE_MODULES=1 requires every module.")
    pytest.skip(reason)


#: For a test that runs git: skips, naming the cause, where git is not on PATH. A test that
#: needs a commit supplies its own identity (``git -c user.name=... -c user.email=...``).
requires_git = pytest.mark.skipif(shutil.which("git") is None, reason="needs git on PATH")


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def generated_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A real cookiecutter render of the repo template."""
    from cookiecutter.main import cookiecutter

    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    cookiecutter(
        str(TEMPLATE),
        no_input=True,
        extra_context={"project_name": "Acme Board"},
        output_dir=str(tmp_path),
    )
    project = tmp_path / "acme_board"
    assert project.is_dir()
    # Mirror `karni new`: the template carries no agent files; they are generated.
    from karni_cli.commands.new import write_agent_adapters

    write_agent_adapters(project)
    return project


@pytest.fixture(autouse=True)
def _no_ambient_templates_env(monkeypatch: pytest.MonkeyPatch):
    for var in ("KARNI_TEMPLATES", "KARNI_AGENT_SOURCE", "KARNI_UI_SRC"):
        if var in os.environ:
            monkeypatch.delenv(var)


@pytest.fixture(autouse=True)
def _plain_help_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rich renders typer's help as a styled, 80-column terminal under GitHub Actions.

    The suite asserts on the help text, so render it the way a pipe sees it:
    no colour codes and wide enough that no option or sentence wraps.
    """
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("TERM", "dumb")
    monkeypatch.setenv("COLUMNS", "200")


@pytest.fixture(autouse=True)
def _no_active_virtualenv(monkeypatch: pytest.MonkeyPatch) -> None:
    """The suite's expectations are for a project without an interpreter around it."""
    from karni_cli import project as project_mod

    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    # The suite's own interpreter has Django and karni; tests of that fallback restore it.
    monkeypatch.setattr(project_mod, "_running_interpreter", lambda: None)


@pytest.fixture(autouse=True, scope="session")
def _no_project_venv() -> Iterator[None]:
    """`karni new` makes no .venv in the suite (no network, no install): test_new_venv.py
    turns the step on with a fake runner. Session scope, so the module-scoped fixtures
    that run `karni new` see it too."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("KARNI_NEW_VENV", "0")
        yield


@pytest.fixture(autouse=True)
def _no_compose_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    """`karni add` and `karni make site` read a module's guidance through the project
    interpreter, else a running compose service: the suite never asks docker."""
    from karni_cli import catalog
    from karni_cli.commands import add as add_command

    monkeypatch.setattr(add_command, "compose_service_running", lambda project, service: False)
    monkeypatch.setattr(catalog, "compose_service_running", lambda project, service: False)


@pytest.fixture(autouse=True)
def _no_npm(monkeypatch: pytest.MonkeyPatch) -> None:
    """`karni new` never runs npm in the suite (an unbuilt checkout would build @karni/ui).

    The stub fails like a missing npm, so `karni new` warns and carries on;
    tests of the build path replace it.
    """
    from karni_cli import scaffold

    def no_npm(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, 127, stdout="", stderr="npm disabled in tests")

    monkeypatch.setattr(scaffold, "run_npm", no_npm)


@pytest.fixture(autouse=True, scope="session")
def _a_local_postgres() -> Iterator[None]:
    """`karni new` asks whether a PostgreSQL answers on this machine: the suite never
    connects. The environment switch covers subprocesses too, and
    test_new_local_database.py takes it off and fakes the answer."""
    from karni_cli import localdb

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(localdb.ENV_SWITCH, "postgres")
        patch.setattr(localdb, "postgres_reachable", lambda: True)
        yield


@pytest.fixture(autouse=True, scope="session")
def _no_build_install() -> Iterator[None]:
    """`karni build` installs nothing in the suite (no network). test_build_install.py
    turns it on with fake runners."""
    from karni_cli import build_install

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(build_install.ENV_SWITCH, "0")
        yield


#: Tests marked with it run the database guard's real probe (a subprocess
#: starting Django); every other test sees a database with nothing wrong.
DB_PROBE_MARKER = "db_probe"


@pytest.fixture(autouse=True)
def _no_db_probe(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The guard's probe would start the project's Django; the suite's projects have none."""
    from karni_cli import database

    monkeypatch.delenv(database.ENV, raising=False)
    monkeypatch.delenv("DJANGO_SETTINGS_MODULE", raising=False)
    if request.node.get_closest_marker(DB_PROBE_MARKER) is None:
        monkeypatch.setattr(database, "probe", lambda project, python, use: None)


# history providers: the suite runs with none, and none spawns anything

HISTORY_MARKER = "history_provider"


#: Tests marked with it build a recipe from scratch (karni new --recipe, every step of the
#: build). They are slow, so they run only when -m names them: pytest -m recipes (CI's recipes
#: job runs one per recipe).
RECIPES_MARKER = "recipes"
#: Tests marked with it build a game starter from scratch and run its checks (npm, a browser):
#: pytest -m starters (CI's starters job).
STARTERS_MARKER = "starters"

#: Recipes only the family tests use (tests/test_family_build.py): their files are a project's
#: code, collected by that project's own test run, never by this suite.
collect_ignore_glob = ["recipes/*"]


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", f"{HISTORY_MARKER}: the test runs a history provider's subprocess on purpose"
    )
    config.addinivalue_line(
        "markers", f"{DB_PROBE_MARKER}: the test runs the database guard's real probe"
    )
    config.addinivalue_line(
        "markers", f"{RECIPES_MARKER}: a recipe built from scratch, run only with -m recipes"
    )
    config.addinivalue_line(
        "markers", f"{STARTERS_MARKER}: a game starter built from scratch, only with -m starters"
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    chosen = str(config.getoption("markexpr") or "")
    for marker, what in ((RECIPES_MARKER, "a recipe"), (STARTERS_MARKER, "a game starter")):
        if marker in chosen:
            continue
        skip = pytest.mark.skip(reason=f"{what} built from scratch: run it with -m {marker}")
        for item in items:
            if item.get_closest_marker(marker) is not None:
                item.add_marker(skip)


def _spawns_chronicle(args: Any) -> bool:
    argv0 = args[0] if isinstance(args, list | tuple) and args else str(args).split(" ")[0]
    return Path(str(argv0)).name.split(".")[0] == "chronicle"


def _chronicle_classes() -> list[type]:
    """The built-in provider class as karni and as the karni-cli bundle load it."""
    from karni_cli import agent_data

    classes: list[type] = []
    for package in ("karni.agent", None):
        try:
            if package is None:
                bundled = agent_data._bundled()
                if bundled is None:
                    continue
                package = bundled.__name__
            module = importlib.import_module(f"{package}.history_chronicle")
        except ImportError:
            continue
        classes.append(module.ChronicleProvider)
    return classes


@pytest.fixture(autouse=True)
def _no_history_provider_subprocess(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Spec: the full suite passes with no provider set up, and no provider code runs.

    Any attempt to run Chronicle fails the test — whether or not a real
    ``chronicle`` is on this machine's PATH — unless it is marked
    ``history_provider``. ``pytest.fail`` raises a BaseException, so Karni's
    "a provider failure is no brief" handling cannot swallow it. Global
    config and forced rule conditions are isolated from the developer's.
    """
    monkeypatch.delenv("KARNI_AGENT_CONDITIONS", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".xdg-config"))
    if request.node.get_closest_marker(HISTORY_MARKER) is not None:
        return
    real_run = subprocess.run

    def guarded(args: Any, *a: Any, **kw: Any) -> Any:
        if _spawns_chronicle(args):
            pytest.fail(f"a history provider spawned {args!r} without opting in")
        return real_run(args, *a, **kw)

    def no_run(self: Any, repo: Path, args: list[str], command: str) -> NoReturn:
        pytest.fail(f"the Chronicle provider tried to run `chronicle {' '.join(args)}`")

    monkeypatch.setattr(subprocess, "run", guarded)
    for cls in _chronicle_classes():
        monkeypatch.setattr(cls, "_run", no_run)
