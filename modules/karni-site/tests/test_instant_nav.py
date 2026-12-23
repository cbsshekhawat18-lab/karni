"""KARNI_SITE_INSTANT_NAV: the site's pages swap in place, in a real browser.

* Off by default: no script on the page.
* On, ``{% karni_seo %}`` adds ``karni_site/nav.js`` (a static file, so the
  Content-Security-Policy allows it as it is) with the paths it leaves alone.
* In a browser: a link is fetched while the pointer rests on it, a click swaps
  the title, description, canonical link, JSON-LD, ``lang`` and body; Back
  and Forward swap again; the admin, a file, a download, a new tab, another
  origin, a ``data-no-swap`` link and a failing page load as usual; a form on
  a swapped-in page submits in place; ``page:leave`` and ``page:load`` fire.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from django.test import Client
from pytest_django import Settings

from karni_site import checks, instantnav

REPO_ROOT = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.urls("tests.nav_urls")


@pytest.fixture
def nav(settings: Settings) -> Settings:
    settings.KARNI_SITE_INSTANT_NAV = True
    settings.KARNI_SITE_JSONLD = "tests.nav_urls.jsonld"
    return settings


@pytest.mark.django_db
def test_off_by_default_no_script(client: Client, settings: Settings) -> None:
    settings.KARNI_SITE_JSONLD = "tests.nav_urls.jsonld"
    html = client.get("/").content.decode()
    assert "nav.js" not in html and "data-skip" not in html


@pytest.mark.django_db
def test_on_the_head_names_the_script_and_the_paths_it_leaves_alone(
    client: Client, nav: Settings
) -> None:
    nav.KARNI_SITE_INSTANT_NAV_SKIP = ["/downloads/"]
    nav.KARNI_FRONTEND_URL = "https://example.com/staff/"
    html = client.get("/").content.decode()
    head = html.split("</head>", 1)[0]
    tag = '<script src="/static/karni_site/nav.js" defer data-skip="'
    assert head.count(tag) == 1, head
    skip = head.split(tag, 1)[1].split('"', 1)[0].split()
    assert skip == ["/api/", "/staff/", "/static/", "/media/", "/downloads/"]
    # The admin's path is never written into a public page: its answer has no nav.js.
    assert "/admin/" not in skip


def test_the_script_is_a_static_file_with_no_inline_code() -> None:
    script = Path(instantnav.__file__).parent / "static" / "karni_site" / "nav.js"
    text = script.read_text()
    assert "page:leave" in text and "page:load" in text
    assert "eval(" not in text and "innerHTML" not in text


@pytest.mark.parametrize(
    ("value", "problem"),
    [
        (["downloads/"], "holds 'downloads/', which does not start"),
        ("/downloads/", "is a str. It is a list"),
        (["/downloads/"], None),
        ([], None),
    ],
)
def test_karni_check_names_a_skip_path_that_is_not_one(
    settings: Settings, value: Any, problem: str | None
) -> None:
    settings.KARNI_SITE_INSTANT_NAV_SKIP = value
    found = [line for line in checks.run_checks() if line.startswith("SITE080")]
    if problem is None:
        assert found == []
    else:
        assert len(found) == 1 and problem in found[0], found


# in a browser

BROWSER = Path(__file__).with_name("nav_browser.js")


def _playwright() -> tuple[str, str] | None:
    """``(node, playwright module)`` when node, Playwright and its Chromium are installed.

    Playwright comes from the node_modules folder ``KARNI_TEST_PLAYWRIGHT``
    names, else packages/karni-ui's (``npm ci`` there), and its browser from
    ``npx playwright install chromium``.
    """
    node = shutil.which("node")
    if node is None:
        return None
    folders = [REPO_ROOT / "packages" / "karni-ui" / "node_modules"]
    if os.environ.get("KARNI_TEST_PLAYWRIGHT"):
        folders.insert(0, Path(os.environ["KARNI_TEST_PLAYWRIGHT"]))
    for folder in folders:
        module = folder / "playwright"
        if not (module / "package.json").is_file():
            continue
        probe = subprocess.run(
            [
                node,
                "-e",
                "const p = require(process.argv[1]);"
                "process.exit(require('fs').existsSync(p.chromium.executablePath()) ? 0 : 1)",
                str(module),
            ],
            capture_output=True,
            check=False,
        )
        if probe.returncode == 0:
            return node, str(module)
    return None


@pytest.mark.parametrize("white_label", [False, True], ids=["default", "white-label"])
@pytest.mark.django_db(transaction=True)
def test_pages_swap_in_place_in_a_browser(
    live_server: Any, nav: Settings, tmp_path: Path, white_label: bool
) -> None:
    found = _playwright()
    if found is None:
        pytest.skip(
            "needs node, Playwright and its Chromium (npm ci in packages/karni-ui, then "
            "npx playwright install chromium)"
        )
    node, playwright = found
    nav.KARNI_CSP_REPORT_ONLY = False  # enforced, as in production
    nav.KARNI_WHITE_LABEL = white_label  # the scripts from /static/site/, data-form-*
    shots = Path(os.environ.get("KARNI_TEST_SHOTS", tmp_path))
    run = subprocess.run(
        [
            node,
            str(BROWSER),
            playwright,
            live_server.url,
            str(shots),
            "form" if white_label else "karni",
            "subscriber-form" if white_label else "karni-form-subscriber",
            "white-nav" if white_label else "nav",
        ],
        text=True,
        capture_output=True,
        check=False,
        timeout=240,
    )
    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-3000:]
    result = json.loads(run.stdout.strip().splitlines()[-1])
    assert result["problems"] == [], result["problems"]
    assert set(result["widths"]) == {"desktop", "phone"}
    for name, r in result["widths"].items():
        assert r["prefetched"] == 1, (name, r)
        assert r["fetchesAfterClick"] == 1, (name, "the click used the prefetched page", r)
        swap = r["swap"]
        assert swap["marker"] == "kept" and swap["url"] == "/two/", (name, swap)
        assert swap["h1"] == "Page two" and swap["lang"] == "fr", (name, swap)
        assert swap["description"] == "The second page, with a form.", (name, swap)
        assert swap["descriptions"] == 1, (name, swap)
        assert swap["canonical"].endswith("/two/") and swap["jsonld"] == "/two/", (name, swap)
        assert swap["ogTitle"] == "Two", (name, swap)
        assert swap["runs"] == "2", (name, "the body's script ran again", swap)
        assert swap["events"] == [["leave", "/"], ["load", "/two/"]], (name, swap)
        assert r["form"] == {
            "message": "You are on the list.",
            "url": "/two/",
            "marker": "kept",
        }, (name, r["form"])
        assert r["fragment"] == {"hash": "#later", "y": True}, (name, r["fragment"])
        assert r["back"] == {"url": "/two/", "h1": "Page two", "marker": "kept", "lang": "fr"}
        assert r["backAgain"] == {"url": "/", "marker": "kept", "lang": "en", "jsonld": "/"}
        assert r["forward"] == {"url": "/two/", "marker": "kept"}
        # One document for all of it: every move was a swap.
        assert r["documents"] == ["/"], (name, r["documents"])
        assert r["usual"] == {
            "to-broken": {"url": "/broken/", "marker": None},
            "to-admin": {"url": "/admin/login/", "marker": None},
            "to-file": {"url": "/static/karni_site/forms.js", "marker": None},
            "to-full": {"url": "/two/", "marker": None},
        }, (name, r["usual"])
        # The script takes a link to a page of the site and leaves these to the browser.
        assert r["taken"] == [
            ["to-two", True],
            ["to-download", False],
            ["to-tab", False],
            ["to-away", False],
        ], (name, r["taken"])
