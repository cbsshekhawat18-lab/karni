"""KARNI_WHITE_LABEL: the site carries no trace of the tool it is built with.

With the setting on (and instant navigation on, so its script is covered too),
no page's HTML or headers name the tool: no generator tag, neutral form
classes, ids and field names, the scripts under the site's own static folder,
the data attributes under another prefix, and an admin sign-in screen that
names only the site. Off, everything is as before: the generator tag stays.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from django.contrib.staticfiles import finders
from django.test import Client
from pytest_django import Settings

pytestmark = [pytest.mark.urls("tests.white_urls"), pytest.mark.django_db]

TOOL = re.compile("karni", re.IGNORECASE)
PAGES = ["/", "/other/", "/book/", "/apply/", "/no-such-page/"]


@pytest.fixture
def white(settings: Settings) -> Settings:
    settings.KARNI_WHITE_LABEL = True
    settings.KARNI_SITE_INSTANT_NAV = True
    return settings


def traces(response: Any) -> list[str]:
    """Every place the tool's name shows in ``response``: header lines and HTML snippets."""
    found = [f"{key}: {value}" for key, value in response.items() if TOOL.search(f"{key}{value}")]
    html = response.content.decode()
    found += [html[max(0, m.start() - 60) : m.end() + 40] for m in TOOL.finditer(html)]
    return found


def test_no_page_names_the_tool(client: Client, white: Settings) -> None:
    for path in PAGES:
        response = client.get(path)
        assert response.status_code in (200, 404), (path, response.status_code)
        assert traces(response) == [], path
    home = client.get("/").content.decode()
    assert 'name="generator"' not in home
    # The scripts, from the site's own static folder, which serves them.
    assert '<script src="/static/site/nav.js" defer data-skip="' in home
    assert '<script src="/static/site/forms.js" defer data-nav-once data-prefix="form">' in home
    for name in ("site/forms.js", "site/nav.js"):
        assert finders.find(name), name
    # Neutral names a design's CSS and the script read.
    assert '<form id="appointment_request-form" class="site-form"' in home
    assert 'data-form-form="appointment_request"' in home
    assert 'name="form-next" value="/#appointment_request-form"' in home
    assert 'data-form-image="natural"' in home and "img[data-form-image]" in home
    assert 'data-form-children-from="testapp.Service"' in home


def test_a_form_sent_without_javascript_comes_back_without_the_tool(
    client: Client, white: Settings
) -> None:
    refused = client.post(
        "/forms/subscriber/", {"email": "not-an-email", "form-next": "/#subscriber-form"}
    )
    assert refused.status_code == 400
    assert traces(refused) == []
    sent = client.post(
        "/forms/subscriber/", {"email": "reader@example.com", "form-next": "/#subscriber-form"}
    )
    assert sent.status_code == 303
    assert sent["Location"] == "/?sent=subscriber#subscriber-form"
    assert traces(client.get(sent["Location"])) == []


def test_the_admin_sign_in_screen_names_only_the_site(client: Client, white: Settings) -> None:
    white.KARNI_ADMIN_LOGO = "karni"  # the tool's own mark: left out under the white label
    html = client.get("/admin/login/").content.decode()
    shown = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
    shown = re.sub(r"<[^>]+>", " ", shown)
    assert TOOL.search(shown) is None, " ".join(shown.split())
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    assert title is not None and TOOL.search(title.group(1)) is None
    assert "karni-mark" not in html


def test_the_default_stays_as_it_was(client: Client, settings: Settings) -> None:
    settings.KARNI_SITE_INSTANT_NAV = True
    home = client.get("/").content.decode()
    assert '<meta name="generator" content="Karni">' in home
    assert '<script src="/static/karni_site/nav.js" defer' in home
    assert '<script src="/static/karni_site/forms.js" defer data-nav-once></script>' in home
    assert '<form id="karni-form-appointment_request" class="karni-form"' in home
    assert 'data-karni-form="appointment_request"' in home
    assert 'name="karni-next"' in home
    assert 'data-karni-image="natural"' in home


def test_a_prefix_of_the_sites_own(client: Client, white: Settings) -> None:
    white.KARNI_SITE_DATA_PREFIX = "bakery"
    white.KARNI_SITE_STATIC_DIR = "bakery"
    home = client.get("/").content.decode()
    assert traces(client.get("/")) == []
    assert 'data-bakery-form="subscriber"' in home
    assert '<script src="/static/bakery/forms.js" defer data-nav-once data-prefix="bakery">' in home
    assert finders.find("bakery/nav.js")
