"""Experimental. The database of a new project's runs on this machine.

``karni new`` asks one question of the machine: does a PostgreSQL answer on
127.0.0.1 (:func:`karni_cli.services.find_local`: a short TCP connect and an
SSLRequest, nothing read, created or logged on the server). When none does,
the project gets a ``.env`` that runs with Python and Node only:
``DATABASE_URL`` names a SQLite file and ``KARNI_SINGLE_PROCESS`` keeps the
cache in memory and runs Celery tasks in the process. Docker and the
production stack are not touched: ``cp .env.example .env`` replaces the file.

Override / escape hatch: ``karni new --database sqlite|postgres`` or
``KARNI_NEW_DATABASE``. A ``DATABASE_URL`` in the environment wins over any
``.env``, so ``auto`` writes none then. An existing ``.env`` is never changed.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from karni_cli import services
from karni_cli.project import CliError

__all__ = [
    "CHOICES",
    "DATABASE_URL",
    "ENV_SWITCH",
    "postgres_reachable",
    "use_sqlite",
    "write_env",
]

ENV_SWITCH = "KARNI_NEW_DATABASE"
CHOICES = ("auto", "sqlite", "postgres")
#: Under ``data/``, which the scaffold's .gitignore leaves out of the repository.
DATABASE_URL = "sqlite:///data/db.sqlite3"


def use_sqlite(choice: str | None = None) -> bool:
    """Whether the new project's ``.env`` should name SQLite.

    ``choice`` is ``--database``, else ``KARNI_NEW_DATABASE``, else ``auto``.
    """
    picked = (choice or os.environ.get(ENV_SWITCH, "").strip() or "auto").lower()
    if picked not in CHOICES:
        raise CliError(
            f"--database (or {ENV_SWITCH}) {picked!r} is not one of {', '.join(CHOICES)}.",
            code="C106",
        )
    if picked != "auto":
        return picked == "sqlite"
    if "DATABASE_URL" in os.environ:
        return False
    return not postgres_reachable()


def postgres_reachable() -> bool:
    """Whether a PostgreSQL answers on 127.0.0.1 at its default port."""
    return services.find_local("postgres") is not None


def _local_env(example: str) -> str:
    """``.env.example`` with SQLite, no Redis and one process."""
    text = re.sub(r"(?m)^DATABASE_URL=.*$", f"DATABASE_URL={DATABASE_URL}", example, count=1)
    if text == example:
        text += f"\nDATABASE_URL={DATABASE_URL}\n"
    text = re.sub(r"(?m)^(REDIS_URL=)", r"# \1", text)
    return (
        "# Written by karni new for runs on this machine without PostgreSQL or Redis.\n"
        "# For the docker compose stack, replace this file: cp .env.example .env\n"
        "KARNI_SINGLE_PROCESS=True\n" + text
    )


def write_env(project: Path) -> str | None:
    """Write ``<project>/.env`` for SQLite; the line that says so (``None``: it has one)."""
    target = project / ".env"
    if target.exists():
        return None
    example = project / ".env.example"
    text = example.read_text(encoding="utf-8") if example.is_file() else ""
    target.write_text(_local_env(text), encoding="utf-8")
    (project / "data").mkdir(exist_ok=True)
    return (
        "Database: .env uses SQLite (data/db.sqlite3) and one process, no PostgreSQL or Redis "
        "(--database postgres leaves it out)."
    )
