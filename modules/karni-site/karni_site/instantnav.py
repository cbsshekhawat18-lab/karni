"""Experimental. Instant navigation between a site's pages (``KARNI_SITE_INSTANT_NAV``).

Off by default. On, ``{% karni_seo %}`` adds one tag to every page's head::

    <script src="/static/karni_site/nav.js" defer data-skip="/api/ /app/ /static/ /media/">

``karni_site/nav.js`` fetches a link to another page of the site while the
pointer rests on it and swaps the page in place on click: the title, the
description, the canonical link, the share tags, the JSON-LD, ``lang`` and the
body. Back and Forward work, and any error loads the page as usual. What it
leaves alone, and the events it sends: the comment at the top of the file
and docs/public-site.md.

``data-skip`` lists the paths whose links always load as usual: the API, the
staff app (the path of ``KARNI_FRONTEND_URL``, ``/app/`` by default), static
and media files, then ``KARNI_SITE_INSTANT_NAV_SKIP``. The admin is not in
it, as its path is kept secret in production: an answer without this script
in it (the admin's, the staff app's) loads as usual.

Override / escape hatch: ``KARNI_SITE_INSTANT_NAV_SKIP`` for more paths,
``data-no-swap`` on a link, or the setting off. :func:`script_tag` builds the
tag, for a template that does not use ``{% karni_seo %}``.
"""

from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import urlsplit

from django.conf import settings
from django.templatetags.static import static

from karni_site import conf

#: The static file, under the module's static folder.
SCRIPT = "karni_site/nav.js"  # its path while KARNI_WHITE_LABEL is off
SKIP_CODE = "SITE080"


def enabled() -> bool:
    """Whether ``KARNI_SITE_INSTANT_NAV`` is on."""
    return bool(conf.get("KARNI_SITE_INSTANT_NAV"))


def _path(value: Any, default: str = "") -> str:
    path = urlsplit(str(value or "")).path or default
    if not path.startswith("/"):
        path = "/" + path
    return path if path.endswith("/") else path + "/"


def skip_paths() -> list[str]:
    """The path prefixes whose links load as usual, in order, without repeats."""
    frontend = _path(getattr(settings, "KARNI_FRONTEND_URL", ""), "/app/")
    found = [
        "/api/",
        "/app/" if frontend == "/" else frontend,
        _path(getattr(settings, "STATIC_URL", ""), "/static/"),
        _path(getattr(settings, "MEDIA_URL", ""), "/media/"),
    ]
    extra = conf.get("KARNI_SITE_INSTANT_NAV_SKIP") or []
    if isinstance(extra, list | tuple):
        found += [str(path) for path in extra if str(path).startswith("/")]
    return list(dict.fromkeys(path for path in found if path != "/"))


def script_tag() -> str:
    """The ``<script>`` tag ``{% karni_seo %}`` adds, or ``""`` while the setting is off."""
    if not enabled():
        return ""
    from karni_site.whitelabel import static_path

    source = escape(static(static_path("nav.js")))
    skip = escape(" ".join(skip_paths()))
    return f'<script src="{source}" defer data-skip="{skip}"></script>'


def check_skip() -> list[str]:
    """``SITE080`` for ``karni check``: ``KARNI_SITE_INSTANT_NAV_SKIP`` holds paths from ``/``."""
    value = conf.get("KARNI_SITE_INSTANT_NAV_SKIP")
    if value in (None, [], ()):
        return []
    if not isinstance(value, list | tuple):
        return [
            f"{SKIP_CODE}: KARNI_SITE_INSTANT_NAV_SKIP is a {type(value).__name__}. It is a list "
            'of paths from the site\'s root: ["/downloads/"].'
        ]
    wrong = [str(path) for path in value if not str(path).startswith("/")]
    if not wrong:
        return []
    return [
        f"{SKIP_CODE}: KARNI_SITE_INSTANT_NAV_SKIP holds {wrong[0]!r}, which does not start "
        'with "/", so its links are still swapped. Write the path from the site\'s root: '
        f"{'/' + wrong[0].lstrip('/')!r}."
    ]
