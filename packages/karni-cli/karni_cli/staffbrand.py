"""Experimental. The staff app (``frontend/``) wears the site's brand: its name, logo and favicon.

A site made from a design keeps its name, logo and favicon as the defaults
of one ``{% site_defaults name="..." logo="..." favicon="..." %}`` in the
site app's ``base.html`` (``karni import design --editable`` writes it), with
the pictures as the site app's static files. :func:`apply` gives the staff app
the same brand, as ``karni-theme.css`` gives it the design's palette:

* the logo and the favicon are copied into ``frontend/public/`` (``logo.<ext>``,
  ``favicon.<ext>``), and the scaffold's placeholder ``favicon.svg`` goes;
* ``index.html`` gets the name as its ``<title>`` and the favicon's ``<link>``;
* ``src/layout.tsx``'s side menu shows the logo and the name instead of the
  placeholder square and the project's name.

``karni new --design``, ``karni import design`` (on a project with a staff
app) and ``karni add staff-app`` call it, so a later import brings a new logo
along. It edits a file only where it still holds the scaffold's text, or the
brand an earlier run wrote. A file edited since is left alone, and the report
says what to change by hand.

Override / escape hatch: edit the three files. Once ``layout.tsx`` or
``index.html`` no longer holds the scaffold's text or the brand block, no
later run changes them.
"""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

__all__ = ["Brand", "apply", "site_brand"]

FRONTEND = "frontend"
_SITE_DEFAULTS = re.compile(r"\{%\s*site_defaults\s+(?P<args>.*?)%\}", re.DOTALL)
_ARG = re.compile(r'(?P<key>\w+)="(?P<value>(?:[^"\\]|\\.)*)"')
#: The side menu's brand: the scaffold's placeholder, or the block this module wrote.
_PLACEHOLDER = re.compile(
    r"(?P<indent>[ \t]*)// Your brand goes here:.*?\n"
    r"(?:[ \t]*//.*\n)*"
    r"[ \t]*sidebarHeader=\{\n"
    r"[ \t]*<span className=\"flex items-center gap-2 px-3 text-lg font-semibold\">\n"
    r"[ \t]*<span aria-hidden=\"true\" className=\"h-6 w-6 rounded-md bg-primary\" />\n"
    r".*?\n"
    r"[ \t]*</span>\n"
    r"[ \t]*\}\n"
)
_MARK = "// The site's logo and name, from the design"
_WRITTEN = re.compile(
    r"(?P<indent>[ \t]*)" + re.escape(_MARK) + r".*\n"
    r"(?:[ \t]*//.*\n)*"
    r"[ \t]*sidebarHeader=\{\n(?:.*\n)*?[ \t]*\}\n"
)
_TITLE = re.compile(r"<title>.*?</title>", re.DOTALL)
_ICON = re.compile(
    r"(?:[ \t]*<!--[^>]*favicon[^>]*-->\n)?(?P<indent>[ \t]*)<link rel=\"icon\"[^>]*/?>\n"
)
_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


@dataclass(frozen=True)
class Brand:
    """What the site calls itself and the static files of its logo and favicon."""

    name: str
    logo: Path | None = None
    favicon: Path | None = None


def _static_file(root: Path, rel: str) -> Path | None:
    """The file a ``{% static %}`` path names in one of the project's apps, or ``None``."""
    rel = rel.strip().lstrip("/")
    if not rel or ".." in Path(rel).parts:
        return None
    for candidate in sorted(root.glob(f"*/static/{rel}")):
        if candidate.is_file():
            return candidate
    return None


def site_brand(root: Path) -> Brand | None:
    """The brand ``{% site_defaults %}`` gives in a site app's ``base.html``, or ``None``.

    Only a default with a value counts: a site whose base.html names no name
    has no brand to give.
    """
    for base in sorted(root.glob("*/templates/*/base.html")):
        try:
            text = base.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        found = _SITE_DEFAULTS.search(text)
        if found is None:
            continue
        values = {
            match["key"]: match["value"].replace('\\"', '"')
            for match in _ARG.finditer(found["args"])
        }
        name = values.get("name", "").strip()
        if not name:
            continue
        logo = _static_file(root, values.get("logo", ""))
        favicon = _static_file(root, values.get("favicon", "")) or logo
        return Brand(name=name, logo=logo, favicon=favicon)
    return None


def _copy(source: Path, target: Path) -> bool:
    """Copy ``source`` to ``target``; ``True`` when ``target`` changed."""
    if target.is_file() and target.read_bytes() == source.read_bytes():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return True


def _placeholder_icon() -> bytes | None:
    from karni_cli.scaffold import resolve_template

    try:
        template = resolve_template()
    except Exception:  # noqa: BLE001 - without the template the placeholder is simply kept
        return None
    for path in template.glob("*/frontend/public/favicon.svg"):
        return path.read_bytes()
    return None


def _header(indent: str, logo: str | None, name: str) -> str:
    inner = indent + "    "
    lines = [
        f"{indent}{_MARK} (karni import design writes it again;",
        f"{indent}// edit it, and the next import leaves it as it is).",
        f"{indent}sidebarHeader={{",
        f'{inner}<span className="flex items-center gap-2 px-3 text-lg font-semibold">',
    ]
    if logo is not None:
        lines.append(
            f'{inner}    <img src={{`${{import.meta.env.BASE_URL}}{logo}`}} alt="" '
            'className="h-8 w-auto" />'
        )
    lines += [f"{inner}    {{{json.dumps(name)}}}", f"{inner}</span>", f"{indent}}}"]
    return "\n".join(lines) + "\n"


def _layout(frontend: Path, logo: str | None, name: str) -> str:
    path = frontend / "src" / "layout.tsx"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return "src/layout.tsx: not found, so the side menu keeps its own brand."
    found = _WRITTEN.search(text) or _PLACEHOLDER.search(text)
    if found is None:
        return (
            "src/layout.tsx: edited since karni new, so its side menu was left as it is. Put "
            f"the logo (public/{logo}) and the name in its sidebarHeader yourself."
            if logo
            else "src/layout.tsx: edited since karni new, so its side menu was left as it is."
        )
    updated = text[: found.start()] + _header(found["indent"], logo, name) + text[found.end() :]
    if updated == text:
        return ""
    path.write_text(updated, encoding="utf-8")
    return "src/layout.tsx: the side menu shows the site's logo and name"


def _index(frontend: Path, icon: str | None, name: str) -> str:
    path = frontend / "index.html"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    escaped = name.replace("&", "&amp;").replace("<", "&lt;")
    updated = _TITLE.sub(f"<title>{escaped}</title>", text, count=1)
    if icon is not None:
        kind = _TYPES.get(Path(icon).suffix.lower(), "image/png")

        def link(match: re.Match[str]) -> str:
            return f'{match["indent"]}<link rel="icon" type="{kind}" href="/{icon}" />\n'

        updated = _ICON.sub(link, updated, count=1)
    if updated == text:
        return ""
    path.write_text(updated, encoding="utf-8")
    return "index.html: the site's name as its title" + (", its favicon" if icon else "")


def apply(root: Path, brand: Brand | None = None) -> list[str]:
    """Brand ``root``'s staff app from the site's design; the lines to report.

    Nothing happens without ``frontend/`` or without a brand (:func:`site_brand`).
    """
    frontend = root / FRONTEND
    if not (frontend / "package.json").is_file():
        return []
    brand = brand or site_brand(root)
    if brand is None:
        return []
    public = frontend / "public"
    lines: list[str] = []
    logo = icon = None
    if brand.logo is not None:
        logo = f"logo{brand.logo.suffix.lower()}"
        if _copy(brand.logo, public / logo):
            lines.append(f"public/{logo}: the site's logo")
    if brand.favicon is not None:
        icon = f"favicon{brand.favicon.suffix.lower()}"
        if _copy(brand.favicon, public / icon):
            lines.append(f"public/{icon}: the site's favicon")
        placeholder = public / "favicon.svg"
        if (
            icon != "favicon.svg"
            and placeholder.is_file()
            and placeholder.read_bytes() == _placeholder_icon()
        ):
            placeholder.unlink()
            lines.append("public/favicon.svg: the scaffold's placeholder, removed")
    lines += [_index(frontend, icon, brand.name), _layout(frontend, logo, brand.name)]
    return [f"staff app: {line}" for line in lines if line]
