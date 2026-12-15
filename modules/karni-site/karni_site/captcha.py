"""Experimental. A captcha on every ``{% karni_form %}``: Cloudflare Turnstile or hCaptcha.

Off until ``KARNI_SITE_CAPTCHA`` names a provider. With it on:

* The tag renders the provider's widget above the button and its script once
  per page, and adds the provider's sources to that page's
  Content-Security-Policy only (:func:`karni.security.extend_request_csp`).
  A page without a form, and every page while the captcha is off, keeps the
  policy as it was.
* The form view asks the provider whether the answer the widget put in the
  form is good (:func:`verify`) before the viewset saves anything. A missing
  or refused answer is the outcome ``unconfirmed`` (400) with the form's
  ``unconfirmed`` text. A provider that does not answer is ``failed``, logged
  with ``SITE053``, and nothing is saved.

The keys come from the environment (``KARNI_SITE_CAPTCHA_SITE_KEY``,
``KARNI_SITE_CAPTCHA_SECRET``), never from the repository. ``karni check``
names a provider it does not know or a missing key (``SITE051``), and
``karni check --deploy`` the providers' published test keys (``SITE052``),
which accept every visitor.

The captcha guards the page's form. The model's API route (``/api/...``)
keeps the honeypot and the public-create rate limit, as before.

Override / escape hatch: ``KARNI_SITE_CAPTCHA`` takes a dotted path to a
:class:`Provider` (an instance, or a class made without arguments) for
another service. :func:`post` is the one network call, so a test or a
project replaces it. ``SiteForm.confirm()`` decides per form, so a
``KARNI_SITE_FORM_CLASS`` subclass can skip one form.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from django.http import HttpRequest
from django.utils.module_loading import import_string
from karni.exceptions import KarniImproperlyConfigured

from karni_site import conf

__all__ = [
    "HCAPTCHA",
    "PROVIDERS",
    "TURNSTILE",
    "Provider",
    "Verdict",
    "post",
    "problems",
    "provider",
    "site_key",
    "test_keys_in_use",
    "verify",
]

logger = logging.getLogger("karni_site")

CONFIG_CODE: Final = "SITE051"
UNREACHABLE_CODE: Final = "SITE053"


@dataclass(frozen=True)
class Provider:
    """A captcha service: its script, its widget, the field it fills and where answers are checked.

    ``csp`` holds the sources a page with the widget needs, merged into that
    page's policy. ``test_site_keys`` and ``test_secrets`` are the keys the
    provider publishes for tests: they accept every visitor, so production
    must not use them.
    """

    name: str
    script: str
    widget_class: str
    field: str
    verify_url: str
    csp: Mapping[str, tuple[str, ...]]
    test_site_keys: frozenset[str] = frozenset()
    test_secrets: frozenset[str] = frozenset()
    sends_site_key: bool = False

    def verify_data(
        self, token: str, secret: str, remote_ip: str | None, key: str
    ) -> dict[str, str]:
        """The form the verify URL takes: the secret, the answer and the visitor's address."""
        data = {"secret": secret, "response": token}
        if remote_ip:
            data["remoteip"] = remote_ip
        if self.sends_site_key and key:
            data["sitekey"] = key
        return data


#: Cloudflare Turnstile (developers.cloudflare.com/turnstile).
TURNSTILE: Final = Provider(
    name="turnstile",
    script="https://challenges.cloudflare.com/turnstile/v0/api.js",
    widget_class="cf-turnstile",
    field="cf-turnstile-response",
    verify_url="https://challenges.cloudflare.com/turnstile/v0/siteverify",
    csp={
        "script-src": ("https://challenges.cloudflare.com",),
        "frame-src": ("'self'", "https://challenges.cloudflare.com"),
    },
    test_site_keys=frozenset(
        {
            "1x00000000000000000000AA",
            "2x00000000000000000000AB",
            "1x00000000000000000000BB",
            "2x00000000000000000000BB",
            "3x00000000000000000000FF",
        }
    ),
    test_secrets=frozenset(
        {
            "1x0000000000000000000000000000000AA",
            "2x0000000000000000000000000000000AA",
            "3x0000000000000000000000000000000AA",
        }
    ),
)

#: hCaptcha (docs.hcaptcha.com).
HCAPTCHA: Final = Provider(
    name="hcaptcha",
    script="https://js.hcaptcha.com/1/api.js",
    widget_class="h-captcha",
    field="h-captcha-response",
    verify_url="https://api.hcaptcha.com/siteverify",
    csp={
        name: ("https://hcaptcha.com", "https://*.hcaptcha.com")
        for name in ("script-src", "style-src", "connect-src")
    }
    | {"frame-src": ("'self'", "https://hcaptcha.com", "https://*.hcaptcha.com")},
    test_site_keys=frozenset(
        {
            "10000000-ffff-ffff-ffff-000000000001",
            "20000000-ffff-ffff-ffff-000000000002",
            "30000000-ffff-ffff-ffff-000000000003",
        }
    ),
    test_secrets=frozenset({"0x0000000000000000000000000000000000000000"}),
    sends_site_key=True,
)

PROVIDERS: Final[dict[str, Provider]] = {TURNSTILE.name: TURNSTILE, HCAPTCHA.name: HCAPTCHA}


def provider() -> Provider | None:
    """The provider ``KARNI_SITE_CAPTCHA`` names, or ``None`` while the captcha is off.

    :raises KarniImproperlyConfigured: ``SITE051`` for a name it does not know.
    """
    value = conf.get("KARNI_SITE_CAPTCHA")
    if isinstance(value, Provider):
        return value
    name = str(value or "").strip()
    if not name:
        return None
    if name.lower() in PROVIDERS:
        return PROVIDERS[name.lower()]
    if "." in name:
        try:
            found = import_string(name)
        except ImportError as exc:
            raise _config(f"KARNI_SITE_CAPTCHA = {name!r} does not import ({exc}).") from exc
        found = found() if isinstance(found, type) else found
        if isinstance(found, Provider):
            return found
    raise _config(
        f"KARNI_SITE_CAPTCHA = {name!r} is not a captcha Karni knows. Write "
        f"{' or '.join(repr(key) for key in PROVIDERS)}, a dotted path to a "
        "karni_site.captcha.Provider, or leave it empty."
    )


def _config(message: str) -> KarniImproperlyConfigured:
    return KarniImproperlyConfigured(message, code=CONFIG_CODE)


def _secret() -> str:
    return str(conf.get("KARNI_SITE_CAPTCHA_SECRET") or "").strip()


def site_key() -> str:
    """The public key the widget shows.

    :raises KarniImproperlyConfigured: ``SITE051`` when the captcha is on without it.
    """
    key = str(conf.get("KARNI_SITE_CAPTCHA_SITE_KEY") or "").strip()
    if not key:
        raise _config(
            "The captcha is on (KARNI_SITE_CAPTCHA) but KARNI_SITE_CAPTCHA_SITE_KEY is empty. "
            "Set it and KARNI_SITE_CAPTCHA_SECRET in the environment (.env, .env.prod)."
        )
    return key


def problems() -> list[str]:
    """What ``karni check`` reports (``SITE051``): an unknown provider or a missing key."""
    try:
        found = provider()
    except KarniImproperlyConfigured as exc:
        return [f"{CONFIG_CODE}: {exc.message}"]
    if found is None:
        return []
    missing = [
        name
        for name in ("KARNI_SITE_CAPTCHA_SITE_KEY", "KARNI_SITE_CAPTCHA_SECRET")
        if not str(conf.get(name) or "").strip()
    ]
    if not missing:
        return []
    return [
        f"{CONFIG_CODE}: the captcha is on (KARNI_SITE_CAPTCHA = {found.name!r}) but "
        f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} empty, so no form "
        "can be sent. Set them in the environment (.env, .env.prod), never in the repository."
    ]


def test_keys_in_use() -> list[str]:
    """The settings that hold one of the provider's published test keys (``SITE052``)."""
    try:
        found = provider()
    except KarniImproperlyConfigured:
        return []
    if found is None:
        return []
    used = []
    if str(conf.get("KARNI_SITE_CAPTCHA_SITE_KEY") or "").strip() in found.test_site_keys:
        used.append("KARNI_SITE_CAPTCHA_SITE_KEY")
    if _secret() in found.test_secrets:
        used.append("KARNI_SITE_CAPTCHA_SECRET")
    return used


@dataclass(frozen=True)
class Verdict:
    """The provider's answer: ``ok``, whether it answered at all, and its error codes."""

    ok: bool
    answered: bool = True
    errors: tuple[str, ...] = field(default_factory=tuple)


def post(url: str, data: Mapping[str, str], timeout: float) -> Mapping[str, Any]:
    """POST ``data`` form-encoded to ``url`` and return the JSON answer: the one network call."""
    body = urllib.parse.urlencode(dict(data)).encode("utf-8")
    request = urllib.request.Request(  # noqa: S310 - the provider's fixed https URL
        url,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        answer = json.loads(response.read().decode("utf-8"))
    return answer if isinstance(answer, Mapping) else {}


def _client_ip(request: HttpRequest) -> str | None:
    from karni.accounts.terms import client_ip

    return client_ip(request)


def verify(request: HttpRequest, found: Provider | None = None) -> Verdict:
    """Whether the answer the widget put in ``request.POST`` is good. Always ok while off.

    ``found`` is the provider to ask (:func:`provider` when not given).
    """
    found = found or provider()
    if found is None:
        return Verdict(ok=True)
    token = str(request.POST.get(found.field) or "").strip()
    if not token:
        return Verdict(ok=False, errors=("missing-input-response",))
    data = found.verify_data(token, _secret(), _client_ip(request), site_key())
    timeout = float(conf.get("KARNI_SITE_CAPTCHA_TIMEOUT") or 10)
    try:
        answer = post(found.verify_url, data, timeout)
    except (OSError, ValueError) as exc:  # URLError and timeouts are OSErrors, bad JSON a ValueError
        logger.warning(
            "%s: the %s captcha did not answer (%s), so the form was not sent.",
            UNREACHABLE_CODE,
            found.name,
            exc,
        )
        return Verdict(ok=False, answered=False)
    errors = tuple(str(code) for code in answer.get("error-codes") or ())
    return Verdict(ok=answer.get("success") is True, errors=errors)
