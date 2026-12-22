"""SITE020 and SITE031 for ``karni check``: the forms the templates name and how they ask for them.

SITE020: every ``{% karni_form "<name>" %}`` names a form that exists.
SITE031: ``placeholders="..."`` names a field whose control has no placeholder (a select, a
radio group, a checkbox), so the text would never show. It is a warning, never a failure.

A name is checked the way the tag resolves it (:func:`karni_site.forms.resolve_form`),
so a renamed model or a typo fails the build instead of the contact page.
A variable (``{% karni_form form_name %}``) is only known when the page renders.
"""

from __future__ import annotations

import re

from django.utils.text import smart_split

__all__ = ["ignored_placeholders", "unknown_forms"]

_TAG = re.compile(r"\{%-?\s*karni_form\s+(.*?)\s*-?%\}", re.S)


def unknown_forms() -> list[str]:
    """``SITE020: <template>:<line>: ...`` for each tag whose form does not resolve."""
    from karni_site.checks import template_dirs
    from karni_site.forms import UnknownForm, resolve_form

    failures: list[str] = []
    for directory in template_dirs():
        for path in sorted(directory.rglob("*.html")):
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in _TAG.finditer(text):
                first = next(iter(smart_split(match.group(1))), "")
                if first[:1] not in "\"'" or first[-1:] != first[:1]:
                    continue  # a variable: only known when the page renders
                try:
                    resolve_form(first[1:-1])
                except UnknownForm as exc:
                    line = text.count("\n", 0, match.start()) + 1
                    failures.append(f"SITE020: {path}:{line}: {exc.message}")
    return failures


def _arguments(source: str) -> dict[str, str]:
    """``{"placeholders": "a: b", ...}`` of the tag's quoted ``key="value"`` arguments."""
    found: dict[str, str] = {}
    for bit in list(smart_split(source))[1:]:
        key, equals, value = bit.partition("=")
        if equals and value[:1] in "\"'" and value[-1:] == value[:1]:
            found[key] = value[1:-1]
    return found


def ignored_placeholders() -> list[str]:
    """``SITE031: <template>:<line>: ...`` for each placeholder given to a select or a choice."""
    from karni_site.checks import template_dirs
    from karni_site.forms import UnknownForm, resolve_form

    found: list[str] = []
    for directory in template_dirs():
        for path in sorted(directory.rglob("*.html")):
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in _TAG.finditer(text):
                first = next(iter(smart_split(match.group(1))), "")
                arguments = _arguments(match.group(1))
                if "placeholders" not in arguments or first[:1] not in "\"'":
                    continue
                try:
                    form = resolve_form(first[1:-1])
                except UnknownForm:
                    continue  # SITE020 says so
                widgets = {
                    key.strip(): value.strip()
                    for key, _colon, value in (
                        part.partition(":") for part in arguments.get("widgets", "").split("|")
                    )
                }
                by_name = dict(form.fields(None))
                for part in arguments["placeholders"].split("|"):
                    name = part.partition(":")[0].strip()
                    if name not in by_name:
                        continue
                    kind = widgets.get(name) or form.widget(name, by_name[name])[0]
                    if kind in {"input", "textarea"}:
                        continue
                    line = text.count("\n", 0, match.start()) + 1
                    found.append(
                        f"SITE031: {path}:{line}: placeholders names {name}, a {kind}: it has no "
                        f'placeholder. For a select, write choose="..." for its empty first option.'
                    )
    return found
