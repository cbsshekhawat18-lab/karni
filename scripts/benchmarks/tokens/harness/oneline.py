"""The one-line mode: one sentence, an empty folder, and the harness's own three checks.

Both conditions get the same request and the same instruction; the Karni condition's prompt has
one more sentence, saying Karni is installed. Both start in an empty folder with Python and
Node on PATH. The run's virtualenv is outside the folder: plain has nothing extra in it, Karni
has ``karni``, ``karni-cli`` and the modules, installed from the wheels of the Karni starting
project (``run.py --build-starts``). The agent installs whatever else it needs.

After the agent stops, the harness finds the Django project (a ``manage.py``) and the frontend
(a ``package.json`` with a build script), and runs ``manage.py check``, ``manage.py migrate``
against SQLite, and ``npm run build``. A run succeeds when all three pass.
"""

from __future__ import annotations

import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

from . import acceptance, execute, paths, records, starts

TASKS = ("oneline-booking", "oneline-crm", "oneline-shop")
#: The three checks, in order. ``acceptance_total`` of an OnelineRecord is their count.
PARTS = ("check", "migrate", "build")


def prompt(tasks_dir: Path, task: str, condition: str) -> str:
    """The request, then the shared instruction (Karni adds one sentence at its end)."""
    request = (tasks_dir / task / "prompt.md").read_text().strip()
    instruction = (tasks_dir / "oneline-instruction.md").read_text().strip()
    if condition == "karni":
        instruction += " " + (tasks_dir / "oneline-karni.md").read_text().strip()
    return f"{request}\n\n{instruction}"


def start_for(condition: str) -> starts.Start:
    """An empty folder's start. Karni's carries the wheels of the Karni starting project."""
    if condition == "karni":
        built = starts.load("karni")
        return starts.Start("karni", Path(), built.wheelhouse, built.requirements)
    return starts.Start("plain", Path())


SKIP_DIRS = {"node_modules", ".git", "dist", "build"}


def project_python(project: Path, manage: Path, default: Path) -> Path:
    """The python of a virtualenv the agent made inside the project, else ``default``.

    An agent that installs Django into its own ``backend/.venv`` has a working project; the
    checks must run with that interpreter, on both sides alike. Of several, the one nearest
    ``manage.py`` wins (fewest path parts between them).
    """
    found: list[Path] = []
    for cfg in project.rglob("pyvenv.cfg"):
        rel = cfg.relative_to(project)
        if len(rel.parts) > 4 or SKIP_DIRS & set(rel.parts):
            continue
        python = cfg.parent / "bin" / "python"
        if python.exists():
            found.append(python)
    if not found:
        return default

    def distance(python: Path) -> tuple[int, str]:
        venv = python.parent.parent
        shared = len(Path(os.path.commonpath([venv, manage])).parts)
        return (len(venv.parts) - shared) + (len(manage.parts) - shared), str(venv)

    return min(found, key=distance)


def check(record: records.OnelineRecord, project: Path, python: Path, env: dict[str, str]) -> None:
    """Find the project, run the three checks, record each part and the measured inventory."""
    manage = acceptance.find_django(project)
    frontend = acceptance.find_frontend(project)
    problems: list[str] = []
    if manage is None:
        problems.append("no manage.py within two levels")
    else:
        record.django_dir = manage.relative_to(project).as_posix() if manage != project else ""
        own = project_python(project, manage, python)
        record.python_used = (
            "the run's venv" if own == python else own.parent.parent.relative_to(project).as_posix()
        )
        python = own
        record.check_ok, error = acceptance.run_step(
            [str(python), "manage.py", "check"], manage, env
        )
        problems += [error] if error else []
        problem = acceptance.migrate(manage, python, env)
        record.migrate_ok = not problem
        problems += [problem] if problem else []
    if frontend is None:
        problems.append("no package.json with a build script within two levels")
    else:
        record.frontend_dir = (
            frontend.relative_to(project).as_posix() if frontend != project else ""
        )
        record.build_ok, error = acceptance.run_step(["npm", "run", "build"], frontend, env)
        problems += [error] if error else []
    record.acceptance_passed = sum([record.check_ok, record.migrate_ok, record.build_ok])
    record.acceptance_total = len(PARTS)
    record.error = "; ".join(problems)
    if manage is not None:
        measure(record, project, python, manage, frontend)


def measure(
    record: records.OnelineRecord, project: Path, python: Path, manage: Path, frontend: Path | None
) -> None:
    """The finished project's inventory (inventory.measure_project), whether or not it passed."""
    import inventory

    try:
        record.inventory = inventory.measure_project(project, python, manage, frontend)
    except SystemExit as exc:  # the probe could not load the project: say so, keep the run
        record.inventory_error = str(exc)[-400:]


def save_stream(run_dir: Path, run_id: str) -> Path | None:
    """Keep the agent's stream (every step and its output) when the run folder goes.

    It is small, and it is what shows where a run's tokens went. Saved under the
    benchmark home's ``streams/``, never in the repository.
    """
    stream = run_dir / "stream.jsonl"
    if not stream.is_file():
        return None
    target = paths.home() / "streams" / f"{run_id}.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(stream, target)
    return target


def execute_run(
    task: str, condition: str, index: int, start: starts.Start, config: execute.Config,
    stamp: str | None = None,
) -> records.OnelineRecord:  # fmt: skip
    """One run, start to finish. It always returns a record, and a failure is a record too."""
    now = datetime.now(UTC)
    stamp = stamp or now.strftime("%Y%m%dT%H%M%S")
    run_id = execute.run_id_for(task, condition, index, stamp)
    record = records.OnelineRecord(
        run_id=run_id, task=task, condition=condition, index=index, model=config.model,
        started_at=now.isoformat(timespec="seconds"), karni_commit=config.karni_commit,
        agent_version=config.agent_version,
    )  # fmt: skip
    run_dir = paths.home() / "runs" / run_id
    try:
        if run_dir.exists():
            shutil.rmtree(run_dir)
        project = run_dir / "project"
        project.mkdir(parents=True)  # empty: no git, no files, no rules
        python = starts.make_venv(run_dir, start)  # the venv sits beside the folder, not in it
        mcp_config = run_dir / "mcp-empty.json"
        mcp_config.write_text('{"mcpServers": {}}\n')
        env = execute.project_env(run_dir, f"sqlite:///{run_dir / 'db.sqlite3'}", venv=True)
        command = execute.agent_command(
            config.agent, prompt(config.tasks_dir, task, condition), config.model, mcp_config
        )
        config.log(f"{run_id}: agent started (limit {config.limit_seconds:.0f}s)")
        record.exit_status, record.timed_out, record.wall_seconds = execute.run_agent(
            command, project, env, run_dir / "stream.jsonl", run_dir / "stderr.log",
            config.limit_seconds,
        )  # fmt: skip
        if not execute.apply_stream(record, run_dir / "stream.jsonl"):
            check(record, project, python, env)
    except Exception as exc:  # a crashed run is a failure in the data, never dropped
        record.error = record.error or f"{type(exc).__name__}: {exc}"
        if record.exit_status == "not-run":
            record.exit_status = "crash"
    finally:
        save_stream(run_dir, run_id)
        if not config.keep and run_dir.exists():
            shutil.rmtree(run_dir, ignore_errors=True)
    record.finish()
    records.append(record, config.data_file)
    if record.interrupted:
        config.log(
            f"{run_id}: INTERRUPTED ({record.interrupted_kind}): {record.interrupted_reason}"
        )
    else:
        config.log(
            f"{run_id}: {'ok' if record.success else 'FAILED'} "
            f"{record.acceptance_passed}/{record.acceptance_total} checks, "
            f"{record.wall_seconds:.0f}s"
        )
    return record


def describe(task: str, condition: str, index: int, config: execute.Config) -> str:
    """The plan line of a run, for --dry-run."""
    run_id = execute.run_id_for(task, condition, index, "<time>")
    text = prompt(config.tasks_dir, task, condition)
    command = execute.agent_command(config.agent, text, config.model, Path("<run>/mcp-empty.json"))
    return "\n".join([
        f"== {run_id}",
        "   start   an empty folder runs/" + run_id + "/project; venv beside it "
        + (
            "with karni, karni-cli and the modules"
            if condition == "karni"
            else "with nothing extra"
        ),
        f"   agent   (killed after {config.limit_seconds / 60:.0f} minutes) {' '.join(command)}",
        "   checks  find manage.py and a package.json with a build script; manage.py check; "
        "manage.py migrate (SQLite); npm run build; measure the inventory",
        f"   end     append one line to {config.data_file}",
    ])  # fmt: skip
