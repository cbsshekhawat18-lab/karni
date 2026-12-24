"""``karni check`` on the forms: the forms the templates name and how they ask for them.

SITE020: every ``{% karni_form "<name>" %}`` names a form that exists.
SITE031: ``placeholders="..."`` names a field whose control has no placeholder (a select, a
radio group, a checkbox), so the text would never show. It is a warning, never a failure.
SITE051: the captcha's settings. SITE054: the privacy line (:func:`privacy_notes`).

A name is checked the way the tag resolves it (:func:`karni_site.forms.resolve_form`),
so a renamed model or a typo fails the build instead of the contact page.
A variable (``{% karni_form form_name %}``) is only known when the page renders.
"""

from __future__ import annotations

import re
from pathlib import Path

from django.utils.text import smart_split

__all__ = ["ignored_placeholders", "privacy_notes", "unknown_forms"]

_TAG = re.compile(r"\{%-?\s*karni_form\s+(.*?)\s*-?%\}", re.S)
#: How far after a tag a design's own privacy note is looked for, in characters.
_NEAR = 400
_OWN_NOTE = re.compile(r"privacy", re.I)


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


def privacy_notes() -> tuple[list[str], list[str]]:
    """``(failures, warnings)`` about the privacy line under each form (SITE054).

    A failure: ``KARNI_SITE_PRIVACY_URL`` names no page. Warnings, printed and never
    failing: forms on a site with no privacy page (no form shows the line), and a
    template that writes its own privacy note right after a tag that shows the line.
    """
    from karni.exceptions import KarniImproperlyConfigured

    from karni_site import conf
    from karni_site.checks import template_dirs
    from karni_site.forms import PRIVACY_CODE, privacy_url

    if not conf.get("KARNI_SITE_FORM_PRIVACY"):
        return [], []
    tags: list[tuple[Path, int, str, str]] = []
    for directory in template_dirs():
        for path in sorted(directory.rglob("*.html")):
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in _TAG.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                after = text[match.end() : match.end() + _NEAR]
                tags.append((path, line, match.group(1), after))
    if not tags:
        return [], []
    try:
        url = privacy_url()
    except KarniImproperlyConfigured as exc:
        return [f"{PRIVACY_CODE}: {exc.message}"], []
    if not url:
        path, line, _args, _after = tags[0]
        return [], [
            f"{PRIVACY_CODE}: {path}:{line}: the site's forms have no privacy line: no privacy "
            "page was found. Set KARNI_SITE_PRIVACY_URL, add the page, or set "
            "KARNI_SITE_FORM_PRIVACY = False."
        ]
    warnings: list[str] = []
    for path, line, args, after in tags:
        if "privacy=" in args:
            continue  # the tag decides: its own text, or off
        notes = _arguments(args)
        own = [notes[key] for key in ("before", "before_button", "after") if key in notes]
        if _OWN_NOTE.search(after) or any(_OWN_NOTE.search(note) for note in own):
            warnings.append(
                f"{PRIVACY_CODE}: {path}:{line}: the template has its own privacy note in or after "
                'this form, so it shows two. Write privacy="off" on the tag, or remove the note.'
            )
    return [], warnings
