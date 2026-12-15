"""``karni check`` on the forms: SITE020 every ``{% karni_form "<name>" %}`` names a form that
exists, SITE051 the captcha's settings, SITE054 the privacy line (:func:`privacy_notes`).

A name is checked the way the tag resolves it (:func:`karni_site.forms.resolve_form`),
so a renamed model or a typo fails the build instead of the contact page.
A variable (``{% karni_form form_name %}``) is only known when the page renders.
"""

from __future__ import annotations

import re
from pathlib import Path

from django.utils.text import smart_split

__all__ = ["privacy_notes", "unknown_forms"]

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
        if _OWN_NOTE.search(after):
            warnings.append(
                f"{PRIVACY_CODE}: {path}:{line}: the template has its own privacy note after "
                'this form, so it shows two. Write privacy="off" on the tag, or remove the note.'
            )
    return [], warnings
