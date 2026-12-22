"""Sign-in safety: the lock-out after wrong passwords and the admin's password reset by email.

The 2FA pages of the admin need django-otp: tests/accounts/test_admin_2fa.py.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.core import checks
from django.core.cache import cache
from django.test import Client
from pytest_django import Settings
from rest_framework.test import APIClient

from karni.accounts import signin
from karni.accounts.emails import InMemoryEmailBackend

pytestmark = pytest.mark.django_db

EMAIL = "keeper@example.com"
PASSWORD = "right-pass-8812!"
WRONG = "wrong-pass-0000!"
LOGIN = "/admin/login/"


@pytest.fixture(autouse=True)
def _clean(settings: Settings) -> Iterator[None]:
    settings.KARNI_ACCOUNTS_EMAIL_BACKEND = "karni.accounts.emails.InMemoryEmailBackend"
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {},
    }
    InMemoryEmailBackend.clear()
    cache.clear()
    yield
    cache.clear()
    InMemoryEmailBackend.clear()


@pytest.fixture
def staff(django_user_model: Any) -> Any:
    return django_user_model.objects.create_user(email=EMAIL, password=PASSWORD, is_staff=True)


def _admin_login(client: Client, password: str, email: str = EMAIL) -> Any:
    return client.post(LOGIN, {"username": email, "password": password, "next": "/admin/"})


# lock-out


def test_the_default_backend_enforces_the_lock(settings: Settings) -> None:
    assert settings.AUTHENTICATION_BACKENDS == ["karni.accounts.signin.LockoutModelBackend"]
    assert signin.enforced()


def test_five_wrong_passwords_lock_the_admin_sign_in_even_for_the_right_one(staff: Any) -> None:
    client = Client()
    for _ in range(4):
        answer = _admin_login(client, WRONG)
        assert answer.status_code == 200
        assert b"locked" not in answer.content
    fifth = _admin_login(client, WRONG)
    assert b"locked for 15 more minutes" in fifth.content
    right = _admin_login(client, PASSWORD)
    assert right.status_code == 200, "the right password must not open a locked account"
    assert b"locked for" in right.content
    assert "_auth_user_id" not in client.session


def test_a_right_password_before_the_limit_clears_the_count(staff: Any) -> None:
    client = Client()
    for _ in range(4):
        _admin_login(client, WRONG)
    assert _admin_login(client, PASSWORD).status_code == 302
    client.logout()
    for _ in range(4):
        _admin_login(client, WRONG)
    assert not signin.locked(EMAIL)


def test_a_name_without_an_account_locks_the_same_way() -> None:
    client = Client()
    for _ in range(5):
        _admin_login(client, WRONG, email="nobody@example.com")
    assert signin.locked("NOBODY@example.com ")


def test_the_lock_ends_after_its_minutes(staff: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    for _ in range(5):
        signin.record_failure(EMAIL)
    assert signin.locked(EMAIL)
    later = signin.time.time() + 15 * 60 + 1
    monkeypatch.setattr(signin.time, "time", lambda: later)
    assert not signin.locked(EMAIL)


def test_the_api_names_the_lock_with_its_code(staff: Any) -> None:
    api = APIClient()
    for _ in range(5):
        api.post("/api/auth/login/", {"email": EMAIL, "password": WRONG}, format="json")
    answer = api.post("/api/auth/login/", {"email": EMAIL, "password": PASSWORD}, format="json")
    assert answer.status_code == 403
    assert answer.json()["code"] == "E237"
    assert int(answer["Retry-After"]) > 0


def test_zero_attempts_turns_the_lock_off(staff: Any, settings: Settings) -> None:
    settings.KARNI_SIGNIN_LOCKOUT_ATTEMPTS = 0
    client = Client()
    for _ in range(8):
        _admin_login(client, WRONG)
    assert _admin_login(client, PASSWORD).status_code == 302


def test_a_project_backend_list_without_the_lock_is_reported(settings: Settings) -> None:
    from karni.checks import check_signin_safety

    settings.AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
    codes = [message.id for message in check_signin_safety()]
    assert codes == ["karni.W238"]
    settings.KARNI_SIGNIN_LOCKOUT_ATTEMPTS = 0
    assert check_signin_safety() == []


def test_roles_that_need_2fa_without_2fa_are_reported(settings: Settings) -> None:
    from karni.checks import check_signin_safety

    settings.KARNI_2FA = False
    settings.KARNI_2FA_REQUIRED_ROLES = ["owner"]
    settings.DEBUG = True
    assert check_signin_safety() == []  # development: a password is enough
    settings.DEBUG = False
    messages = check_signin_safety()
    assert [message.id for message in messages] == ["karni.W237"]
    assert messages[0].level == checks.WARNING


# password reset in the admin


def test_the_sign_in_page_offers_the_password_reset(staff: Any) -> None:
    page = Client().get(LOGIN)
    assert b'href="/admin/password_reset/"' in page.content


def test_a_reset_by_email_sets_the_password_and_opens_the_lock(staff: Any) -> None:
    client = Client()
    for _ in range(5):
        _admin_login(client, WRONG)
    assert signin.locked(EMAIL)

    sent = client.post("/admin/password_reset/", {"email": EMAIL})
    assert sent.status_code == 302 and sent["Location"] == "/admin/password_reset/sent/"
    mail = InMemoryEmailBackend.outbox[-1]
    link = mail.context["link"]
    assert link.startswith("http://testserver/admin/password_reset/")
    path = link.removeprefix("http://testserver")

    form = client.get(path)
    assert form.status_code == 200 and form["Referrer-Policy"] == "same-origin"
    new = "a-brand-new-pass-551!"
    done = client.post(path, {"new_password1": new, "new_password2": new})
    assert done.status_code == 302 and done["Location"] == "/admin/login/"
    assert not signin.locked(EMAIL)
    assert _admin_login(client, new).status_code == 302

    again = client.get(path)
    assert b"does not work any more" in again.content
    assert b"works once, for 1 hour" in again.content


def test_the_reset_pages_name_their_buttons(staff: Any) -> None:
    page = Client().get("/admin/password_reset/")
    assert b"Email me a link" in page.content
    assert b"Back to sign-in" in page.content


def test_the_reset_page_answers_the_same_for_an_unknown_address(staff: Any) -> None:
    answer = Client().post("/admin/password_reset/", {"email": "nobody@example.com"})
    assert answer["Location"] == "/admin/password_reset/sent/"
    assert InMemoryEmailBackend.outbox == []


def test_one_reset_email_a_minute_per_address(staff: Any) -> None:
    client = Client()
    client.post("/admin/password_reset/", {"email": EMAIL})
    client.post("/admin/password_reset/", {"email": EMAIL})
    assert len(InMemoryEmailBackend.outbox) == 1


def test_the_reset_page_shares_the_rate_limit_of_the_api(
    staff: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from rest_framework.throttling import SimpleRateThrottle

    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "auth.password_reset", "2/hour")
    client = Client()
    for number in range(2):
        sent = client.post("/admin/password_reset/", {"email": f"someone{number}@example.com"})
        assert sent.status_code == 302
    refused = client.post("/admin/password_reset/", {"email": EMAIL})
    assert refused.status_code == 200 and b"Too many requests from here" in refused.content
    assert InMemoryEmailBackend.outbox == []


def test_the_reset_form_is_accepted_from_a_browser(staff: Any) -> None:
    """The page's Referrer-Policy keeps the Origin header a browser sends with the form."""
    client = Client(enforce_csrf_checks=True)
    page = client.get("/admin/password_reset/")
    assert page.status_code == 200
    token = client.cookies["csrftoken"].value
    sent = client.post(
        "/admin/password_reset/",
        {"email": EMAIL, "csrfmiddlewaretoken": token},
        headers={"origin": "http://testserver"},
    )
    assert sent.status_code == 302


def test_a_weak_or_mismatched_new_password_is_refused(staff: Any) -> None:
    client = Client()
    client.post("/admin/password_reset/", {"email": EMAIL})
    path = InMemoryEmailBackend.outbox[-1].context["link"].removeprefix("http://testserver")
    mismatch = client.post(path, {"new_password1": "one-pass-9911!", "new_password2": "two"})
    assert b"not the same" in mismatch.content
    weak = client.post(path, {"new_password1": "123", "new_password2": "123"})
    assert weak.status_code == 200 and b"too short" in weak.content
    assert b"Choose a new password" in weak.content  # the link still works
