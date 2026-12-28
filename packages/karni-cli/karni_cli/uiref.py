"""Experimental. ``karni explain ui [Name]``: what @karni/ui ships, from its manifest.

    karni explain ui                  every component and hook, one line each kind
    karni explain ui ResourceTable    its props, one line each: name, type, default
    karni explain ui useToast         its signature and the members of its result

The source is ``node_modules/@karni/ui/dist/manifest.json`` in the project's
``frontend/`` (or the current folder), which @karni/ui's build writes
(``packages/karni-ui/scripts/generate-manifest.mjs`` and ``manifest-props.mjs``):
the barrel's components and hooks, each component's props (type, required,
default) and each hook's signature. A coding agent reads it here instead of
``dist/*.d.ts``. Escape hatch: :func:`find_manifest` takes an explicit path.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from karni_cli.project import CliError, find_project

#: Where the manifest sits under a folder that installed @karni/ui.
MANIFEST = Path("node_modules") / "@karni" / "ui" / "dist" / "manifest.json"


def find_manifest(explicit: Path | None = None, *, start: Path | None = None) -> Path | None:
    """The manifest: ``explicit``, else the project's ``frontend/``, the project, or ``start``."""
    if explicit is not None:
        return explicit if explicit.is_file() else None
    here = (start or Path.cwd()).resolve()
    project = find_project(here)
    bases = [project / "frontend", project] if project is not None else []
    for base in [*bases, here / "frontend", here]:
        if (base / MANIFEST).is_file():
            return base / MANIFEST
    return None


def load(explicit: Path | None = None, *, start: Path | None = None) -> dict[str, Any]:
    """The manifest's data. :raises CliError: ``C377`` when there is none with props."""
    path = find_manifest(explicit, start=start)
    data: Any = None
    if path is not None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = None
    if not isinstance(data, dict) or not isinstance(data.get("props"), dict):
        where = f"{path} lists no props" if path is not None else f"no {MANIFEST.as_posix()} here"
        raise CliError(
            f"karni explain ui reads @karni/ui's manifest, and {where}. Run it inside the "
            "project after npm install in frontend/, with @karni/ui 0.8.1 or later.",
            code="C377",
        )
    return data


def render_index(data: dict[str, Any]) -> str:
    """Every component and hook, names only."""
    return "\n".join(
        [
            "@karni/ui components: " + " ".join(sorted(data.get("components") or [])),
            "Hooks: " + " ".join(sorted(data.get("hooks") or [])),
            "One: karni explain ui <Name> (its props, or a hook's signature).",
        ]
    )


def _prop_line(prop: dict[str, Any]) -> str:
    mark = "" if prop.get("required") else "?"
    default = f" = {prop['default']}" if "default" in prop else ""
    return f"  {prop['name']}{mark}: {prop['type']}{default}"


def render_component(name: str, entry: dict[str, Any]) -> str:
    """One component: one line per prop, then what it inherits."""
    props = entry.get("props") or []
    lines = [f"{name} props ({len(props)}, ? optional, = default):"]
    lines += [_prop_line(prop) for prop in props]
    inherited = int(entry.get("inherited") or 0)
    if inherited:
        sources = ", ".join(entry.get("from") or [])
        lines.append(f"  ...and {inherited} inherited" + (f" ({sources})" if sources else ""))
    return "\n".join(lines)


def render_hook(name: str, entry: dict[str, Any]) -> str:
    """One hook: its signature, then each member of its result."""
    lines = [f"{name}{entry.get('signature', '')}"]
    members = entry.get("returns") or []
    if members:
        lines.append("Returns:")
        lines += [f"  {member}" for member in members]
    return "\n".join(lines)


def explain(name: str | None, *, as_json: bool = False, start: Path | None = None) -> str:
    """``karni explain ui [name]``. :raises CliError: ``C376`` for an unknown name, or ``C377``."""
    data = load(start=start)
    if not name:
        if as_json:
            keys = ("components", "hooks")
            return json.dumps({key: data.get(key) or [] for key in keys}, indent=2)
        return render_index(data)
    props: dict[str, Any] = data.get("props") or {}
    signatures: dict[str, Any] = data.get("signatures") or {}
    names = {key.lower(): key for key in [*props, *signatures]}
    found = names.get(name.strip().lower())
    if found is None:
        raise CliError(
            f"@karni/ui has no component or hook {name.strip()!r}. `karni explain ui` lists them.",
            code="C376",
        )
    entry: dict[str, Any] = props[found] if found in props else signatures[found]
    if as_json:
        return json.dumps({"name": found, **entry}, indent=2)
    return render_component(found, entry) if found in props else render_hook(found, entry)
