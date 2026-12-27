"""Experimental. ``KARNI_WHITE_LABEL``: a site that names only itself, not the tool.

Off by default: Karni's public pages say they run on Karni
(``KARNI_GENERATOR``) and keep Karni's names in their markup. On, every
place Karni writes its name into what a visitor or a sign-in screen sees
leaves it out:

* the ``<meta name="generator">`` tag (karni-site's :func:`karni_site.metadata.generator`);
* the admin's title when the project has no name of its own
  (:func:`site_title`), and the tool's mark as the admin logo
  (``KARNI_ADMIN_LOGO = "karni"``, :mod:`karni.conf.admin_logo`);
* karni-site's form classes, ids and data attributes, its scripts' static
  paths (served under another name by :class:`AliasFinder`) and the data
  attributes a design import wrote (:mod:`karni_site.whitelabel`).

Override / escape hatch: each of those has a setting of its own
(``KARNI_GENERATOR``, ``KARNI_ADMIN_TITLE``, ``KARNI_SITE_FORM_CLASSES``,
``KARNI_SITE_DATA_PREFIX``, ``KARNI_SITE_STATIC_DIR``), and
:class:`AliasFinder` serves any app's ``static_aliases()``.
"""

from __future__ import annotations

import builtins
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from django.contrib.staticfiles.finders import BaseFinder
from django.core.files.storage import FileSystemStorage

#: The project name ``karni.conf.base`` falls back to when ``PROJECT_NAME`` is not set.
DEFAULT_PROJECT_NAME = "karni-project"
#: The admin's title under the white label while the project has no name of its own.
NEUTRAL_ADMIN_TITLE = "Admin"


def enabled() -> bool:
    """Whether ``KARNI_WHITE_LABEL`` is on."""
    from django.conf import settings

    return bool(getattr(settings, "KARNI_WHITE_LABEL", False))


def site_title(request: Any = None) -> str:
    """``UNFOLD["SITE_TITLE"]`` and ``["SITE_HEADER"]``: ``KARNI_ADMIN_TITLE``, or its default.

    The default is ``"<PROJECT_NAME> admin"``. Under the white label a project
    without ``PROJECT_NAME`` gets ``"Admin"``, not the fallback name that holds
    the tool's.
    """
    from karni.conf.base import _ADMIN_TITLE

    title = os.environ.get("KARNI_ADMIN_TITLE") or _ADMIN_TITLE
    if enabled() and DEFAULT_PROJECT_NAME in title:
        return NEUTRAL_ADMIN_TITLE
    return title


class _OneFile(FileSystemStorage):
    """A storage that holds one file under one name: what collectstatic copies."""

    def __init__(self, source: Path) -> None:
        super().__init__(location=str(source.parent))
        self.source = source

    def path(self, name: str) -> str:
        return str(self.source)


def aliases() -> dict[str, str]:
    """Every installed app's ``static_aliases()``: served name -> the static file it serves."""
    from django.apps import apps

    found: dict[str, str] = {}
    for config in apps.get_app_configs():
        method = getattr(config, "static_aliases", None)
        if callable(method):
            found.update({str(k): str(v) for k, v in dict(method()).items()})
    return found


class AliasFinder(BaseFinder):
    """Serves a static file under a second name: an app's ``static_aliases()``.

    Listed in ``STATICFILES_FINDERS`` by ``karni_settings()``. karni-site
    uses it to serve its scripts from the site's own static folder under
    ``KARNI_WHITE_LABEL``. The source is found by the other finders, so
    ``collectstatic`` copies the file under both names.
    """

    def _source(self, path: str) -> str | None:
        from django.contrib.staticfiles import finders

        source = aliases().get(path)
        if source is None or source == path:
            return None
        found = finders.find(source)
        if isinstance(found, list):
            found = found[0] if found else None
        return str(found) if found else None

    def find(self, path: str, find_all: bool = False, **kwargs: Any) -> Any:
        wants_all = find_all or bool(kwargs.get("all", False))
        found = self._source(path)
        if found is None:
            return []
        return [found] if wants_all else found

    def list(self, ignore_patterns: Any) -> Iterator[tuple[str, FileSystemStorage]]:
        for alias in aliases():
            found = self._source(alias)
            if found is not None:
                yield alias, _OneFile(Path(found))

    def check(self, **kwargs: Any) -> builtins.list[Any]:
        return []
