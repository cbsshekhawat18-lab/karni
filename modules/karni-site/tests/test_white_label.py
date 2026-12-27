"""KARNI_WHITE_LABEL: the site carries no trace of the tool it is built with.

With the setting on (and instant navigation on, so its script is covered too),
no page's HTML or headers name the tool: no generator tag, neutral form
classes, ids and field names, the scripts under the site's own static folder,
the data attributes under another prefix, and an admin sign-in screen that
names only the site. Off, everything is as before: the generator tag stays.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import Client
from pytest_django import Settings

pytestmark = [pytest.mark.urls("tests.white_urls"), pytest.mark.django_db]

TOOL = re.compile("karni", re.IGNORECASE)
PAGES = ["/", "/other/", "/book/", "/apply/", "/no-such-page/"]
REPO_ROOT = Path(__file__).resolve().parents[3]
GIFT_DOM = Path(__file__).with_name("gift_dom.js")
needs_gifts = pytest.mark.skipif(
    not getattr(settings, "GIFTS", False), reason="needs karni-payments"
)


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


# the gift page ----------------------------------------------------------------------


@pytest.fixture
def _payments() -> Any:
    from karni_payments.providers.test import TestProvider

    TestProvider.reset()
    yield
    TestProvider.reset()


@needs_gifts
def test_a_gift_page_names_the_tool_nowhere(
    client: Client, white: Settings, _payments: Any
) -> None:
    response = client.get("/give/")
    assert response.status_code == 200
    assert traces(response) == []
    html = response.content.decode()
    # gift.js from the site's own folder, told the prefix the way forms.js is.
    tag = '<script src="/static/site/gift.js" defer data-nav-once data-prefix="form"></script>'
    assert tag in html
    assert finders.find("site/gift.js")
    script = Path(str(finders.find("site/gift.js"))).read_text()
    assert 'getAttribute("data-prefix")' in script and "data-karni-" not in script
    # The planner's attributes and default classes carry no tool name.
    assert 'data-form-gift data-form-symbol="$" data-form-places="2"' in html
    assert 'data-form-amount="100"' in html and 'data-form-frequency="monthly"' in html
    assert "data-form-gift-amount" in html and 'data-form-gift-show="amount"' in html
    assert 'class="gift-frequency"' in html and 'class="gift-amounts"' in html
    assert 'class="gift-summary"' in html and 'class="gift-total"' in html


@needs_gifts
def test_the_coming_soon_gift_page_names_the_tool_nowhere(
    client: Client, white: Settings, _payments: Any
) -> None:
    white.KARNI_PAYMENTS_TEST_CHECKOUT_PAGE = False
    response = client.get("/give/")
    assert traces(response) == []
    html = response.content.decode()
    assert '<div id="giftform" class="site-form" data-form-gift-soon>' in html
    assert '<p class="gift-soon">' in html


def _jsdom() -> tuple[str, str] | None:
    """``(node, jsdom module)`` when node and packages/karni-ui's jsdom are installed."""
    node = shutil.which("node")
    module = REPO_ROOT / "packages" / "karni-ui" / "node_modules" / "jsdom"
    if node is None or not (module / "package.json").is_file():
        return None
    return node, str(module)


@needs_gifts
@pytest.mark.parametrize("white_label", [False, True], ids=["default", "white-label"])
def test_the_gift_planner_works_under_either_prefix(
    client: Client, settings: Settings, tmp_path: Path, _payments: Any, white_label: bool
) -> None:
    found = _jsdom()
    if found is None:
        pytest.skip("needs node and jsdom (npm ci in packages/karni-ui)")
    node, jsdom = found
    settings.KARNI_WHITE_LABEL = white_label
    page = tmp_path / "give.html"
    page.write_text(client.get("/give/").content.decode())
    prefix = "form" if white_label else ""
    script = str(finders.find("site/gift.js" if white_label else "karni_site/gift.js"))
    run = subprocess.run(
        [node, str(GIFT_DOM), jsdom, str(page), script, *([prefix] if prefix else [])],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["ready"] is True
    assert result["amount"] == "100" and result["pressed"] == "true"
    assert result["frequency"] == "monthly"
    assert result["shows"]["amount"] == "$100.00 / month"
    assert result["shows"]["frequency"] == "Monthly"


@needs_gifts
def test_the_gift_planner_binds_a_page_instant_navigation_swaps_in(
    client: Client, tmp_path: Path, _payments: Any
) -> None:
    # gift.js runs once (data-nav-once) and binds the next page's form on page:load.
    found = _jsdom()
    if found is None:
        pytest.skip("needs node and jsdom (npm ci in packages/karni-ui)")
    node, jsdom = found
    html = client.get("/give/").content.decode()
    assert re.search(r'<script src="[^"]*gift\.js" defer data-nav-once', html)
    page = tmp_path / "give.html"
    page.write_text(html)
    script = str(finders.find("karni_site/gift.js"))
    run = subprocess.run(
        [node, str(GIFT_DOM), jsdom, str(page), script],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        env={**os.environ, "GIFT_DOM_SWAP": "1"},
    )
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["ready"] is True
    assert result["amount"] == "100" and result["frequency"] == "monthly"
