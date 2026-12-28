"""Experimental. Short help for a program reading ``karni ... --help``.

A coding agent runs ``karni --help`` in a shell whose output is not a
terminal, and pays for every character again on each later step. There,
help is plain text: no box drawing and no padding, the command's first
paragraph and its examples, one line per argument, option and subcommand,
each cut to its first sentence. A person at a terminal keeps the full help.

Which one prints:

- ``--help-all`` in place of ``--help``: the full help, anywhere.
- ``KARNI_HELP=full`` or ``KARNI_HELP=short``: that one, anywhere.
- otherwise short when standard output is not a terminal.

Escape hatches: a command (or group) with a ``compact_help`` attribute prints
that text verbatim as its description, a group's ``compact_commands`` (name to
line) replaces the first sentences of its subcommands (the root ``karni`` sets
both), and
:func:`short_help` and :func:`render` are plain functions a caller can wrap.
"""

from __future__ import annotations

import inspect
import os
import re
import sys
from collections.abc import Iterator, Sequence
from typing import Any

#: The flag that asks for the full help where the short one would print.
HELP_ALL = "--help-all"
#: The environment variable that picks the help: ``full`` or ``short``.
HELP_ENV = "KARNI_HELP"

_SENTENCE_END = re.compile(r"(?<=[^.][.!?])\s+(?=[A-Z`(\"'-])")


def wants_short(args: Sequence[str], *, stream: Any = None) -> bool:
    """Whether this run prints the short help (see the module docstring)."""
    if HELP_ALL in _own_args(args):
        return False
    choice = os.environ.get(HELP_ENV, "").strip().lower()
    if choice in {"full", "short"}:
        return choice == "short"
    out = sys.stdout if stream is None else stream
    try:
        return not out.isatty()
    except (AttributeError, ValueError):
        return True


def without_help_all(args: Sequence[str]) -> list[str]:
    """``args`` with ``--help-all`` read as ``--help`` (never after ``--``)."""
    out: list[str] = []
    passthrough = False
    for arg in args:
        if arg == "--":
            passthrough = True
        out.append("--help" if arg == HELP_ALL and not passthrough else arg)
    return out


def _own_args(args: Sequence[str]) -> list[str]:
    own: list[str] = []
    for arg in args:
        if arg == "--":
            break
        own.append(arg)
    return own


def _plain(text: str) -> str:
    # A backslash before "[" keeps Rich from reading "[mcp]" in a help string as a style tag.
    return inspect.cleandoc(text).replace("\\[", "[")


def first_sentence(text: str | None) -> str:
    """The first sentence of ``text``'s first paragraph on one line, without its final period."""
    if not text:
        return ""
    paragraph = re.split(r"\n\s*\n", _plain(text).strip(), maxsplit=1)[0]
    head = _SENTENCE_END.split(" ".join(paragraph.split()), maxsplit=1)[0]
    return head[:-1] if head.endswith(".") and not head.endswith("..") else head


def description(command: Any) -> str:
    """The command's first paragraph and its ``Example:`` paragraphs, one line each."""
    own = getattr(command, "compact_help", None)
    if isinstance(own, str):
        return own.strip()
    text = _plain(command.help or "")
    paragraphs = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs:
        return ""
    kept = [paragraphs[0], *(p for p in paragraphs[1:] if p.startswith("Example"))]
    return "\n".join(kept)


def _value_hint(param: Any) -> str:
    if getattr(param, "is_flag", False) or getattr(param, "count", False):
        return ""
    from karni_cli.clidoc import _metavar

    return f" {_metavar(param)}"


def _param_line(param: Any) -> str | None:
    if getattr(param, "hidden", False):
        return None
    if param.param_type_name == "argument":
        name = (param.name or "").upper()
        if not param.required:
            name = f"[{name}]"
        if getattr(param, "nargs", 1) == -1:
            name += "..."
        help_ = first_sentence(getattr(param, "help", None))
        return f"{name}: {help_}" if help_ else name
    names = ", ".join([*param.opts, *param.secondary_opts])
    help_ = first_sentence(getattr(param, "help", None))
    line = f"{names}{_value_hint(param)}"
    return f"{line}: {help_}" if help_ else line


def _subcommands(command: Any, ctx: Any) -> Iterator[tuple[str, Any]]:
    names = command.list_commands(ctx) if hasattr(command, "list_commands") else []
    for name in names:
        sub = command.get_command(ctx, name)
        if sub is not None and not getattr(sub, "hidden", False):
            yield name, sub


def render(command: Any, ctx: Any) -> str:
    """The short help of ``command`` in ``ctx``: plain lines, no padding."""
    lines = ["Usage: " + " ".join([ctx.command_path, *command.collect_usage_pieces(ctx)])]
    desc = description(command)
    if desc:
        lines.append(desc)
    params = [line for p in command.get_params(ctx) if (line := _param_line(p))]
    params = [line for line in params if not line.startswith("--help")]
    arguments = [line for line in params if not line.startswith("-")]
    options = [line for line in params if line.startswith("-")]
    if arguments:
        lines += ["Arguments:", *arguments]
    if options:
        lines += ["Options:", *options]
    listed: dict[str, str] = getattr(command, "compact_commands", None) or {}
    subs = [
        f"{name}: {listed.get(name) or first_sentence(sub.short_help or sub.help)}"
        for name, sub in _subcommands(command, ctx)
    ]
    if subs:
        lines += ["Commands:", *subs]
    lines.append(f"Full help: {ctx.command_path} {HELP_ALL}")
    return "\n".join(lines) + "\n"


def short_help(base: type) -> type:
    """A subclass of the context class ``base`` whose ``get_help`` is :func:`render`."""
    cached = _CONTEXTS.get(base)
    if cached is not None:
        return cached

    def get_help(self: Any) -> str:
        return render(self.command, self)

    made = type(f"Short{base.__name__}", (base,), {"get_help": get_help})
    _CONTEXTS[base] = made
    return made


_CONTEXTS: dict[type, type] = {}


def use_short_help(command: Any) -> None:
    """Give ``command`` and every command under it the short help.

    Typer builds a fresh command tree for each run, so this changes that run
    only. Errors print plain too (no panels): ``rich_markup_mode`` is cleared.
    """
    command.context_class = short_help(command.context_class)
    if hasattr(command, "rich_markup_mode"):
        command.rich_markup_mode = None
    for sub in getattr(command, "commands", {}).values():
        use_short_help(sub)
