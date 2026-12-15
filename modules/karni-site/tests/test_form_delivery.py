"""Forms that deliver: the deploy check on form email (SITE050), the captcha (SITE051 to
SITE053) and the privacy line (SITE054).

The captcha tests use only the keys and the answer token the providers publish for tests,
and replace karni_site.captcha.post, the one network call, with what the provider's
documentation says those keys answer. Nothing leaves the machine.

This module is also a URLconf (``urlpatterns`` below): the site of tests/urls.py plus a
privacy page, for the tests that find the page by its URL name.
"""

from __future__ import annotations

import io
import urllib.error
from collections.abc import Mapping
from typing import Any

import pytest
from django.core import checks
from django.core.management import call_command
from django.http import HttpRequest, HttpResponse
from django.template import RequestContext, Template
from django.test import Client, RequestFactory
from django.urls import include, path
from karni.security.headers import csp_header_name
from pytest_django import Settings

from karni_site import captcha, deploy_checks
from karni_site.form_checks import privacy_notes
from tests.formapp.models import AppointmentRequest
from tests.urls import urlpatterns as site_urlpatterns


def _privacy_page(request: HttpRequest) -> HttpResponse:
    return HttpResponse("Privacy")


urlpatterns = [
    path("", include(([path("privacy-policy/", _privacy_page, name="privacy_policy")], "legal"))),
    *site_urlpatterns,
]

pytestmark = pytest.mark.django_db

FORM = "/forms/appointment_request/"
VALID = {
    "name": "Ada Lovelace",
    "email": "ada@example.com",
    "phone": "+14155550123",
    "reason": "checkup",
    "day": "2030-01-15",
    "message": "First time here.",
    "karni-next": "/book/#karni-form-appointment_request",
}
JSON = {"HTTP_ACCEPT": "application/json"}

# The providers' published test keys (Cloudflare Turnstile and hCaptcha documentation).
TURNSTILE_SITE_KEY = "1x00000000000000000000AA"  # always passes
TURNSTILE_PASSES = "1x0000000000000000000000000000000AA"
TURNSTILE_FAILS = "2x0000000000000000000000000000000AA"
TURNSTILE_TOKEN = "XXXX.DUMMY.TOKEN.XXXX"  # what the test site keys put in the form
HCAPTCHA_SITE_KEY = "10000000-ffff-ffff-ffff-000000000001"
HCAPTCHA_SECRET = "0x0000000000000000000000000000000000000000"
HCAPTCHA_TOKEN = "10000000-aaaa-bbbb-cccc-000000000001"


class FakeProviders:
    """What the providers answer the published test keys, without the network."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, data: Mapping[str, str], timeout: float) -> Mapping[str, Any]:
        self.calls.append((url, dict(data)))
        secret, token = data.get("secret"), data.get("response")
        if url == captcha.TURNSTILE.verify_url:
            if secret == TURNSTILE_PASSES and token == TURNSTILE_TOKEN:
                return {"success": True, "hostname": "example.com", "error-codes": []}
            return {"success": False, "error-codes": ["invalid-input-response"]}
        if url == captcha.HCAPTCHA.verify_url and secret == HCAPTCHA_SECRET:
            return {"success": token == HCAPTCHA_TOKEN}
        return {"success": False, "error-codes": ["invalid-input-secret"]}


@pytest.fixture
def providers(monkeypatch: pytest.MonkeyPatch) -> FakeProviders:
    fake = FakeProviders()
    monkeypatch.setattr(captcha, "post", fake)
    return fake


@pytest.fixture
def turnstile(settings: Settings, providers: FakeProviders) -> FakeProviders:
    settings.KARNI_SITE_CAPTCHA = "turnstile"
    settings.KARNI_SITE_CAPTCHA_SITE_KEY = TURNSTILE_SITE_KEY
    settings.KARNI_SITE_CAPTCHA_SECRET = TURNSTILE_PASSES
    return providers


def _policy(response: HttpResponse) -> dict[str, list[str]]:
    header = response.headers[csp_header_name()]
    return {
        part.split()[0]: part.split()[1:] for part in header.split("; ") if part.strip()
    }


# SITE050: form email without a mail server


SMTP = {
    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "EMAIL_HOST": "localhost",
    "DEFAULT_FROM_EMAIL": "Clinic <desk@clinic.example>",
}


def _deploy_ids() -> list[str]:
    found = checks.run_checks(include_deployment_checks=True, tags=[checks.Tags.security])
    return sorted({message.id for message in found if message.id})


def test_the_project_s_notifications_are_found() -> None:
    (found,) = deploy_checks.notifications()
    assert found.path.name == "listeners.py" and found.path.parent.name == "formapp"
    assert found.setting == "APPOINTMENT_RECIPIENTS" and found.line > 1


def test_form_email_without_a_mail_server_fails_the_deploy_check(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in SMTP.items():
        setattr(settings, name, value)
    monkeypatch.delenv("EMAIL_URL", raising=False)
    assert "karni.SITE050" in _deploy_ids()
    (message,) = deploy_checks.check_form_email()
    assert "listeners.py" in message.msg and "APPOINTMENT_RECIPIENTS" in message.msg
    assert "localhost:25" in message.msg and "EMAIL_URL" in str(message.hint)
    assert "karni mail test" in str(message.hint)


def test_a_mail_server_or_no_form_email_passes(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in SMTP.items():
        setattr(settings, name, value)
    monkeypatch.setenv("EMAIL_URL", "smtp+tls://user:pw@smtp.example.com:587")
    assert deploy_checks.check_form_email() == []
    monkeypatch.delenv("EMAIL_URL")
    settings.EMAIL_HOST = "smtp.example.com"  # set in settings.py, without EMAIL_URL
    assert deploy_checks.check_form_email() == []
    settings.EMAIL_HOST = "localhost"
    monkeypatch.setattr(deploy_checks, "notifications", lambda: [])
    assert deploy_checks.check_form_email() == []


def test_a_backend_that_sends_nothing_is_left_to_w520(settings: Settings) -> None:
    settings.EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    assert deploy_checks.check_form_email() == []


def test_karni_check_deploy_fails_on_it_unless_silenced(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in SMTP.items():
        setattr(settings, name, value)
    monkeypatch.delenv("EMAIL_URL", raising=False)
    out, err = io.StringIO(), io.StringIO()
    with pytest.raises(Exception, match="E702"):
        call_command("karni_check", "--deploy", "--no-suggestions", stdout=out, stderr=err)
    assert "karni.SITE050" in out.getvalue() + err.getvalue()
    settings.SILENCED_SYSTEM_CHECKS = ["karni.SITE050"]
    out, err = io.StringIO(), io.StringIO()
    try:
        call_command("karni_check", "--deploy", "--no-suggestions", stdout=out, stderr=err)
    except Exception:  # noqa: BLE001 - other deploy checks fail on the test settings
        pass
    assert "karni.SITE050" not in out.getvalue() + err.getvalue()


# the captcha


def test_without_a_captcha_the_page_and_its_policy_are_unchanged(client: Client) -> None:
    response = client.get("/book/")
    html = response.content.decode()
    assert "data-sitekey" not in html and "challenges.cloudflare.com" not in html
    assert "frame-src" not in _policy(response)


def test_turnstile_renders_once_and_opens_the_policy_on_that_page_only(
    client: Client, turnstile: FakeProviders
) -> None:
    response = client.get("/book/")
    html = response.content.decode()
    # Two forms on the page, two widgets, one script.
    assert html.count(f'data-sitekey="{TURNSTILE_SITE_KEY}"') == 2
    assert 'class="cf-turnstile karni-form-captcha"' in html and 'class="cf-turnstile mb-3"' in html
    assert html.count(f'<script src="{captcha.TURNSTILE.script}" async defer></script>') == 1
    assert 'data-karni-captcha="turnstile"' in html
    policy = _policy(response)
    assert "https://challenges.cloudflare.com" in policy["script-src"]
    assert policy["frame-src"] == ["'self'", "https://challenges.cloudflare.com"]
    assert "'unsafe-inline'" not in policy["script-src"]
    home = _policy(client.get("/"))
    assert "frame-src" not in home and "https://challenges.cloudflare.com" not in home["script-src"]


def test_a_good_answer_saves_the_form(client: Client, turnstile: FakeProviders) -> None:
    data = {**VALID, "cf-turnstile-response": TURNSTILE_TOKEN}
    response = client.post(FORM, data, REMOTE_ADDR="203.0.113.9")
    assert response.status_code == 303
    assert AppointmentRequest.objects.count() == 1
    ((url, sent),) = turnstile.calls
    assert url == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    assert sent == {
        "secret": TURNSTILE_PASSES,
        "response": TURNSTILE_TOKEN,
        "remoteip": "203.0.113.9",
    }


def test_no_answer_or_a_refused_one_saves_nothing(
    client: Client, settings: Settings, turnstile: FakeProviders
) -> None:
    response = client.post(FORM, VALID, **JSON)
    assert response.status_code == 400
    body = response.json()
    assert body["status"] == "unconfirmed" and body["message"].startswith("Please confirm")
    assert turnstile.calls == []  # nothing to ask the provider about
    settings.KARNI_SITE_CAPTCHA_SECRET = TURNSTILE_FAILS
    page = client.post(FORM, {**VALID, "cf-turnstile-response": TURNSTILE_TOKEN})
    assert page.status_code == 400
    assert "Please confirm that you are a person" in page.content.decode()
    assert AppointmentRequest.objects.count() == 0


def test_a_provider_that_does_not_answer_fails_closed(
    client: Client, turnstile: FakeProviders, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    def down(url: str, data: Mapping[str, str], timeout: float) -> Mapping[str, Any]:
        raise urllib.error.URLError("timed out")

    monkeypatch.setattr(captcha, "post", down)
    response = client.post(FORM, {**VALID, "cf-turnstile-response": TURNSTILE_TOKEN}, **JSON)
    assert response.status_code == 503 and response.json()["status"] == "failed"
    assert AppointmentRequest.objects.count() == 0
    assert "SITE053" in caplog.text and "turnstile" in caplog.text


def test_hcaptcha_with_its_test_keys(
    client: Client, settings: Settings, providers: FakeProviders
) -> None:
    settings.KARNI_SITE_CAPTCHA = "hcaptcha"
    settings.KARNI_SITE_CAPTCHA_SITE_KEY = HCAPTCHA_SITE_KEY
    settings.KARNI_SITE_CAPTCHA_SECRET = HCAPTCHA_SECRET
    page = client.get("/book/")
    assert f'class="h-captcha karni-form-captcha" data-sitekey="{HCAPTCHA_SITE_KEY}"' in (
        page.content.decode()
    )
    policy = _policy(page)
    for directive in ("script-src", "style-src", "connect-src", "frame-src"):
        assert "https://*.hcaptcha.com" in policy[directive], directive
    response = client.post(FORM, {**VALID, "h-captcha-response": HCAPTCHA_TOKEN})
    assert response.status_code == 303 and AppointmentRequest.objects.count() == 1
    assert providers.calls[0][1]["sitekey"] == HCAPTCHA_SITE_KEY
    refused = client.post(FORM, {**VALID, "h-captcha-response": "FAKE-TOKEN"}, **JSON)
    assert refused.json()["status"] == "unconfirmed"


def test_site051_names_an_unknown_provider_and_missing_keys(settings: Settings) -> None:
    assert captcha.problems() == []
    settings.KARNI_SITE_CAPTCHA = "recaptcha"
    (problem,) = captcha.problems()
    assert problem.startswith("SITE051:") and "'turnstile' or 'hcaptcha'" in problem
    settings.KARNI_SITE_CAPTCHA = "turnstile"
    settings.KARNI_SITE_CAPTCHA_SITE_KEY = TURNSTILE_SITE_KEY
    (problem,) = captcha.problems()
    assert "KARNI_SITE_CAPTCHA_SECRET is empty" in problem
    with pytest.raises(Exception, match="SITE051"):
        settings.KARNI_SITE_CAPTCHA_SITE_KEY = ""
        Template('{% load karni_site %}{% karni_form "subscriber" %}').render(
            RequestContext(RequestFactory().get("/"))
        )


def test_a_provider_of_the_project_s_own(settings: Settings) -> None:
    settings.KARNI_SITE_CAPTCHA = "tests.test_form_delivery.OWN"
    assert captcha.provider() is OWN


OWN = captcha.Provider(
    name="own",
    script="https://captcha.example.com/api.js",
    widget_class="own-captcha",
    field="own-response",
    verify_url="https://captcha.example.com/verify",
    csp={"script-src": ("https://captcha.example.com",)},
)


def test_site052_the_published_test_keys_in_production(turnstile: FakeProviders) -> None:
    assert "karni.SITE052" in _deploy_ids()
    (message,) = deploy_checks.check_captcha_keys()
    assert "KARNI_SITE_CAPTCHA_SITE_KEY and KARNI_SITE_CAPTCHA_SECRET hold" in message.msg


# the privacy line


def _render(source: str) -> str:
    return Template("{% load karni_site %}" + source).render(
        RequestContext(RequestFactory().get("/book/"))
    )


def test_no_privacy_page_no_line(settings: Settings) -> None:
    assert "karni-form-privacy" not in _render('{% karni_form "subscriber" %}')
    failures, warnings = privacy_notes()
    assert failures == []
    assert warnings and "SITE054" in warnings[0] and "no privacy page" in warnings[0]


def test_the_line_links_the_privacy_page_it_finds(settings: Settings) -> None:
    settings.ROOT_URLCONF = "tests.test_form_delivery"
    html = _render('{% karni_form "subscriber" %}')
    assert (
        '<p class="karni-form-privacy">By sending this form, you agree to our '
        '<a href="/privacy-policy/">privacy policy</a>.</p>'
    ) in html
    assert html.index("</button>") < html.index("karni-form-privacy") < html.index("</form>")


def test_the_design_and_the_settings_change_or_remove_the_line(settings: Settings) -> None:
    settings.KARNI_SITE_PRIVACY_URL = "/legal/privacy/"
    html = _render('{% karni_form "subscriber" privacy="We keep it safe: {how we use it}." %}')
    assert 'We keep it safe: <a href="/legal/privacy/">how we use it</a>.' in html
    assert "karni-form-privacy" not in _render('{% karni_form "subscriber" privacy="off" %}')
    assert 'class="form-text"' in _render('{% karni_form "subscriber" classes="bootstrap" %}')
    settings.KARNI_SITE_FORM_PRIVACY = False
    assert "karni-form-privacy" not in _render('{% karni_form "subscriber" %}')


def test_the_line_is_a_block_the_client_edits(settings: Settings) -> None:
    from karni_site.models import Block

    settings.KARNI_SITE_PRIVACY_URL = "/privacy/"
    _render('{% karni_form "subscriber" editable="book.newsletter" %}')
    block = Block.objects.get(key="book.newsletter.privacy")
    assert '<a href="/privacy/">privacy policy</a>' in block.html
    block.html = 'Read <a href="/privacy/">how we keep your address</a>.'
    block.save()  # as the admin saves it: sanitized, the cache cleared
    html = _render('{% karni_form "subscriber" editable="book.newsletter" %}')
    assert 'Read <a href="/privacy/">how we keep your address</a>.' in html


def test_a_setting_that_names_no_page_fails_the_check(settings: Settings) -> None:
    settings.KARNI_SITE_PRIVACY_URL = "website:no_such_page"
    failures, _warnings = privacy_notes()
    assert failures and failures[0].startswith("SITE054:") and "no_such_page" in failures[0]


def test_a_template_with_its_own_note_is_told(settings: Settings, tmp_path: Any) -> None:
    settings.KARNI_SITE_PRIVACY_URL = "/privacy/"
    folder = tmp_path / "website"
    folder.mkdir()
    (folder / "signup.html").write_text(
        '{% load karni_site %}{% karni_form "subscriber" %}\n'
        '<p class="note">By signing up you accept our <a href="/privacy/">privacy policy</a>.</p>\n'
        '{% karni_form "subscriber" privacy="off" %}<p>Privacy matters.</p>\n',
        encoding="utf-8",
    )
    settings.TEMPLATES = [
        {**settings.TEMPLATES[0], "DIRS": [*settings.TEMPLATES[0]["DIRS"], tmp_path]}
    ]
    _failures, warnings = privacy_notes()
    own = [line for line in warnings if "signup.html" in line]
    assert len(own) == 1 and "signup.html:1:" in own[0] and 'privacy="off"' in own[0]
