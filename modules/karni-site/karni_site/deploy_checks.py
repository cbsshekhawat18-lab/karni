"""karni-site's deploy checks: what ``karni check --deploy`` reports for a site's forms.

Django system checks registered with ``deploy=True`` (imported by the app's
``ready()``), so they run with ``manage.py check --deploy`` and
``karni check --deploy`` only, which fails on their warnings:

* ``karni.SITE050``: the project emails staff about its forms
  (:func:`notifications`) and production has no mail server: Django's
  default, SMTP at localhost, with no ``EMAIL_URL``. Every such email would be
  lost. A backend that never delivers (the console) is ``karni.W520``'s.
* ``karni.SITE052``: the form captcha uses the provider's published test keys.

Override / escape hatch: ``SILENCED_SYSTEM_CHECKS += ["karni.SITE050"]``.
:func:`notifications` and :func:`default_mail_server` are plain functions
``karni launch`` reads too.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path
from typing import Any, NamedTuple

from django.conf import settings
from django.core import checks
from django.core.checks import Tags, register
from karni.errorcodes import get as registry_entry
from karni.exceptions import check_warning

__all__ = ["Notification", "default_mail_server", "notifications"]

SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
_LOCAL_HOSTS = frozenset({"", "localhost", "127.0.0.1", "::1"})
_FUNCTION = "notify_recipients"
_SKIPPED_PARTS = frozenset({"migrations", "tests", "node_modules", "__pycache__"})


class Notification(NamedTuple):
    """A ``notify_recipients(...)`` call in the project: where, and the setting it reads."""

    path: Path
    line: int
    setting: str  # "" for to=[...] or a setting given as a variable

    def where(self) -> str:
        return f"{self.path}:{self.line}"


def _calls(path: Path) -> list[Notification]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    if _FUNCTION not in text:
        return []
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError:
        return []
    found: list[Notification] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if name != _FUNCTION:
            continue
        setting = next(
            (
                keyword.value.value
                for keyword in node.keywords
                if keyword.arg == "setting"
                and isinstance(keyword.value, ast.Constant)
                and isinstance(keyword.value.value, str)
            ),
            "",
        )
        found.append(Notification(path, node.lineno, setting))
    return found


def notifications() -> list[Notification]:
    """Every call to ``karni_site.notify.notify_recipients`` in the project's own apps.

    The apps installed from packages (Django, Karni, the modules) and their
    ``tests`` and ``migrations`` folders are not read.
    """
    from django.apps import apps

    from karni_site.checks import installed_elsewhere

    found: list[Notification] = []
    for config in apps.get_app_configs():
        root = Path(config.path)
        if config.name.split(".")[0] in {"django", "karni", "karni_site"}:
            continue
        if installed_elsewhere(root):
            continue
        for path in sorted(root.rglob("*.py")):
            if _SKIPPED_PARTS.intersection(path.relative_to(root).parts):
                continue
            found.extend(_calls(path))
    return found


def default_mail_server() -> str | None:
    """``"localhost:25"`` while email goes to Django's default SMTP server, else ``None``.

    That is the SMTP backend at a local host with no ``EMAIL_URL`` in the
    environment. ``None`` for another backend: a real one, or one that never
    delivers, which ``karni.W520`` reports.
    """
    if str(getattr(settings, "EMAIL_BACKEND", "") or "") != SMTP_BACKEND:
        return None
    if os.environ.get("EMAIL_URL", "").strip():
        return None
    host = str(getattr(settings, "EMAIL_HOST", "") or "").strip().lower()
    if host not in _LOCAL_HOSTS:
        return None
    return f"{host or 'localhost'}:{getattr(settings, 'EMAIL_PORT', 25)}"


def _warn(code: str, message: str) -> list[checks.CheckMessage]:
    entry = registry_entry(code)
    return [check_warning(code, message, hint=entry.fix if entry else "")]


@register(Tags.security, deploy=True)
def check_form_email(app_configs: Any = None, **kwargs: Any) -> list[checks.CheckMessage]:
    """karni.SITE050: a form emails staff, and production has no mail server."""
    from django.apps import apps

    if not apps.is_installed("karni_site"):
        return []
    server = default_mail_server()
    if server is None:
        return []
    found = notifications()
    if not found:
        return []
    first = found[0]
    named = f" ({first.setting})" if first.setting else ""
    more = f" and {len(found) - 1} more" if len(found) > 1 else ""
    return _warn(
        "SITE050",
        f"The site's forms email staff ({first.where()}{named}{more}), but EMAIL_URL is not "
        f"set: each email goes to an SMTP server at {server} and is lost.",
    )


@register(Tags.security, deploy=True)
def check_captcha_keys(app_configs: Any = None, **kwargs: Any) -> list[checks.CheckMessage]:
    """karni.SITE052: the form captcha uses the provider's published test keys."""
    from django.apps import apps

    if not apps.is_installed("karni_site"):
        return []
    from karni_site.captcha import test_keys_in_use

    used = test_keys_in_use()
    if not used:
        return []
    return _warn(
        "SITE052",
        f"{' and '.join(used)} {'holds' if len(used) == 1 else 'hold'} the captcha provider's "
        "published test key: it lets every script send the forms.",
    )
