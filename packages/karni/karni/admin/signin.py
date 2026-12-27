"""Experimental. The admin's sign-in safety pages: lock-out, 2FA and password reset.

:func:`install` gives the admin site (``KARNI_ADMIN_SITE``) what
:mod:`karni.accounts` offers the API, on the admin's own pages:

* **Lock-out.** The sign-in page names the lock (:mod:`karni.accounts.signin`)
  instead of "wrong password" while a sign-in name is locked.
* **Two-factor code.** With ``KARNI_2FA`` on, a user with a confirmed TOTP
  device types a code after the password (``signin/code/``) before the
  session opens. A session that was opened without a code (through the API,
  or before the device existed) is sent there before any admin page.
* **Two-factor setup.** A user who holds a role in ``KARNI_2FA_REQUIRED_ROLES``
  and has no device is sent to ``signin/setup/`` before any admin page: a QR
  code (when ``segno`` is installed, it comes with ``karni[2fa]``), the key to
  type by hand, and a first code to confirm. Any staff user may open it to
  turn 2FA on.
* **Password reset by email.** ``password_reset/`` (the URL name
  ``admin_password_reset``, so the sign-in page shows "Forgotten your
  password?") emails a link to ``password_reset/<token>/`` through
  :func:`karni.accounts.services.request_password_reset`. Choosing the new
  password opens the lock-out too. ``KARNI_ADMIN_PASSWORD_RESET = False``
  leaves these pages out.

Override / escape hatch: replace the template ``karni_admin/signin/page.html``,
subclass :class:`SignInView` and set it as ``site.karni_signin_view``, or
call :func:`install` on another admin site. A site whose ``login`` method
is its own keeps it: :func:`install` then adds only the pages.
"""

from __future__ import annotations

import base64
import hashlib
import math
from collections.abc import Callable
from functools import wraps
from typing import Any

from django import forms
from django.apps import apps
from django.conf import settings
from django.contrib import messages
from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.contrib.auth import login as auth_login
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.forms.utils import ErrorDict
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import path, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import SafeString, mark_safe
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect

from karni.accounts import signin

__all__ = ["PAGE_TEMPLATE", "SignInView", "install"]

PAGE_TEMPLATE = "karni_admin/signin/page.html"
"""The one template every page here renders."""

CODE_URL = "karni_signin_code"
SETUP_URL = "karni_signin_setup"
RESET_URL = "admin_password_reset"
RESET_SENT_URL = "karni_password_reset_sent"
RESET_CONFIRM_URL = "karni_password_reset_confirm"

_INSTALLED = "_karni_signin_installed"
_PENDING = "karni_signin_pending"
_RESET_GAP = 60  # seconds between two reset emails to one address

_INPUT = (
    "border border-base-200 bg-white font-medium min-w-20 placeholder-base-400 rounded-default "
    "shadow-xs text-font-default-light text-sm focus:outline-2 focus:-outline-offset-2 "
    "focus:outline-primary-600 group-[.errors]:border-red-600 dark:bg-base-900 "
    "dark:border-base-700 dark:text-font-default-dark px-3 py-2 w-full"
)


def _input(widget: type[forms.Widget], **attrs: str) -> forms.Widget:
    return widget(attrs={"class": _INPUT, **attrs})


class CodeForm(forms.Form):
    code = forms.CharField(
        label=_("Code from your authenticator app"),
        max_length=10,
        widget=_input(
            forms.TextInput,
            inputmode="numeric",
            autocomplete="one-time-code",
            autofocus="",
            pattern="[0-9]*",
        ),
    )


class ResetRequestForm(forms.Form):
    email = forms.EmailField(
        label=_("Email address"),
        widget=_input(forms.EmailInput, autocomplete="email", autofocus=""),
    )


class ResetForm(forms.Form):
    new_password1 = forms.CharField(
        label=_("New password"),
        strip=False,
        widget=_input(forms.PasswordInput, autocomplete="new-password", autofocus=""),
    )
    new_password2 = forms.CharField(
        label=_("New password again"),
        strip=False,
        widget=_input(forms.PasswordInput, autocomplete="new-password"),
    )

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        if data.get("new_password1") and data.get("new_password1") != data.get("new_password2"):
            self.add_error("new_password2", _("The two passwords are not the same."))
        return data


# helpers


def second_factor_on() -> bool:
    """Whether the admin asks for TOTP codes (``KARNI_2FA`` with django-otp installed)."""
    return bool(getattr(settings, "KARNI_2FA", False)) and apps.is_installed("django_otp")


def session_verified(request: HttpRequest) -> bool:
    """Whether this session passed a TOTP code for its user (django-otp's session key)."""
    from django_otp import DEVICE_ID_SESSION_KEY
    from django_otp.models import Device

    persistent_id = request.session.get(DEVICE_ID_SESSION_KEY)
    if not persistent_id:
        return False
    device = Device.from_persistent_id(persistent_id)
    user = request.user
    return bool(
        device is not None and device.user_id == user.pk and getattr(device, "confirmed", True)
    )


def _url(site: AdminSite, name: str, *args: Any) -> str:
    return reverse(f"{site.name}:{name}", args=args)


def _safe_next(request: HttpRequest, value: object, site: AdminSite) -> str:
    target = str(value or "")
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return _url(site, "index")


def _with_next(url: str, target: str) -> str:
    from urllib.parse import urlencode

    return f"{url}?{urlencode({REDIRECT_FIELD_NAME: target})}"


def second_factor_redirect(site: AdminSite, request: HttpRequest) -> HttpResponse | None:
    """Where a signed-in admin user must go before any page, or ``None``.

    To the code page when the user has a device and this session passed no
    code, or to the setup page when their role needs 2FA and they have none.
    """
    user = request.user
    if not second_factor_on() or not user.is_authenticated or not site.has_permission(request):
        return None
    if session_verified(request):
        return None
    from karni.accounts import twofa

    here = request.get_full_path()
    if twofa.user_has_2fa(user):
        return HttpResponseRedirect(_with_next(_url(site, CODE_URL), here))
    if signin.needs_second_factor(user):
        return HttpResponseRedirect(_with_next(_url(site, SETUP_URL), here))
    return None


def _page(request: HttpRequest, site: AdminSite, **context: Any) -> HttpResponse:
    return render(request, PAGE_TEMPLATE, {**site.each_context(request), **context})


# sign-in


class SignInView(LoginView):
    """Django's ``LoginView`` that names a lock-out and asks a TOTP code before the session.

    Override / escape hatch: subclass it and set the subclass as the site's
    ``karni_signin_view`` attribute before the URLconf is built.
    """

    admin_site: AdminSite | None = None

    def form_invalid(self, form: Any) -> HttpResponse:
        refusal = signin.locked_refusal(form.data.get("username"))
        if refusal is not None:
            form._errors = ErrorDict()
            form.add_error(None, ValidationError(refusal.message, code="locked"))
        return super().form_invalid(form)

    def form_valid(self, form: Any) -> HttpResponse:
        user = form.get_user()
        site = self.admin_site
        if site is not None and second_factor_on():
            from karni.accounts import twofa

            if twofa.user_has_2fa(user):
                self.request.session[_PENDING] = {
                    "token": twofa.issue_ephemeral_token(user),
                    "backend": getattr(user, "backend", settings.AUTHENTICATION_BACKENDS[0]),
                    "next": self.get_success_url(),
                }
                return HttpResponseRedirect(_url(site, CODE_URL))
        return super().form_valid(form)


def login_view(site: AdminSite) -> Callable[..., HttpResponse]:
    """``site.login`` with :class:`SignInView`: the context ``AdminSite.login`` gives."""

    def login(request: HttpRequest, extra_context: dict[str, Any] | None = None) -> HttpResponse:
        if request.method == "GET" and site.has_permission(request):
            return HttpResponseRedirect(_url(site, "index"))
        context: dict[str, Any] = {
            **site.each_context(request),
            "title": _("Log in"),
            "subtitle": None,
            "app_path": request.get_full_path(),
            "username": request.user.get_username(),
        }
        if REDIRECT_FIELD_NAME not in request.GET and REDIRECT_FIELD_NAME not in request.POST:
            context[REDIRECT_FIELD_NAME] = _url(site, "index")
        context.update(extra_context or {})
        request.current_app = site.name
        view_class: type[SignInView] = getattr(site, "karni_signin_view", SignInView)
        return view_class.as_view(
            admin_site=site,
            extra_context=context,
            authentication_form=site.login_form or AdminAuthenticationForm,
            template_name=site.login_template or "admin/login.html",
        )(request)

    return login


# two-factor pages


def _qr(url: str) -> SafeString:
    """An inline SVG QR code of *url*, or an empty string without ``segno``."""
    try:
        import segno
    except ImportError:
        return mark_safe("")  # noqa: S308 - empty
    svg = segno.make(url, error="m").svg_inline(scale=5, border=2, dark="#111", light="#fff")
    return mark_safe(svg)  # noqa: S308 - segno builds the SVG from the URL, nothing else


def _code_view(site: AdminSite) -> Callable[[HttpRequest], HttpResponse]:
    @never_cache
    @csrf_protect
    def view(request: HttpRequest) -> HttpResponse:
        from karni.accounts import twofa

        if not second_factor_on():
            return HttpResponseRedirect(_url(site, "login"))
        pending = request.session.get(_PENDING)
        signed_in = request.user.is_authenticated and site.has_permission(request)
        if signed_in:
            user = request.user
            target = _safe_next(request, request.GET.get(REDIRECT_FIELD_NAME), site)
        elif pending:
            try:
                user = twofa.resolve_ephemeral_token(pending["token"])
            except twofa.TwoFAError:
                request.session.pop(_PENDING, None)
                messages.error(request, _("The sign-in took too long. Sign in again."))
                return HttpResponseRedirect(_url(site, "login"))
            target = _safe_next(request, pending.get("next"), site)
        else:
            return HttpResponseRedirect(_url(site, "login"))
        if not twofa.user_has_2fa(user):
            return HttpResponseRedirect(target)
        form = CodeForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            try:
                device = twofa.verify_totp_code(user, form.cleaned_data["code"])
            except twofa.TwoFAError as exc:
                form.add_error("code", str(exc))
            else:
                if not signed_in:
                    if not twofa.mark_ephemeral_token_used(pending["token"]):
                        request.session.pop(_PENDING, None)
                        return HttpResponseRedirect(_url(site, "login"))
                    request.session.pop(_PENDING, None)
                    auth_login(request, user, backend=pending["backend"])
                _otp_login(request, device)
                return HttpResponseRedirect(target)
        return _page(
            request,
            site,
            title=_("Two-factor sign-in"),
            intro=[_("Open your authenticator app and type the code it shows for this site.")],
            form=form,
            submit_label=_("Sign in"),
            back=(_url(site, "logout") if signed_in else _url(site, "login"), _("Back")),
            back_post=signed_in,
        )

    return view


def _otp_login(request: HttpRequest, device: Any) -> None:
    import django_otp

    django_otp.login(request, device)


def _pending_device(user: Any) -> dict[str, str]:
    """The user's unconfirmed device (a reload keeps the same key), or a new one."""
    from karni.accounts import twofa

    model = twofa._totp_device_model()
    device = model.objects.devices_for_user(user, confirmed=False).first()
    if device is None:
        return twofa.setup_totp(user)
    return {
        "device_id": device.persistent_id,
        "otpauth_url": device.config_url,
        "secret": base64.b32encode(device.bin_key).decode("ascii"),
    }


def _spaced(secret: str) -> str:
    return " ".join(secret[i : i + 4] for i in range(0, len(secret), 4))


def _setup_view(site: AdminSite) -> Callable[[HttpRequest], HttpResponse]:
    @never_cache
    @csrf_protect
    def view(request: HttpRequest) -> HttpResponse:
        from karni.accounts import twofa

        if not request.user.is_authenticated or not site.has_permission(request):
            return HttpResponseRedirect(_with_next(_url(site, "login"), request.get_full_path()))
        if not second_factor_on():
            return HttpResponseRedirect(_url(site, "index"))
        user = request.user
        target = _safe_next(request, request.GET.get(REDIRECT_FIELD_NAME), site)
        if twofa.user_has_2fa(user):
            if not session_verified(request):
                return HttpResponseRedirect(_with_next(_url(site, CODE_URL), target))
            messages.info(request, _("Two-factor sign-in is already on for this account."))
            return HttpResponseRedirect(target)
        form = CodeForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            try:
                device = twofa.confirm_totp(user, form.cleaned_data["code"])
            except twofa.TwoFAError as exc:
                form.add_error("code", str(exc))
            else:
                _otp_login(request, device)
                messages.success(
                    request,
                    _("Two-factor sign-in is on. Each sign-in now asks for a code from the app."),
                )
                return HttpResponseRedirect(target)
        setup = _pending_device(user)
        required = signin.needs_second_factor(user)
        intro = [
            _("Your role needs two-factor sign-in. Set it up once to open the admin.")
            if required
            else _(
                "Two-factor sign-in asks for a code from an app on your phone after the password."
            ),
            _(
                "Scan the code with an authenticator app, or type the key by hand, then type the "
                "six-digit code the app shows."
            ),
        ]
        return _page(
            request,
            site,
            title=_("Set up two-factor sign-in"),
            intro=intro,
            qr=_qr(setup["otpauth_url"]),
            secret=_spaced(setup["secret"]),
            form=form,
            submit_label=_("Turn it on"),
            back=(_url(site, "logout"), _("Sign out")) if required else (target, _("Not now")),
            back_post=required,
        )

    return view


# password reset


def _token_alive(secret: str) -> bool:
    from django.utils import timezone

    from karni.accounts.models import OneTimeToken
    from karni.accounts.tokens import hash_secret

    return OneTimeToken.objects.filter(
        token_hash=hash_secret(secret),
        purpose=OneTimeToken.Purpose.RESET_PASSWORD,
        used_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).exists()


def _link_life() -> str:
    """How long a reset link works, in words (``KARNI_ACCOUNTS_TOKEN_TTL``)."""
    from django.utils.translation import ngettext

    from karni.accounts.tokens import token_ttl

    seconds = token_ttl("reset_password")
    if seconds % 3600 == 0:
        hours = seconds // 3600
        return ngettext("%(n)d hour", "%(n)d hours", hours) % {"n": hours}
    minutes = max(1, seconds // 60)
    return ngettext("%(n)d minute", "%(n)d minutes", minutes) % {"n": minutes}


def _reset_wait(request: HttpRequest) -> int:
    """Seconds this address must wait before another reset request, 0 when it need not.

    The rate limit of the API's ``password/reset/`` (scope
    ``auth.password_reset`` of ``KARNI_AUTH_THROTTLE_RATES``), counted together
    with it, so the admin's page is no way around it.
    """
    from types import SimpleNamespace

    from karni.accounts.api.throttles import AuthScopedRateThrottle

    throttle = AuthScopedRateThrottle()
    view: Any = SimpleNamespace(throttle_scope="auth.password_reset")
    if throttle.allow_request(request, view):  # type: ignore[arg-type]
        return 0
    return max(1, math.ceil(throttle.wait() or 60))


def _reset_view(site: AdminSite) -> Callable[[HttpRequest], HttpResponse]:
    @never_cache
    @csrf_protect
    def view(request: HttpRequest) -> HttpResponse:
        from karni.accounts.services import request_password_reset

        form = ResetRequestForm(request.POST or None)
        wait = _reset_wait(request) if request.method == "POST" and form.is_valid() else 0
        if wait:
            form.add_error(
                None,
                _("Too many requests from here. Try again in %(n)d minutes.")
                % {"n": math.ceil(wait / 60)},
            )
        elif request.method == "POST" and form.is_valid():
            email = form.cleaned_data["email"]
            key = "karni:admin-reset:" + hashlib.sha256(email.lower().encode()).hexdigest()
            if cache.add(key, 1, _RESET_GAP):

                def link(token: str) -> str:
                    return request.build_absolute_uri(_url(site, RESET_CONFIRM_URL, token))

                request_password_reset(email, link=link)
            return HttpResponseRedirect(_url(site, RESET_SENT_URL))
        return _page(
            request,
            site,
            title=_("Forgotten your password?"),
            intro=[
                _(
                    "Type the email address of your account. We email you a link to choose a "
                    "new password. Choosing it also opens a locked account."
                )
            ],
            form=form,
            submit_label=_("Email me a link"),
            back=(_url(site, "login"), _("Back to sign-in")),
        )

    return view


def _reset_sent_view(site: AdminSite) -> Callable[[HttpRequest], HttpResponse]:
    @never_cache
    def view(request: HttpRequest) -> HttpResponse:
        return _page(
            request,
            site,
            title=_("Check your email"),
            intro=[
                _(
                    "If an account uses that address, an email with a link is on its way. "
                    "The link works once, for %(life)s."
                )
                % {"life": _link_life()},
                _("No email after a few minutes? Look in the spam folder, or ask again."),
            ],
            back=(_url(site, "login"), _("Back to sign-in")),
        )

    return view


def _reset_confirm_view(site: AdminSite) -> Callable[..., HttpResponse]:
    @never_cache
    @csrf_protect
    def view(request: HttpRequest, token: str) -> HttpResponse:
        from rest_framework.exceptions import ValidationError as DRFValidationError

        from karni.accounts.services import confirm_password_reset
        from karni.accounts.tokens import TokenError

        if not _token_alive(token):
            response = _page(
                request,
                site,
                title=_("This link does not work any more"),
                intro=[
                    _("A link works once, for %(life)s. Ask for a new one.")
                    % {"life": _link_life()}
                ],
                back=(_url(site, RESET_URL), _("Email me a new link")),
            )
            response["Referrer-Policy"] = "same-origin"
            return response
        form = ResetForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            try:
                confirm_password_reset(token, form.cleaned_data["new_password1"])
            except TokenError:
                return HttpResponseRedirect(request.path)
            except DRFValidationError as exc:
                detail = exc.detail
                problems = (
                    detail.get("new_password", detail) if isinstance(detail, dict) else detail
                )
                for problem in problems if isinstance(problems, list) else [problems]:
                    form.add_error("new_password1", str(problem))
            else:
                messages.success(request, _("Your password is changed. Sign in with it."))
                return HttpResponseRedirect(_url(site, "login"))
        response = _page(
            request,
            site,
            title=_("Choose a new password"),
            form=form,
            submit_label=_("Save the password"),
            back=(_url(site, "login"), _("Back to sign-in")),
        )
        response["Referrer-Policy"] = "same-origin"
        return response

    return view


# install


def install(site: AdminSite) -> None:
    """Give *site* the sign-in pages, the code step and the 2FA gate. Idempotent.

    Call it before the URLconf reads ``site.urls`` (an ``AppConfig.ready``).
    """
    if getattr(site, _INSTALLED, False) or not apps.is_installed("karni.accounts"):
        return
    setattr(site, _INSTALLED, True)
    if "login" not in vars(site) and type(site).login is AdminSite.login:
        site.login = login_view(site)  # type: ignore[method-assign]
    get_urls = site.get_urls
    admin_view = site.admin_view

    def gated_admin_view(view: Callable[..., Any], cacheable: bool = False) -> Callable[..., Any]:
        wrapped = admin_view(view, cacheable)
        if view == site.logout:
            return wrapped

        @wraps(wrapped)
        def inner(request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
            redirect = second_factor_redirect(site, request)
            if redirect is not None:
                return redirect
            return wrapped(request, *args, **kwargs)

        return inner

    def urls() -> list[Any]:
        ours = [
            path("signin/code/", _code_view(site), name=CODE_URL),
            path("signin/setup/", _setup_view(site), name=SETUP_URL),
        ]
        if getattr(settings, "KARNI_ADMIN_PASSWORD_RESET", True):
            ours += [
                path("password_reset/", _reset_view(site), name=RESET_URL),
                path("password_reset/sent/", _reset_sent_view(site), name=RESET_SENT_URL),
                path(
                    "password_reset/<str:token>/",
                    _reset_confirm_view(site),
                    name=RESET_CONFIRM_URL,
                ),
            ]
        return [*ours, *get_urls()]

    site.admin_view = gated_admin_view  # type: ignore[method-assign]
    site.get_urls = urls  # type: ignore[method-assign]
