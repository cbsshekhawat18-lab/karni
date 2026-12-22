"""Build-failing checks for ``karni check``: what the site's templates rely on.

SITE001: the template engine passes the request to templates.
SITE002: every URL name a ``{% ifactive %}`` names exists.
SITE004: the template engine puts ``site`` in every template.
SITE005: the redirect middleware is installed.
SITE008: one block key is not given two different defaults.

SITE020: every form a ``{% karni_form %}`` names exists (:mod:`karni_site.form_checks`).
SITE051: the form captcha names a provider Karni knows and has both keys
(:func:`karni_site.captcha.problems`).
SITE054: ``KARNI_SITE_PRIVACY_URL`` names a page. Printed, never a failure: forms with no
privacy page to link, and a template with its own privacy note after a form
(:func:`karni_site.form_checks.privacy_notes`).
SITE026: every grant ``KARNI_SITE_EDITOR_GRANTS`` adds can be given, and the editor role it
adds to is the module's (:func:`karni_site.roles.check_grants`).
SITE080: ``KARNI_SITE_INSTANT_NAV_SKIP`` is a list of paths from the site's root
(:func:`karni_site.instantnav.check_skip`).

SITE025 is a warning, printed and never a failure: blocks no template names any
more (:mod:`karni_site.orphans`), read from the database when it answers. So is
SITE027: a migration that creates a menu item its seed template has
(:mod:`karni_site.menu_checks`), and SITE045: edited blocks whose design text is
newer (:func:`newer_design_warning`).

Every check is skipped when ``karni_site`` is not in ``INSTALLED_APPS``.
"""

from __future__ import annotations

import re
import sys
import sysconfig
from collections.abc import Iterator
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from django.utils.text import smart_split

__all__ = ["installed_elsewhere", "run_checks", "template_dirs", "url_names"]

REQUEST_CODE = "SITE001"
NAME_CODE = "SITE002"
SITE_CODE = "SITE004"
MIDDLEWARE_CODE = "SITE005"
KEY_CODE = "SITE008"
REQUEST_PROCESSOR = "django.template.context_processors.request"
SITE_PROCESSOR = "karni_site.context_processors.site"
REDIRECT_MIDDLEWARE = "karni_site.middleware.RedirectMiddleware"
DJANGO_BACKEND = "django.template.backends.django.DjangoTemplates"
_IFACTIVE = re.compile(r"\{%-?\s*ifactive\s+(.*?)\s*-?%\}", re.S)
_WILDCARD = re.compile(r"[*?\[]")
_BLOCK = re.compile(
    r"\{%-?\s*(?P<tag>editable|editable_image)\s+(?P<q>[\"'])(?P<key>[^\"']+)(?P=q)[^%]*%\}"
    r"(?P<default>.*?)\{%-?\s*end(?P=tag)\s*-?%\}",
    re.S,
)


def url_names(patterns: list[Any] | None = None, prefix: str = "") -> Iterator[str]:
    """Every ``namespace:name`` the root URLconf defines."""
    from django.urls import URLResolver, get_resolver

    if patterns is None:
        patterns = list(get_resolver().url_patterns)
    for pattern in patterns:
        if isinstance(pattern, URLResolver):
            namespace = pattern.namespace
            yield from url_names(
                list(pattern.url_patterns), f"{prefix}{namespace}:" if namespace else prefix
            )
        elif getattr(pattern, "name", None):
            yield f"{prefix}{pattern.name}"


def installed_elsewhere(path: Path) -> bool:
    """Whether ``path`` lies in site-packages: an installed package's, not the project's."""
    roots = {sysconfig.get_paths()[key] for key in ("purelib", "platlib")}
    text = str(path.resolve())
    return any(text.startswith(str(Path(root).resolve())) for root in roots)


def template_dirs() -> list[Path]:
    """The project's own template directories: each engine's DIRS and its apps' templates/."""
    from django.apps import apps
    from django.conf import settings

    found: list[Path] = []
    for engine in getattr(settings, "TEMPLATES", []):
        if engine.get("BACKEND") != DJANGO_BACKEND:
            continue
        found.extend(Path(directory) for directory in engine.get("DIRS", []))
        if engine.get("APP_DIRS"):
            for config in apps.get_app_configs():
                if config.name.split(".")[0] in {"django", "karni", "karni_site"}:
                    continue
                found.append(Path(config.path) / "templates")
    return [path for path in found if path.is_dir() and not installed_elsewhere(path)]


def _processor_missing(processor: str) -> bool:
    from django.conf import settings

    engines = [
        engine
        for engine in getattr(settings, "TEMPLATES", [])
        if engine.get("BACKEND") == DJANGO_BACKEND
    ]
    return bool(engines) and not any(
        processor in (engine.get("OPTIONS", {}).get("context_processors") or [])
        for engine in engines
    )


def _request_processor_missing() -> bool:
    return _processor_missing(REQUEST_PROCESSOR)


def _middleware_missing() -> bool:
    from django.conf import settings

    return REDIRECT_MIDDLEWARE not in (getattr(settings, "MIDDLEWARE", None) or [])


def _unknown_names(known: set[str]) -> list[str]:
    failures: list[str] = []
    for directory in template_dirs():
        for path in sorted(directory.rglob("*.html")):
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in _IFACTIVE.finditer(text):
                for bit in smart_split(match.group(1)):
                    if bit[:1] not in "\"'" or bit[-1:] != bit[:1]:
                        continue  # a variable: only known when the page renders
                    name = bit[1:-1]
                    if not name or name.startswith("/"):
                        continue
                    if _WILDCARD.search(name):
                        if any(fnmatchcase(candidate, name) for candidate in known):
                            continue
                    elif name in known:
                        continue
                    line = text.count("\n", 0, match.start()) + 1
                    failures.append(
                        f"{NAME_CODE}: {path}:{line}: {{% ifactive %}} names {name!r}, which "
                        "no URL pattern has. Use a name `karni routes` lists, or remove it."
                    )
    return failures


def _conflicting_keys() -> list[str]:
    """Keys whose defaults differ between two places: the stored block would flip between them."""
    seen: dict[str, tuple[str, str, Path, int]] = {}
    failures: list[str] = []
    for directory in template_dirs():
        for path in sorted(directory.rglob("*.html")):
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in _BLOCK.finditer(text):
                key, tag = match.group("key"), match.group("tag")
                default = " ".join(match.group("default").split())
                line = text.count("\n", 0, match.start()) + 1
                first = seen.setdefault(key, (tag, default, path, line))
                if first[:2] != (tag, default):
                    failures.append(
                        f"{KEY_CODE}: {path}:{line}: block {key!r} has another default (or kind) "
                        f"than at {first[2]}:{first[3]}. Give each place its own key, or the same "
                        "default in both."
                    )
    return failures


def run_checks() -> list[str]:
    from django.apps import apps

    if not apps.is_installed("karni_site"):
        return []  # installed in the environment, not in this project
    failures: list[str] = []
    if _request_processor_missing():
        failures.append(
            f"{REQUEST_CODE}: add {REQUEST_PROCESSOR!r} to the context_processors of TEMPLATES. "
            "{% ifactive %} and the Content-Security-Policy tags read the request."
        )
    if _processor_missing(SITE_PROCESSOR):
        failures.append(
            f"{SITE_CODE}: add {SITE_PROCESSOR!r} to the context_processors of TEMPLATES "
            "(karni make site does it). Without it `site` is empty in every template, so the "
            "site's name, contact details and logo do not show."
        )
    if _middleware_missing():
        failures.append(
            f"{MIDDLEWARE_CODE}: add {REDIRECT_MIDDLEWARE!r} to the `# karni:middleware` block "
            "of config/settings.py (karni make site does it). Without it the redirects in the "
            "admin never answer."
        )
    failures.extend(_conflicting_keys())
    try:
        known = set(url_names())
    except Exception as exc:  # noqa: BLE001 - Django's own check reports a broken URLconf
        failures.append(
            f"{NAME_CODE}: the URLconf does not load ({exc}), so names were not checked."
        )
        return failures
    failures.extend(_unknown_names(known))
    from karni_site.form_checks import unknown_forms  # SITE020: each {% karni_form %} name

    failures.extend(unknown_forms())
    from karni_site.form_checks import ignored_placeholders  # SITE031: printed, never a failure

    for line in ignored_placeholders():
        sys.stdout.write(f"site: {line}\n")
    from karni_site.captcha import problems as captcha_problems  # SITE051: provider and keys

    failures.extend(captcha_problems())
    from karni_site.form_checks import privacy_notes  # SITE054: the forms' privacy line

    privacy_failures, privacy_warnings = privacy_notes()
    failures.extend(privacy_failures)
    from karni_site.roles import check_grants  # SITE026: KARNI_SITE_EDITOR_GRANTS

    failures.extend(check_grants())
    from karni_site.instantnav import check_skip  # SITE080: KARNI_SITE_INSTANT_NAV_SKIP

    failures.extend(check_skip())
    from karni_site.guard import problems  # SITE061-SITE064: blocks kept for a role

    kept_failures, kept_warnings = problems()
    failures.extend(kept_failures)
    for line in kept_warnings:
        sys.stdout.write(f"site: {line}\n")
    from karni_site.menu_checks import warning as menu_warning  # SITE027: same warning style
    from karni_site.orphans import warning  # SITE025: printed, never a failure

    for found in (warning(), menu_warning(), newer_design_warning()):
        if found:
            sys.stdout.write(f"site: {found}\n")
    for line in privacy_warnings:  # SITE054: printed, never a failure
        sys.stdout.write(f"site: {line}\n")
    return failures


NEWER_CODE = "SITE045"


def newer_design_warning() -> str | None:
    """``SITE045`` when edited blocks have newer text in the design. ``None`` when none do,
    or when the database cannot be read."""
    from karni_site.models import Block

    try:
        keys = list(
            Block.objects.filter(kind=Block.Kind.TEXT)
            .exclude(newer_html="")
            .order_by("key")
            .values_list("key", flat=True)[:11]
        )
    except Exception:  # noqa: BLE001 - no database, or not migrated: a warning never fails a run
        return None
    if not keys:
        return None
    shown = ", ".join(keys[:10]) + (" ..." if len(keys) > 10 else "")
    return (
        f"{NEWER_CODE}: the design has newer text for edited block(s) {shown}. Compare them in "
        "the admin's Page content (filter: the design has newer text)."
    )
