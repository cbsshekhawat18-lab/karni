"""What the site lacks before ``karni launch``: manage.py karni_site_launch (SITE055 to SITE058).

The mail server check is replaced by a fake probe: no test opens a connection.

This module is also a URLconf (``urlpatterns`` below): the site of tests/urls.py plus a
page that still shows the blanks a design leaves.
"""

from __future__ import annotations

import io
import json
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.http import HttpRequest, HttpResponse
from django.urls import path
from karni.mailcheck import Delivery
from pytest_django import Settings

from karni_site import launch
from karni_site.management.commands.karni_site_launch import Command
from karni_site.sitesettings import get_site_settings
from tests.urls import urlpatterns as site_urlpatterns

BLANKS = """<!doctype html><html><head><title>Give</title>
<script>var note = "TODO: not shown";</script></head><body>
<h1>Give</h1>
<p>Lorem ipsum dolor sit amet.</p>
<table><tr><th>Account</th><td>Email <a href="mailto:office@riverside.test">us</a>
for our payment details</td></tr>
<tr><th>Phone</th><td>XXX-XXX-XXXX</td></tr></table>
<p>Signed, [Your name]. Questions: help@example.org</p>
</body></html>"""


def _blanks(request: HttpRequest) -> HttpResponse:
    return HttpResponse(BLANKS)


urlpatterns = [path("give/", _blanks, name="give"), *site_urlpatterns]

pytestmark = pytest.mark.django_db

DOMAIN = "riverside.test"


def answered(ok: bool = True) -> Any:
    def probe() -> Delivery:
        return Delivery(ok, "mail.riverside.test:587 (TLS)", "", "" if ok else "it refused.")

    return probe


@pytest.fixture
def ready(settings: Settings) -> Settings:
    """A project with every detail the launch needs (the form email through a fake server)."""
    settings.APPOINTMENT_RECIPIENTS = ["desk@riverside.test"]
    settings.DEFAULT_FROM_EMAIL = "Riverside Clinic <noreply@riverside.test>"
    site = get_site_settings()
    site.name, site.email = "Riverside Clinic", "office@riverside.test"
    site.save()
    return settings


def codes(found: list[launch.Finding]) -> list[str]:
    return [finding.code for finding in found]


def test_a_ready_site_lacks_nothing(ready: Settings) -> None:
    assert launch.run(DOMAIN, probe=answered()) == []


def test_the_form_email_needs_recipients_a_server_and_a_sender_at_the_domain(
    ready: Settings,
) -> None:
    ready.APPOINTMENT_RECIPIENTS = []
    ready.DEFAULT_FROM_EMAIL = "webmaster@localhost"
    found = launch.form_email(DOMAIN, answered(ok=False))
    assert codes(found) == ["SITE055"] * 3
    assert "APPOINTMENT_RECIPIENTS is empty" in found[0].message
    assert "listeners.py" in found[0].message
    assert "does not reach a mail server" in found[1].message
    assert found[1].message.endswith("it refused. Check it with `karni mail test <address>`.")
    assert "'webmaster@localhost'" in found[2].message


def test_the_form_email_without_email_url_is_lost(
    ready: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    ready.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    ready.EMAIL_HOST = "localhost"
    monkeypatch.delenv("EMAIL_URL", raising=False)

    def never() -> Delivery:
        raise AssertionError("no probe when the server is Django's default")

    (found,) = launch.form_email(DOMAIN, never)
    assert "EMAIL_URL is not set" in found.message and "localhost:25" in found.message


def test_without_a_form_that_emails_staff_there_is_nothing_to_check(
    ready: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from karni_site import deploy_checks

    monkeypatch.setattr(deploy_checks, "notifications", lambda: [])
    ready.DEFAULT_FROM_EMAIL = "webmaster@localhost"
    assert launch.form_email(DOMAIN, answered(ok=False)) == []


def test_robots_and_the_sitemap_are_judged_as_the_launched_site_serves_them(
    ready: Settings,
) -> None:
    ready.KARNI_SITE_ALLOW_INDEXING = False  # closed now: the launch opens it
    ready.KARNI_SITE_URL = "https://staging.riverside.test"
    assert launch.robots_and_sitemap(DOMAIN) == []


def test_a_sitemap_on_another_host_is_found(
    ready: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from django.test.utils import override_settings

    real = launch.launched

    def elsewhere(domain: str) -> Any:
        class Both:
            def __enter__(self) -> None:
                self.outer = real(domain)
                self.outer.__enter__()
                self.inner = override_settings(KARNI_SITE_URL="https://old.example.net")
                self.inner.__enter__()

            def __exit__(self, *exc: object) -> None:
                self.inner.__exit__(*exc)
                self.outer.__exit__(*exc)

        return Both()

    monkeypatch.setattr(launch, "launched", elsewhere)
    (found,) = launch.robots_and_sitemap(DOMAIN)
    assert found.code == "SITE056"
    assert "not on https://riverside.test/" in found.message
    assert "https://old.example.net/" in found.message


def test_robots_that_keeps_crawlers_out_is_found(
    ready: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from karni_site import seo_views

    monkeypatch.setattr(seo_views, "indexing_allowed", lambda: False)
    found = launch.robots_and_sitemap(DOMAIN)
    assert [f.message for f in found][:1] == ["robots.txt keeps every crawler out (Disallow: /)."]


def test_placeholders_name_the_page_and_the_blank(ready: Settings) -> None:
    ready.ROOT_URLCONF = __name__
    found = launch.placeholders(DOMAIN)
    assert {f.code for f in found} == {"SITE057"}
    on_give = [f.message for f in found if f.message.startswith("/give/ ")]
    named = sorted(message.split(" shows ")[1].split(":")[0] for message in on_give)
    assert named == [
        "a bracketed blank",
        "a run of X",
        "an example address",
        "details given on request",
        "sample text",
    ]
    assert not any("TODO" in message for message in on_give), "scripts are not words"
    (request,) = [m for m in on_give if "details given on request" in m]
    assert "for our payment details" in request


def test_the_project_replaces_the_placeholders(ready: Settings) -> None:
    ready.ROOT_URLCONF = __name__
    ready.KARNI_SITE_LAUNCH_PLACEHOLDERS = {**launch.PLACEHOLDERS, "a run of X": None}
    named = {f.message.split(" shows ")[1].split(":")[0] for f in launch.placeholders(DOMAIN)}
    assert "a run of X" not in named and "sample text" in named


def test_empty_site_details_and_listed_settings_are_found(ready: Settings) -> None:
    site = get_site_settings()
    site.email = ""
    site.save()
    ready.PAYMENT_ACCOUNT_ID = "  "
    ready.KARNI_SITE_LAUNCH_SETTINGS = ["PAYMENT_ACCOUNT_ID", "APPOINTMENT_RECIPIENTS"]
    found = launch.site_details(DOMAIN)
    assert codes(found) == ["SITE058", "SITE058"]
    assert "site's email is empty" in found[0].message
    assert found[1].message.startswith("PAYMENT_ACCOUNT_ID is empty")


def test_the_command_prints_json_for_karni_launch(
    ready: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    import karni.mailcheck

    monkeypatch.setattr(karni.mailcheck, "probe", answered(ok=False))
    out = io.StringIO()
    call_command("karni_site_launch", "--domain", "Riverside.test/", "--json", stdout=out)
    data = json.loads(out.getvalue())
    assert data["domain"] == DOMAIN
    assert [f["code"] for f in data["findings"]] == ["SITE055"]

    out = io.StringIO()
    call_command("karni_site_launch", "--domain", DOMAIN, stdout=out)
    assert out.getvalue().splitlines()[-1] == (
        "karni_site_launch: 1 thing(s) missing before launch at riverside.test."
    )


def test_a_project_without_the_module_has_nothing_to_launch(settings: Settings) -> None:
    settings.INSTALLED_APPS = [a for a in settings.INSTALLED_APPS if a != "karni_site"]
    with pytest.raises(CommandError, match="no public site to launch"):
        Command().handle(domain=DOMAIN, json=True)
