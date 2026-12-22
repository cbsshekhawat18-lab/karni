"""``KARNI_SITE_ADMIN_SIMPLE``: the simple admin a site starts with (site report 4, item 11).

A site's team finds the website's words and pictures first, under plain names,
by the page they are on; new form messages in an inbox with a number; the
usual jobs one click away. Invented fixtures: a small invented site's blocks
and a clinic's appointment requests.
"""

from __future__ import annotations

import datetime
import html
from typing import Any

from django.test import Client, RequestFactory
from karni.admin.menu import sidebar_navigation
from karni.checks import check_admin_menu
from pytest_django import Settings

from karni_site.models import Block
from tests.formapp.models import AppointmentRequest


def _simple(settings: Settings, **more: Any) -> None:
    settings.KARNI_ADMIN_SIMPLE = {**settings.KARNI_SITE_ADMIN_SIMPLE, **more}


def _content() -> None:
    Block.objects.create(key="get_involved.hero.title", html="Lend a hand")
    Block.objects.create(key="about.story", html="Founded by neighbours.")
    Block.objects.create(key="shared.footer.note", html="Thank you for visiting.")
    AppointmentRequest.objects.create(
        name="Ada Example", email="ada@example.com", reason="checkup", day=datetime.date.today()
    )


def _menu(user: Any) -> dict[str, list[tuple[str, Any]]]:
    request = RequestFactory().get("/admin/")
    request.user = user
    return {
        str(group["title"]): [
            (html.unescape(str(item["title"])), item.get("badge")) for item in group["items"]
        ]
        for group in sidebar_navigation(request)
    }


def test_every_label_of_the_preset_is_installed(settings: Settings) -> None:
    _simple(settings)
    assert check_admin_menu() == []


def test_the_owner_finds_the_website_first_and_new_messages_with_a_number(
    owner: Any, settings: Settings
) -> None:
    _content()
    _simple(settings)
    found = _menu(owner)
    assert list(found)[:4] == ["Website", "Inbox", "Content", "Settings"]
    assert found["Website"] == [
        ("Words & pictures on pages", None),
        ("Menus", None),
        ("Page titles for Google", None),
    ]
    assert found["Inbox"] == [("Appointment requests", 1)]
    assert found["Settings"] == [("Site details (name, logo, email)", None), ("Logins", None)]


def test_words_and_pictures_are_listed_by_page_name_without_keys(
    owner: Any, settings: Settings
) -> None:
    _content()
    client = Client()
    client.force_login(owner)
    plain = client.get("/admin/karni_site/block/").content.decode()
    _simple(settings, pages={"shared": "Every page (header & footer)"})
    page = client.get("/admin/karni_site/block/").content.decode()
    assert '<h1 class="karni-plain-title">Words &amp; pictures on pages</h1>' in page
    assert "/delete/" not in page and "/delete/" in plain  # a page makes its blocks again
    assert "Get involved" in page and "Every page (header &amp; footer)" in page
    assert "field-key" not in page and "field-on_page" in page  # no key column
    assert "field-key" in plain and "Words &amp; pictures" not in plain
    one = client.get("/admin/karni_site/block/?page__exact=about").context["cl"]
    assert [block.key for block in one.result_list] == ["about.story"]
    words = client.get("/admin/karni_site/block/?kind__exact=text").context["cl"]
    assert words.result_count == 3


def test_a_block_is_edited_as_words_on_its_named_page(owner: Any, settings: Settings) -> None:
    _content()
    block = Block.objects.get(key="get_involved.hero.title")
    client = Client()
    client.force_login(owner)
    _simple(settings)
    response = client.get(f"/admin/karni_site/block/{block.pk}/change/")
    form = response.context["adminform"].form
    assert form.fields["text"].label == "Words"
    assert "Get involved" in response.content.decode()
    settings.KARNI_ADMIN_SIMPLE = None
    again = client.get(f"/admin/karni_site/block/{block.pk}/change/")
    assert again.context["adminform"].form.fields["text"].label != "Words"  # not leaked


def test_the_dashboard_offers_the_sites_jobs_and_the_inbox(owner: Any, settings: Settings) -> None:
    _content()
    _simple(settings)
    client = Client()
    client.force_login(owner)
    simple = client.get("/admin/").context["karni_simple"]
    assert [job["title"] for job in simple["jobs"]] == [
        "Change words on a page",
        "Replace a picture on a page",
        "Change the menus",
        "Change page titles for Google",
        "Update name, logo or email",
    ]
    assert simple["jobs"][0]["url"].endswith("/karni_site/block/?kind__exact=text")
    card = simple["inbox"][0]
    assert (card["title"], card["count"]) == ("New appointment requests", 1)
    assert card["rows"][0]["label"] == "Ada Example"


def test_the_editor_gets_the_content_jobs_and_no_logins(editor: Any, settings: Settings) -> None:
    _simple(settings)
    found = _menu(editor)
    assert "Logins" not in [title for _group, items in found.items() for title, _badge in items]
    client = Client()
    client.force_login(editor)
    jobs = [job["title"] for job in client.get("/admin/").context["karni_simple"]["jobs"]]
    assert "Change words on a page" in jobs
