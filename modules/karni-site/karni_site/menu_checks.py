"""``SITE027``: a data migration or seed that creates a menu item its seed template has.

A menu follows its seed template (:func:`karni_site.menus.sync_menu`): a link added to
the template appears in the menu by itself. A data migration that creates the same
``MenuItem`` makes the link show twice, because the seed adds its own copy. This warning
reads the project's templates for the seed templates of ``{% get_menu ... seed="..." %}``
and the project's own migrations and ``seeds.py`` files for ``MenuItem`` rows they create, and
names a migration whose source writes the title of a link the seed has, as the item's
title. It reads source text only (nothing is rendered or run), so it can miss a title built
at run time and cannot tell a link the client later deleted.

It is a warning, printed and never a failure. The right way to add a link to a live site is
to add it to the seed template (the menu takes it), or to add it in the admin.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from karni_site.checks import template_dirs

if TYPE_CHECKING:
    from karni_site.menus import Link

CODE = "SITE027"
_SEED = re.compile(r"\{%-?\s*get_menu\s+[^%]*?seed\s*=\s*[\"']([^\"']+)[\"']")
_CREATES = re.compile(
    r"MenuItem\b[^\n]*\.(?:objects\.)?(?:get_or_create|update_or_create|create|bulk_create)\("
)


def _app_files(names: tuple[str, ...]) -> list[Path]:
    from django.apps import apps

    from karni_site.checks import _installed_elsewhere

    found: list[Path] = []
    for config in apps.get_app_configs():
        root = Path(config.path)
        if _installed_elsewhere(root):
            continue
        for name in names:
            found.extend(sorted(root.glob(name)))
    return found


def _titles(links: list[Link]) -> list[str]:
    out: list[str] = []
    for link in links:
        if link.title.strip():
            out.append(link.title.strip())
        out.extend(_titles(link.children))
    return out


def seed_titles() -> dict[str, list[str]]:
    """Each seed template named by a ``{% get_menu %}``, with the titles of its links."""
    from karni_site.menus import parse_links

    directories = template_dirs()
    names: set[str] = set()
    for directory in directories:
        for path in directory.rglob("*.html"):
            names.update(_SEED.findall(path.read_text(encoding="utf-8", errors="replace")))
    found: dict[str, list[str]] = {}
    for name in sorted(names):
        for directory in directories:
            seed = directory / name
            if seed.is_file():
                found[name] = _titles(parse_links(seed.read_text(encoding="utf-8")))
                break
    return found


def duplicates() -> list[str]:
    """One line per migration or seeds file that creates an item a seed template has."""
    seeds = seed_titles()
    if not seeds:
        return []
    lines: list[str] = []
    for path in _app_files(("migrations/*.py", "seeds.py")):
        source = path.read_text(encoding="utf-8", errors="replace")
        if "MenuItem" not in source or not _CREATES.search(source):
            continue
        for name, titles in seeds.items():
            same = [t for t in titles if re.search(rf"[\"']{re.escape(t)}[\"']", source)]
            if same:
                shown = ", ".join(f"{t!r}" for t in same[:3])
                lines.append(
                    f"{path.parent.name}/{path.name} creates menu item(s) {shown}, which {name} has"
                )
    return lines


def warning() -> str | None:
    """The ``SITE027`` text for ``karni check``, or ``None``."""
    found = duplicates()
    if not found:
        return None
    return (
        f"{CODE}: {'; '.join(found)}. A menu follows its seed template, so the link shows "
        "twice. Add a link to the seed template (or in the admin), never in a migration."
    )
