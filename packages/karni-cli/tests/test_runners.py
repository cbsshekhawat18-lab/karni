"""Runner commands: each must run exactly the documented command, through the
project interpreter, streaming output and propagating the exit code.

The subprocess layer is mocked (``project.run_process``), so these tests
assert the precise argv each runner would execute.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from karni_cli import project as project_mod
from karni_cli.main import app
from karni_cli.project import CliError


class Recorder:
    """Stands in for ``project.run_process``; records every call."""

    def __init__(self, returncode: int = 0) -> None:
        self.calls: list[dict[str, Any]] = []
        self.returncode = returncode

    def __call__(self, cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd[-2:] == ["-c", "import pytest"]:  # `karni test`'s probe: pytest is there
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        self.calls.append({"cmd": cmd, **kwargs})
        return subprocess.CompletedProcess(cmd, self.returncode, stdout="", stderr="")

    @property
    def cmd(self) -> list[str]:
        assert len(self.calls) == 1, self.calls
        return list(self.calls[0]["cmd"])


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project with a .venv (venv mode), cwd inside it, compose not running."""
    (tmp_path / "manage.py").write_text("")
    python = tmp_path / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(project_mod, "compose_service_running", lambda p, s: False)
    return tmp_path


@pytest.fixture
def docker_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project without a .venv whose compose stack is running (docker mode)."""
    (tmp_path / "manage.py").write_text("")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(project_mod, "compose_service_running", lambda p, s: True)
    return tmp_path


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    recorder = Recorder()
    monkeypatch.setattr(project_mod, "run_process", recorder)
    return recorder


def _py(project: Path) -> str:
    return str(project / ".venv" / "bin" / "python")


def _invoke(runner: CliRunner, *args: str) -> Any:
    return runner.invoke(app, list(args))


# venv mode: the exact command per runner


@pytest.fixture(autouse=True)
def _linux_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """The expected worker args are Linux's; macOS hosts add --pool=solo (tested below)."""
    monkeypatch.setattr("karni_cli.commands.worker.sys.platform", "linux")


def test_pool_args_give_a_mac_host_the_threads_pool_only() -> None:
    from karni_cli.commands.worker import pool_args

    assert pool_args(None, platform="darwin") == ["--pool=threads"]
    assert pool_args(["-Q", "high"], platform="darwin") == ["-Q", "high", "--pool=threads"]
    assert pool_args(["--pool=solo"], platform="darwin") == ["--pool=solo"]
    assert pool_args(["-P", "gevent"], platform="darwin") == ["-P", "gevent"]
    assert pool_args(["-Q", "high"], platform="linux") == ["-Q", "high"]
    assert pool_args(None, on_host=False, platform="darwin") == []  # docker runs Linux
    # --pool goes last, so it wins over a -P among the arguments, on every platform
    assert pool_args(["-P", "solo"], pool="threads", platform="linux") == [
        "-P",
        "solo",
        "--pool=threads",
    ]


@pytest.mark.parametrize(
    ("platform", "argv", "tail"),
    [
        ("darwin", ["worker"], ["--pool=threads"]),
        ("darwin", ["worker", "--pool", "solo"], ["--pool=solo"]),
        ("darwin", ["worker", "-P", "prefork"], ["--pool=prefork"]),
        ("linux", ["worker"], []),
        ("linux", ["worker", "--pool", "threads"], ["--pool=threads"]),
    ],
)
def test_worker_pool_flag_and_mac_default(
    runner: CliRunner,
    project: Path,
    run: Recorder,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    argv: list[str],
    tail: list[str],
) -> None:
    monkeypatch.setattr("karni_cli.commands.worker.sys.platform", platform)
    result = _invoke(runner, *argv)
    assert result.exit_code == 0, result.output
    assert run.cmd == [_py(project), "-m", "celery", "-A", "config", "worker", "-l", "info", *tail]


def test_worker_says_prefork_fails_on_a_mac(
    runner: CliRunner, project: Path, run: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("karni_cli.commands.worker.sys.platform", "darwin")
    result = _invoke(runner, "worker", "--pool", "prefork")
    assert result.exit_code == 0, result.output
    assert "prefork pool fails every task on macOS" in result.output


def test_worker_rejects_an_unknown_pool(runner: CliRunner, project: Path, run: Recorder) -> None:
    result = _invoke(runner, "worker", "--pool", "fork")
    assert result.exit_code != 0
    assert not run.calls


VENV_CASES: list[tuple[list[str], list[str]]] = [
    (["migrate"], ["manage.py", "migrate"]),
    (["migrate", "events", "0003", "--plan"], ["manage.py", "migrate", "events", "0003", "--plan"]),
    (["test"], ["-m", "pytest"]),
    (
        ["test", "tests/test_api.py", "-x", "-k", "create or update", "--lf"],
        ["-m", "pytest", "tests/test_api.py", "-x", "-k", "create or update", "--lf"],
    ),
    (["test", "--", "--help"], ["-m", "pytest", "--help"]),
    (["shell"], ["manage.py", "shell"]),
    (["shell", "-c", "print(1)"], ["manage.py", "shell", "-c", "print(1)"]),
    (["routes"], ["manage.py", "karni_routes"]),
    (["routes", "--json"], ["manage.py", "karni_routes", "--json"]),
    (["worker"], ["-m", "celery", "-A", "config", "worker", "-l", "info"]),
    (
        ["worker", "-A", "proj", "-l", "debug", "-Q", "high,low", "--concurrency=2"],
        [
            "-m",
            "celery",
            "-A",
            "proj",
            "worker",
            "-l",
            "debug",
            "-Q",
            "high,low",
            "--concurrency=2",
        ],
    ),
    (["beat"], ["-m", "celery", "-A", "config", "beat", "-l", "info"]),
    (["beat", "--loglevel", "warning"], ["-m", "celery", "-A", "config", "beat", "-l", "warning"]),
    (["schedule", "list"], ["manage.py", "karni_schedules"]),
    (["schedule", "list", "--json"], ["manage.py", "karni_schedules", "--json"]),
    (
        ["schedule", "run", "nightly-report"],
        ["manage.py", "karni_schedules", "--run", "nightly-report"],
    ),
    (["seed"], ["manage.py", "karni_seed"]),
    (
        ["seed", "--count", "20", "--seed", "42", "--reset", "--model", "events.Event"],
        [
            "manage.py",
            "karni_seed",
            "--count",
            "20",
            "--seed",
            "42",
            "--reset",
            "--model",
            "events.Event",
        ],
    ),
    (
        ["load", "content/site.json", "--dry-run", "--prune"],
        ["manage.py", "karni_load", "content/site.json", "--dry-run", "--prune"],
    ),
    (["content", "export"], ["manage.py", "karni_site_content_export", "--docx"]),
    (
        ["content", "export", "--md", "-o", "review.md", "--pages", "home,about", "--force"],
        [
            "manage.py",
            "karni_site_content_export",
            "--md",
            "--output",
            "review.md",
            "--pages",
            "home,about",
            "--force",
        ],
    ),
    (
        ["content", "import", "review.docx", "--dry-run", "--as", "a@example.com"],
        [
            "manage.py",
            "karni_site_content_import",
            "review.docx",
            "--dry-run",
            "--as",
            "a@example.com",
        ],
    ),
    (
        ["content", "import", "review.md", "--force", "--json"],
        ["manage.py", "karni_site_content_import", "review.md", "--force", "--json"],
    ),
    (
        ["publish", "nginx", "--root", "/srv/shop/shared/web"],
        ["manage.py", "karni_publish_web", "--server", "nginx", "--root", "/srv/shop/shared/web"],
    ),
    (["publish", "caddy"], ["manage.py", "karni_publish_web", "--server", "caddy"]),
    (["backup"], ["manage.py", "karni_backup", "run"]),
    (["backup", "list"], ["manage.py", "karni_backup", "list"]),
    (["restore", "--check"], ["manage.py", "karni_backup", "restore-check"]),
    (
        ["restore", "20261026T030000Z", "--check", "--keep"],
        ["manage.py", "karni_backup", "restore-check", "20261026T030000Z", "--keep"],
    ),
    (
        ["restore", "latest", "--clean"],
        ["manage.py", "karni_backup", "restore", "latest", "--clean"],
    ),
    (["createsuperuser"], ["manage.py", "createsuperuser"]),
    (
        ["createsuperuser", "--email", "a@example.com", "--noinput"],
        ["manage.py", "createsuperuser", "--email", "a@example.com", "--noinput"],
    ),
    (["manage", "showmigrations", "events"], ["manage.py", "showmigrations", "events"]),
    (["manage", "check", "--deploy"], ["manage.py", "check", "--deploy"]),
    (["manage", "--", "migrate", "--help"], ["manage.py", "migrate", "--help"]),
    (["manage"], ["manage.py"]),
    (["serve", "--local"], ["manage.py", "runserver", "127.0.0.1:8000"]),
    (
        ["serve", "--local", "--host", "0.0.0.0", "--port", "9000"],
        ["manage.py", "runserver", "0.0.0.0:9000"],
    ),
]


@pytest.mark.parametrize(("argv", "expected"), VENV_CASES)
def test_runner_runs_the_documented_command(
    runner: CliRunner, project: Path, run: Recorder, argv: list[str], expected: list[str]
) -> None:
    result = _invoke(runner, *argv)
    assert result.exit_code == 0, result.output
    assert run.cmd == [_py(project), *expected]
    call = run.calls[0]
    assert call["cwd"] == project
    assert call["capture"] is False  # output streams to the terminal


@pytest.mark.parametrize(
    "argv", [["migrate"], ["test"], ["schedule", "run", "x"], ["manage", "x"], ["seed"]]
)
def test_runner_propagates_the_exit_code(
    runner: CliRunner, project: Path, monkeypatch: pytest.MonkeyPatch, argv: list[str]
) -> None:
    monkeypatch.setattr(project_mod, "run_process", Recorder(returncode=3))
    assert _invoke(runner, *argv).exit_code == 3


# docker mode


def test_docker_mode_execs_in_the_compose_service(
    runner: CliRunner, docker_project: Path, run: Recorder
) -> None:
    result = _invoke(runner, "migrate", "--service", "web")
    assert result.exit_code == 0, result.output
    assert run.cmd == ["docker", "compose", "exec", "-T", "web", "python", "manage.py", "migrate"]


def test_interactive_runners_get_a_tty_in_a_terminal(
    runner: CliRunner, docker_project: Path, run: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(project_mod, "_tty", lambda: True)
    for argv, tail in [
        (["shell"], ["manage.py", "shell"]),
        (["test", "-x"], ["-m", "pytest", "-x"]),
        (["createsuperuser"], ["manage.py", "createsuperuser"]),
        (["worker"], ["-m", "celery", "-A", "config", "worker", "-l", "info"]),
        (["manage", "dbshell"], ["manage.py", "dbshell"]),
    ]:
        run.calls.clear()
        assert _invoke(runner, *argv).exit_code == 0
        assert run.cmd == ["docker", "compose", "exec", "django", "python", *tail]


def test_machine_output_runners_never_get_a_tty(
    runner: CliRunner, docker_project: Path, run: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(project_mod, "_tty", lambda: True)
    for argv in (["routes", "--json"], ["schedule", "list", "--json"], ["migrate"]):
        run.calls.clear()
        assert _invoke(runner, *argv).exit_code == 0
        assert run.cmd[:5] == ["docker", "compose", "exec", "-T", "django"]


def test_without_a_terminal_interactive_runners_keep_dash_t(
    runner: CliRunner, docker_project: Path, run: Recorder
) -> None:
    # CliRunner swaps in non-TTY streams, as an agent's subprocess would.
    assert _invoke(runner, "shell").exit_code == 0
    assert run.cmd == ["docker", "compose", "exec", "-T", "django", "python", "manage.py", "shell"]


def test_explicit_no_docker_wins_over_a_running_stack(
    runner: CliRunner, project: Path, run: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(project_mod, "compose_service_running", lambda p, s: True)
    assert _invoke(runner, "routes", "--no-docker").exit_code == 0
    assert run.cmd == [_py(project), "manage.py", "karni_routes"]


# serve


def test_serve_local_on_another_port_prints_the_proxy_line(
    runner: CliRunner, project: Path, run: Recorder
) -> None:
    (project / "frontend").mkdir()
    (project / "frontend" / "vite.config.ts").write_text("")
    result = _invoke(runner, "serve", "--local", "--port", "8020")
    assert result.exit_code == 0, result.output
    assert "cd frontend && KARNI_API_PROXY=http://127.0.0.1:8020 npm run dev" in result.output
    assert run.cmd == [_py(project), "manage.py", "runserver", "127.0.0.1:8020"]


def test_serve_local_proxy_line_reaches_a_bind_all_host(
    runner: CliRunner, project: Path, run: Recorder
) -> None:
    (project / "frontend").mkdir()
    (project / "frontend" / "vite.config.ts").write_text("")
    result = _invoke(runner, "serve", "--local", "--host", "0.0.0.0", "--port", "9000")
    assert "KARNI_API_PROXY=http://127.0.0.1:9000 npm run dev" in result.output


@pytest.mark.parametrize("frontend", [True, False])
def test_serve_local_prints_no_proxy_line_when_the_default_reaches_it(
    runner: CliRunner, project: Path, run: Recorder, frontend: bool
) -> None:
    if frontend:
        (project / "frontend").mkdir()
        (project / "frontend" / "vite.config.ts").write_text("")
        argv = ["serve", "--local", "--host", "0.0.0.0"]
    else:
        argv = ["serve", "--local", "--port", "8020"]  # no frontend to point anywhere
    result = _invoke(runner, *argv)
    assert result.exit_code == 0, result.output
    assert "KARNI_API_PROXY" not in result.output


# KARNI_DEV_PORT: one setting for runserver and the frontend's proxy

#: The scaffold's vite.config.ts, which reads KARNI_DEV_PORT and KARNI_API_PROXY.
SCAFFOLD_VITE = (
    Path(__file__).resolve().parents[3]
    / "templates"
    / "project"
    / "{{cookiecutter.project_slug}}"
    / "frontend"
    / "vite.config.ts"
)


@pytest.fixture
def frontend(project: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The project with the scaffold's vite.config.ts; no KARNI_* variable in the environment."""
    for name in ("KARNI_DEV_PORT", "KARNI_API_PROXY", "KARNI_DOTENV"):
        monkeypatch.delenv(name, raising=False)
    (project / "frontend").mkdir()
    (project / "frontend" / "vite.config.ts").write_text(SCAFFOLD_VITE.read_text())
    return project


def test_the_scaffold_vite_config_reads_the_dev_port_from_the_project_env() -> None:
    text = SCAFFOLD_VITE.read_text()
    assert 'loadEnv(mode, fileURLToPath(new URL("..", import.meta.url)), "KARNI_")' in text
    assert 'env.KARNI_API_PROXY || `http://127.0.0.1:${env.KARNI_DEV_PORT || "8000"}`' in text


def test_serve_local_runs_on_the_dev_port_from_env_file(
    runner: CliRunner, frontend: Path, run: Recorder
) -> None:
    (frontend / ".env").write_text("KARNI_DEV_PORT=8020\n")
    result = _invoke(runner, "serve", "--local")
    assert result.exit_code == 0, result.output
    assert run.cmd == [_py(frontend), "manage.py", "runserver", "127.0.0.1:8020"]
    assert "KARNI_API_PROXY" not in result.output  # the dev server reads the same port


def test_the_environment_beats_env_file_and_port_beats_both(
    runner: CliRunner, frontend: Path, run: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    (frontend / ".env").write_text("KARNI_DEV_PORT=8020\n")
    monkeypatch.setenv("KARNI_DEV_PORT", "8030")
    assert _invoke(runner, "serve", "--local").exit_code == 0
    assert run.calls[-1]["cmd"][-1] == "127.0.0.1:8030"
    result = _invoke(runner, "serve", "--local", "--port", "8040")
    assert run.calls[-1]["cmd"][-1] == "127.0.0.1:8040"
    assert "Set KARNI_DEV_PORT=8040 in .env" in result.output
    assert "KARNI_API_PROXY=http://127.0.0.1:8040 npm run dev" in result.output


def test_karni_api_proxy_wins_over_the_dev_port(
    runner: CliRunner, frontend: Path, run: Recorder
) -> None:
    (frontend / ".env").write_text("KARNI_DEV_PORT=8020\nKARNI_API_PROXY=http://127.0.0.1:9000\n")
    result = _invoke(runner, "serve", "--local")
    assert run.cmd[-1] == "127.0.0.1:8020"
    assert "the dev server proxies /api to http://127.0.0.1:9000" in result.output
    assert "Set KARNI_DEV_PORT" not in result.output  # it would not move the proxy
    assert "cd frontend && KARNI_API_PROXY=http://127.0.0.1:8020 npm run dev" in result.output


def test_an_older_frontend_config_gets_the_proxy_line(
    runner: CliRunner, frontend: Path, run: Recorder
) -> None:
    (frontend / "frontend" / "vite.config.ts").write_text(
        'const target = process.env.KARNI_API_PROXY ?? "http://127.0.0.1:8000";\n'
    )
    (frontend / ".env").write_text("KARNI_DEV_PORT=8020\n")
    result = _invoke(runner, "serve", "--local")
    assert run.cmd[-1] == "127.0.0.1:8020"
    assert "proxies /api to http://127.0.0.1:8000" in result.output
    assert "Set KARNI_DEV_PORT" not in result.output
    assert "KARNI_API_PROXY=http://127.0.0.1:8020 npm run dev" in result.output


@pytest.mark.parametrize("value", ["eighty", "0", "70000"])
def test_a_bad_dev_port_is_c007(
    runner: CliRunner, frontend: Path, run: Recorder, value: str
) -> None:
    (frontend / ".env").write_text(f"KARNI_DEV_PORT={value}\n")
    result = _invoke(runner, "serve", "--local")
    assert result.exit_code != 0
    assert isinstance(result.exception, CliError) and result.exception.code == "C007"
    assert f"KARNI_DEV_PORT='{value}' (from .env) is not a port number" in str(result.exception)
    assert run.calls == []


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["serve"], ["docker", "compose", "up"]),
        (["serve", "--build", "-d"], ["docker", "compose", "up", "--build", "--detach"]),
    ],
)
def test_serve_runs_docker_compose_up(
    runner: CliRunner, project: Path, run: Recorder, argv: list[str], expected: list[str]
) -> None:
    result = _invoke(runner, *argv)
    assert result.exit_code == 0, result.output
    assert run.cmd == expected
    assert run.calls[0]["cwd"] == project


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["serve", "--local", "--build"], "apply to docker compose"),
        (["serve", "--port", "9000"], "need --local"),
    ],
)
def test_serve_rejects_mismatched_options(
    runner: CliRunner, project: Path, run: Recorder, argv: list[str], message: str
) -> None:
    result = _invoke(runner, *argv)
    assert isinstance(result.exception, CliError)
    assert message in str(result.exception)
    assert run.calls == []


def test_serve_local_needs_a_venv(runner: CliRunner, docker_project: Path, run: Recorder) -> None:
    result = _invoke(runner, "serve", "--local")
    assert isinstance(result.exception, CliError)
    assert ".venv" in str(result.exception) and "drop --local" in str(result.exception)
    assert run.calls == []


def test_serve_without_docker_names_the_alternative(
    runner: CliRunner, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(*args: Any, **kwargs: Any) -> None:
        raise FileNotFoundError("docker")

    monkeypatch.setattr(project_mod, "run_process", missing)
    result = _invoke(runner, "serve")
    assert isinstance(result.exception, CliError)
    assert "karni serve --local" in str(result.exception)


# help and principles


@pytest.mark.parametrize(
    ("argv", "wraps"),
    [
        (["serve"], "docker compose up"),
        (["migrate"], "manage.py migrate"),
        (["test"], "python -m pytest"),
        (["shell"], "manage.py shell"),
        (["routes"], "manage.py karni_routes"),
        (["worker"], "celery -A config worker"),
        (["beat"], "celery -A config beat"),
        (["schedule"], "manage.py karni_schedules"),
        (["schedule", "list"], "manage.py karni_schedules"),
        (["schedule", "run"], "karni_schedules --run NAME"),
        (["createsuperuser"], "manage.py createsuperuser"),
        (["seed"], "manage.py karni_seed [ARGS]"),
        (["load"], "manage.py karni_load FILE [ARGS]"),
        (["content", "export"], "manage.py karni_site_content_export"),
        (["content", "import"], "manage.py karni_site_content_import FILE"),
        (["manage"], "manage.py ARGS"),
    ],
)
def test_help_states_what_each_runner_wraps(runner: CliRunner, argv: list[str], wraps: str) -> None:
    result = runner.invoke(app, [*argv, "--help-all"], env={"COLUMNS": "200"})
    assert result.exit_code == 0, result.output
    assert wraps in result.output


def test_runners_outside_a_project_fail_cleanly(
    runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run: Recorder
) -> None:
    monkeypatch.chdir(tmp_path)
    result = _invoke(runner, "migrate")
    assert isinstance(result.exception, CliError)
    assert run.calls == []


def test_the_cli_never_imports_django() -> None:
    code = "import sys, karni_cli.main; sys.exit('django' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_publish_refuses_an_unknown_web_server(
    runner: CliRunner, project: Path, run: Recorder
) -> None:
    result = _invoke(runner, "publish", "apache")
    assert result.exit_code != 0
    assert isinstance(result.exception, CliError) and result.exception.code == "C106"
    assert "caddy, nginx" in str(result.exception)
    assert not run.calls
