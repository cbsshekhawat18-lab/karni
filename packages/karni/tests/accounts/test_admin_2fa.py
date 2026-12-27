# ruff: noqa: E402
"""The admin's two-factor pages (karni.admin.signin) and roles that need 2FA.

Skipped without django-otp in ``INSTALLED_APPS``, like test_2fa.py.
tests/accounts/test_integer_user.py runs this file in its subprocess, where
the apps are installed.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.apps import apps

pytest.importorskip("django_otp")
if not (apps.is_installed("django_otp") and apps.is_installed("django_otp.plugins.otp_totp")):
    pytest.skip("django_otp apps are not in INSTALLED_APPS", allow_module_level=True)

from django.core.cache import cache
from django.test import Client
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from pytest_django import Settings
from rest_framework.test import APIClient

from karni.accounts.permissions import assign_role

pytestmark = pytest.mark.django_db

EMAIL = "holder@example.com"
PASSWORD = "holder-pass-3311!"


@pytest.fixture(autouse=True)
def _on(settings: Settings) -> Iterator[None]:
    settings.KARNI_2FA = True
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {}}
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def staff(django_user_model: Any) -> Any:
    return django_user_model.objects.create_user(email=EMAIL, password=PASSWORD, is_staff=True)


def _code(device: Any) -> str:
    value = totp(
        device.bin_key, step=device.step, t0=device.t0, digits=device.digits, drift=device.drift
    )
    return f"{value:0{device.digits}d}"


def _secret(page: bytes) -> bytes:
    return page.split(b"data-secret>", 1)[1].split(b"<", 1)[0]


def _device(user: Any) -> Any:
    return TOTPDevice.objects.create(user=user, name="default", confirmed=True)


def _sign_in(client: Client) -> Any:
    return client.post(
        "/admin/login/", {"username": EMAIL, "password": PASSWORD, "next": "/admin/"}
    )


def test_a_user_with_a_device_types_a_code_before_the_session_opens(staff: Any) -> None:
    device = _device(staff)
    client = Client()
    first = _sign_in(client)
    assert first.status_code == 302 and first["Location"] == "/admin/signin/code/"
    assert "_auth_user_id" not in client.session
    assert client.get("/admin/").status_code == 302  # still signed out

    right_code = _code(device)
    wrong = client.post(
        "/admin/signin/code/", {"code": "111111" if right_code == "000000" else "000000"}
    )
    assert wrong.status_code == 200 and b"not valid" in wrong.content
    device.refresh_from_db()
    device.throttle_reset()
    right = client.post("/admin/signin/code/", {"code": _code(device)})
    assert right.status_code == 302 and right["Location"] == "/admin/"
    assert client.get("/admin/").status_code == 200


def test_a_role_that_needs_2fa_is_sent_to_set_it_up(staff: Any, settings: Settings) -> None:
    settings.KARNI_2FA_REQUIRED_ROLES = ["owner"]
    assign_role(staff, "owner")
    client = Client()
    assert _sign_in(client).status_code == 302
    page = client.get("/admin/")
    assert page.status_code == 302 and page["Location"].startswith("/admin/signin/setup/")

    setup = client.get(page["Location"])
    assert setup.status_code == 200 and b"<svg" in setup.content
    assert b"Your role needs two-factor sign-in" in setup.content
    again = client.get(page["Location"])
    pending = TOTPDevice.objects.get(user=staff, confirmed=False)  # a reload keeps the same key
    assert _secret(setup.content) == _secret(again.content)
    done = client.post(page["Location"], {"code": _code(pending)})
    assert done.status_code == 302
    assert TOTPDevice.objects.filter(user=staff, confirmed=True).count() == 1
    assert client.get("/admin/").status_code == 200


def test_signing_out_stays_open_while_setup_is_owed(staff: Any, settings: Settings) -> None:
    settings.KARNI_2FA_REQUIRED_ROLES = ["owner"]
    assign_role(staff, "owner")
    client = Client()
    _sign_in(client)
    out = client.post("/admin/logout/")
    assert out.status_code == 200
    assert "_auth_user_id" not in client.session


def test_a_role_without_the_rule_is_not_asked(staff: Any, settings: Settings) -> None:
    settings.KARNI_2FA_REQUIRED_ROLES = ["owner"]
    assign_role(staff, "editor")
    client = Client()
    _sign_in(client)
    assert client.get("/admin/").status_code == 200


def test_the_api_refuses_a_role_that_needs_2fa_until_it_is_set_up(
    staff: Any, settings: Settings
) -> None:
    settings.KARNI_2FA_REQUIRED_ROLES = ["owner"]
    assign_role(staff, "owner")
    api = APIClient()
    body = {"email": EMAIL, "password": PASSWORD}
    refused = api.post("/api/auth/login/", body, format="json")
    assert refused.status_code == 403 and refused.json()["code"] == "E238"
    _device(staff)
    gated = api.post("/api/auth/login/", body, format="json")
    assert gated.status_code == 200 and gated.json()["requires_2fa"] is True


def test_a_device_with_an_unverified_session_asks_the_code(staff: Any) -> None:
    client = Client()
    _sign_in(client)  # no device yet: signed in with the password
    device = _device(staff)
    page = client.get("/admin/")
    assert page.status_code == 302 and page["Location"].startswith("/admin/signin/code/")
    done = client.post(page["Location"], {"code": _code(device)})
    assert done.status_code == 302 and done["Location"] == "/admin/"
    assert client.get("/admin/").status_code == 200
