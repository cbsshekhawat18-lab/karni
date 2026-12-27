"""Experimental. Preview a text block's unsaved change on the page that shows it.

The block form's *Preview* button posts the form here instead of saving it.
:func:`render` renders the page where the block's page was last shown
(:func:`karni_site.blocks.seen_at`) as a visitor sees it, signed out, with
the unsaved text in place (:func:`karni_site.blocks.previewing`). Nothing is
stored: not the block, not the page's cached blocks.

The answer is the page with a line on top that says it is a preview, marked
``noindex`` and ``no-store``. Its ``Content-Security-Policy`` is the page's
own, so the page's scripts and styles run as on the site.

Override / escape hatch: a ``preview_path`` in the form names another
address on this site, and :func:`render` can be called from a view of your
own.
"""

from __future__ import annotations

import re
from typing import Any

from django.http import HttpRequest, HttpResponse
from django.utils.html import escape
from django.utils.translation import gettext as _

from karni_site.blocks import previewing, seen_at

__all__ = ["render"]

_BODY = re.compile(rb"<body[^>]*>", re.IGNORECASE)
_KEPT_HEADERS = ("Content-Type", "Content-Security-Policy", "Content-Language")


def _banner() -> bytes:
    text = escape(_("Preview: this change is not saved. Close this tab to go back."))
    return f'<p role="status" data-karni-preview>{text}</p>'.encode()


def render(request: HttpRequest, key: str, html: str, path: str | None = None) -> HttpResponse:
    """The page at *path* (or where *key*'s page was last shown) with *key* showing *html*."""
    from django.test import Client

    from karni_site.models import Block

    target = path or seen_at(Block.page_of(key))
    if not target or not target.startswith("/") or target.startswith("//"):
        return HttpResponse(
            _(
                "No page has shown this block yet, so there is nothing to preview. Open the "
                "page on the site once, then preview again."
            ),
            status=404,
            content_type="text/plain; charset=utf-8",
        )
    client = Client(HTTP_HOST=request.get_host(), enforce_csrf_checks=True)
    with previewing({key: html}):
        page: Any = client.get(target, secure=request.is_secure())
    body = bytes(page.content)
    found = _BODY.search(body)
    if found is not None:
        body = body[: found.end()] + _banner() + body[found.end() :]
    else:
        body = _banner() + body
    answer = HttpResponse(body, status=page.status_code)
    for name in _KEPT_HEADERS:
        if page.has_header(name):
            answer[name] = page[name]
    answer["X-Robots-Tag"] = "noindex"
    answer["Cache-Control"] = "no-store"
    return answer
