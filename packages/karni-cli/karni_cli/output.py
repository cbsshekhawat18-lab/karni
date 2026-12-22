"""Experimental. The output modes every command shares: ``karni --quiet`` and ``karni --json``.

``karni --quiet <command>`` prints one line per step and every warning and
error with its code: a command leaves out the lines it prints with
:func:`detail` (each file a generator wrote, a model's field table, the rest
of a procedure). ``karni --json <command>`` prints one JSON object, the
shared envelope of :func:`envelope`::

    {"command": "import design", "ok": true, "exit_code": 0, "codes": [],
     "lines": ["..."], "note": "..."}

A command that has its own ``--json`` (``rules``, ``design analyze``,
``explain`` ...) or ``--quiet`` (``check``, ``doctor``) gets that option turned
on (:func:`flag_defaults`): the global flag is the same switch, not a second
one. Its own JSON is the envelope's ``data``. A command without one gives its
text output as ``lines``, and ``note`` says so. ``codes`` lists every code the
output names (``C101``, ``E805``, ``SITE016``), errors and warnings alike.

Without the flags nothing changes. Escape hatches: a command decides what is
detail (:func:`detail`), its own flags still work alone, and
:data:`LIVE_COMMANDS` names the commands ``--json`` refuses.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
import tempfile
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import IO, Any

import typer

#: An error or warning code in a line of output: C101, E805, K106, SITE016, PAY004.
CODE = re.compile(r"\b[A-Z]{1,6}\d{3}\b")
#: Commands that run until stopped or ask questions: ``--json`` cannot hold their
#: output in one object, so it refuses them (C014). ``--quiet`` runs them as they are.
LIVE_COMMANDS = frozenset({"serve", "shell", "mcp", "worker", "beat", "createsuperuser", "manage"})
#: ``note`` of an envelope whose command has no JSON of its own.
TEXT_NOTE = "this command has no JSON output of its own yet: lines are its text output"


@dataclass
class Mode:
    """The global output mode of the running command."""

    quiet: bool = False
    json: bool = False


_mode = Mode()


def mode() -> Mode:
    """The output mode ``karni --quiet`` / ``--json`` set for this run."""
    return _mode


def is_quiet() -> bool:
    return _mode.quiet


@contextlib.contextmanager
def using(*, quiet: bool = False, as_json: bool = False) -> Iterator[Mode]:
    """Run with the global output mode set, and put it back after."""
    global _mode
    saved = _mode
    _mode = Mode(quiet=quiet, json=as_json)
    try:
        yield _mode
    finally:
        _mode = saved


def detail(text: str = "", *, err: bool = False) -> None:
    """Print a line that only elaborates a step: ``--quiet`` leaves it out."""
    if not _mode.quiet:
        typer.echo(text, err=err)


def flag_defaults(command: Any, *, quiet: bool, as_json: bool) -> dict[str, Any]:
    """A click ``default_map`` that turns on each command's own ``--quiet`` and ``--json``.

    Walks the command tree under ``command``: an option spelled ``--quiet`` or
    ``--json`` defaults to on, so ``karni --json rules`` runs ``karni rules
    --json``. A subcommand's entry is nested under its name, as click looks it up.
    """
    wanted = {"--quiet"} if quiet else set()
    if as_json:
        wanted.add("--json")
    return _defaults(command, wanted)


def _defaults(command: Any, wanted: set[str]) -> dict[str, Any]:
    found: dict[str, Any] = {
        param.name: True
        for param in getattr(command, "params", [])
        if param.name and wanted & set(getattr(param, "opts", []))
    }
    for name, sub in (getattr(command, "commands", None) or {}).items():
        nested = _defaults(sub, wanted)
        if nested:
            found[name] = nested
    return found


def own_flag(command: Any, path: list[str], flag: str) -> bool:
    """Whether the command at ``path`` under ``command`` has its own option ``flag``."""
    for name in path:
        command = (getattr(command, "commands", None) or {}).get(name)
        if command is None:
            return False
    return any(flag in getattr(param, "opts", []) for param in getattr(command, "params", []))


def command_path(command: Any, args: list[str]) -> list[str]:
    """The subcommand names at the start of ``args`` (``["design", "analyze"]``)."""
    path: list[str] = []
    for arg in args:
        commands = getattr(command, "commands", None)
        if not commands or arg not in commands:
            break
        path.append(arg)
        command = commands[arg]
    return path


def codes_in(text: str) -> list[str]:
    """Every code ``text`` names, once each, in order."""
    return list(dict.fromkeys(CODE.findall(text)))


def envelope(
    command: str, exit_code: int, out: str, err: str = "", *, native: bool
) -> dict[str, Any]:
    """The one JSON object ``karni --json`` prints for a command.

    ``out`` and ``err`` are what it printed on stdout and stderr. ``native``: the
    command printed its own JSON, which becomes ``data`` when it parses (and
    stderr, if anything, ``lines``). Otherwise every line is in ``lines``, with
    :data:`TEXT_NOTE` when the command has no JSON of its own.
    """
    found: dict[str, Any] = {
        "command": command,
        "ok": exit_code == 0,
        "exit_code": exit_code,
        "codes": codes_in(out + "\n" + err),
    }
    text = out + ("\n" if out and not out.endswith("\n") else "") + err
    if native:
        with contextlib.suppress(ValueError):
            found["data"] = json.loads(out)
            text = err
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    if lines or "data" not in found:
        found["lines"] = lines
    if not native:
        found["note"] = TEXT_NOTE
    return found


@contextlib.contextmanager
def _captured() -> Iterator[tuple[IO[bytes], IO[bytes]]]:
    """Send everything printed, by this process and its children, to two temporary files."""
    sys.stdout.flush()
    sys.stderr.flush()
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        saved_fds = (os.dup(1), os.dup(2))
        saved_streams = (sys.stdout, sys.stderr)
        streams = [
            io.TextIOWrapper(
                os.fdopen(os.dup(sink.fileno()), "wb"), encoding="utf-8", line_buffering=True
            )
            for sink in (out, err)
        ]
        try:
            os.dup2(out.fileno(), 1)
            os.dup2(err.fileno(), 2)
            sys.stdout, sys.stderr = streams
            yield out, err
        finally:
            for stream in streams:
                stream.flush()
            sys.stdout, sys.stderr = saved_streams
            os.dup2(saved_fds[0], 1)
            os.dup2(saved_fds[1], 2)
            for fd in saved_fds:
                os.close(fd)
            for stream in streams:
                stream.close()


def _read(sink: IO[bytes]) -> str:
    sink.flush()
    sink.seek(0)
    return sink.read().decode("utf-8", errors="replace")


def run_as_json(
    command: str,
    invoke: Callable[[], Any],
    *,
    native: bool,
    error_type: type[Exception],
    exit_types: Mapping[type[BaseException], Callable[[Any], int]],
) -> None:
    """Run ``invoke`` with its output held back, then print its envelope.

    ``error_type`` is the CLI's coded error (printed as ``error: <code>: ...``).
    ``exit_types`` maps each exit exception to its exit code, and may print its
    message. The envelope goes to stdout, and the run exits with the command's
    exit code.
    """
    exit_code = 0
    with _captured() as (out, err):
        try:
            invoke()
        except error_type as exc:
            typer.echo(f"error: {exc}", err=True)
            exit_code = 1
        except tuple(exit_types) as exc:
            convert = next(f for kind, f in exit_types.items() if isinstance(exc, kind))
            exit_code = convert(exc)
        sys.stdout.flush()
        sys.stderr.flush()
        found = envelope(command, exit_code, _read(out), _read(err), native=native)
    typer.echo(json.dumps(found, indent=2, ensure_ascii=False))
    if exit_code:
        raise typer.Exit(exit_code)
