"""Experimental. ``karni add admin-simple``: the simple admin's one dict in config/settings.py.

The simple admin is part of Karni itself (``karni.admin.simple``):
plain words in the menu, a dashboard of jobs and new rows, a sign-in page in
the design's colours, "Add new" buttons. It needs no service and no memory of
its own, so it is a preset of settings, not a module: adding it writes one
block, ``KARNI_ADMIN_SIMPLE = {...}``, and ``karni remove admin-simple`` takes
that block out again. A site project starts from karni-site's
``KARNI_SITE_ADMIN_SIMPLE`` (the website's words and pictures first, the
inbox, the content, the settings), any other project from every default.

Override / escape hatch: the block is the project's own. Change any key in
it, or delete it (or set ``KARNI_ADMIN_SIMPLE = None``) to turn the preset off.
"""

from __future__ import annotations

import re
from typing import Final

import typer

from karni_cli.project import CliError, require_project

#: The names ``karni add`` and ``karni remove`` take for the preset.
NAMES: Final = frozenset({"admin-simple", "admin_simple"})
SETTINGS: Final = "config/settings.py"
#: The block's first line and the comment its last line ends with.
HEAD: Final = "# --- The simple admin (karni add admin-simple) "
END: Final = "# karni:admin-simple"
_BLOCK = re.compile(rf"\n*^{re.escape(HEAD)}.*?{re.escape(END)}\n", re.DOTALL | re.MULTILINE)

_COMMENT = (
    f"{HEAD}{'-' * (88 - len(HEAD))}\n"
    "# One dict: the side menu in plain words, the dashboard's jobs and inbox (every model\n"
    "# with Karni.dashboard: a form's messages), the sign-in page's words and picture, the\n"
    "# add buttons' words. Its colours are the design's (KARNI_THEME_CSS). Every key:\n"
    "# docs/admin.md, 'The simple admin'. karni remove admin-simple takes this block out.\n"
)
SITE_BLOCK: Final = (
    _COMMENT + "KARNI_ADMIN_SIMPLE = {\n"
    "    **KARNI_SITE_ADMIN_SIMPLE,  # noqa: F821 (karni-site's menu, jobs, help, page names)\n"
    '    "sign_in": {"text": "Sign in to manage the website.", "picture": ""},\n'
    "}  " + END + "\n"
)
APP_BLOCK: Final = (
    _COMMENT + "KARNI_ADMIN_SIMPLE = {\n"
    '    "sign_in": {"text": "", "picture": ""},\n'
    "}  " + END + "\n"
)


def with_admin_simple(text: str) -> str | None:
    """Settings ``text`` with the preset's block at the end, ``None`` when it is there already.

    A site project (karni-site in its apps) starts from ``KARNI_SITE_ADMIN_SIMPLE``.
    """
    if END in text or re.search(r"^KARNI_ADMIN_SIMPLE\s*=", text, re.MULTILINE):
        return None
    block = SITE_BLOCK if '"karni_site"' in text else APP_BLOCK
    return text.rstrip("\n") + "\n\n" + block


def without_admin_simple(text: str) -> str | None:
    """Settings ``text`` without the block ``karni add admin-simple`` wrote, ``None`` if absent."""
    updated, count = _BLOCK.subn("\n", text, count=1)
    if not count:
        return None
    return updated.rstrip("\n") + "\n"


def _settings_path() -> tuple[str, str]:
    project = require_project()
    path = project / SETTINGS
    if not path.is_file():
        raise CliError(f"{path} not found.", code="C001")
    return str(path), path.read_text(encoding="utf-8")


def add() -> None:
    """Write the block and say what comes next, in a few lines."""
    path, text = _settings_path()
    updated = with_admin_simple(text)
    if updated is None:
        typer.echo(f"KARNI_ADMIN_SIMPLE: already in {SETTINGS}. Nothing was changed.")
        return
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(updated)
    typer.echo(f"KARNI_ADMIN_SIMPLE: written to {SETTINGS}.")
    typer.echo("Set its sign_in picture and words there; colours come from KARNI_THEME_CSS.")
    typer.echo("Open the admin to see it. Its keys: karni explain KARNI_ADMIN_SIMPLE")


def remove(*, dry_run: bool = False) -> None:
    """Take the block out again (``dry_run``: say so, and write nothing)."""
    path, text = _settings_path()
    updated = without_admin_simple(text)
    if updated is None:
        typer.echo(f"KARNI_ADMIN_SIMPLE: no block from karni add admin-simple in {SETTINGS}.")
        return
    if dry_run:
        typer.echo(f"KARNI_ADMIN_SIMPLE: would be taken out of {SETTINGS}. Nothing was written.")
        return
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(updated)
    typer.echo(f"KARNI_ADMIN_SIMPLE: taken out of {SETTINGS}. The admin is the default again.")
