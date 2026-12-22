"""The design has newer text: a template's text that changed after a staff edit is kept beside
the edit, marked in the admin, compared there and taken or dismissed."""

from __future__ import annotations

from typing import Any

import pytest
from django.template import Context, Template
from django.test import Client
from django.urls import reverse

from karni_site.checks import newer_design_warning
from karni_site.models import Block

pytestmark = pytest.mark.django_db


def render(text: str, key: str = "about.story") -> str:
    source = '{% load karni_site %}{% editable "' + key + '" %}' + text + "{% endeditable %}"
    return Template(source).render(Context({}))


def edited(key: str = "about.story") -> Block:
    render("Two bakers and one oven.", key)
    block = Block.objects.get(key=key)
    block.html = "Three bakers and one oven."
    block.save()
    return block


def signed_in(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def change_url(block: Block, view: str = "change") -> str:
    return reverse(f"admin:karni_site_block_{view}", args=[block.pk])


def test_a_new_template_text_waits_beside_the_edit() -> None:
    edited()
    assert render("Two bakers and a new oven.") == "Three bakers and one oven."
    block = Block.objects.get(key="about.story")
    assert block.newer_html == "Two bakers and a new oven."
    assert block.default_html == "Two bakers and one oven."
    assert block.design_has_newer_text
    # The template back at the text the edit was made on: nothing is newer.
    render("Two bakers and one oven.")
    assert not Block.objects.get(key="about.story").design_has_newer_text


def test_a_template_that_now_says_what_the_edit_says_is_followed_again() -> None:
    edited()
    render("Two bakers and a new oven.")
    assert render("Three bakers and one oven.") == "Three bakers and one oven."
    block = Block.objects.get(key="about.story")
    assert (block.newer_html, block.edited) == ("", False)
    assert render("Four bakers.") == "Four bakers."


def test_an_untouched_block_never_has_newer_text() -> None:
    render("First")
    render("Second")
    block = Block.objects.get(key="about.story")
    assert (block.html, block.newer_html, block.design_has_newer_text) == ("Second", "", False)


def test_take_and_keep() -> None:
    edited()
    render("Two bakers and a new oven.")
    block = Block.objects.get(key="about.story")
    block.keep_edit()
    block.refresh_from_db()
    assert (block.html, block.default_html, block.newer_html) == (
        "Three bakers and one oven.",
        "Two bakers and a new oven.",
        "",
    )
    assert render("Two bakers and a new oven.") == "Three bakers and one oven."
    render("Five bakers.")
    block = Block.objects.get(key="about.story")
    block.take_newer_text()
    assert not block.edited
    assert render("Five bakers.") == "Five bakers."


def test_karni_check_counts_the_blocks() -> None:
    assert newer_design_warning() is None
    edited()
    render("Two bakers and a new oven.")
    found = newer_design_warning()
    assert found is not None and found.startswith("SITE045: ") and "about.story" in found


def test_the_admin_marks_compares_and_takes_the_designs_text(editor: Any) -> None:
    block = edited()
    render("Two bakers and a new oven.")
    admin = signed_in(editor)
    listing = admin.get(reverse("admin:karni_site_block_changelist")).content.decode()
    assert "has newer text" in listing
    assert change_url(block, "compare_design") in listing
    filtered = admin.get(reverse("admin:karni_site_block_changelist") + "?design_newer=yes")
    assert "about.story" in filtered.content.decode()
    form = admin.get(change_url(block)).content.decode()
    assert "The design has newer text for this block" in form
    page = admin.get(change_url(block, "compare_design"))
    assert page.status_code == 200
    html = page.content.decode()
    assert "Three bakers and one oven." in html and "Two bakers and a new oven." in html
    assert "<del>Three</del><ins>Two</ins>" in html
    assert "<del>one</del><ins>a new</ins>" in html
    response = admin.post(change_url(block, "compare_design"), {"choice": "take"})
    assert response.status_code == 302
    block.refresh_from_db()
    assert (block.html, block.newer_html, block.edited) == ("Two bakers and a new oven.", "", False)
    listing = admin.get(reverse("admin:karni_site_block_changelist")).content.decode()
    assert change_url(block, "compare_design") not in listing


def test_the_admin_keeps_the_pages_text(editor: Any) -> None:
    block = edited()
    render("Two bakers and a new oven.")
    signed_in(editor).post(change_url(block, "compare_design"), {"choice": "keep"})
    block.refresh_from_db()
    assert (block.html, block.newer_html) == ("Three bakers and one oven.", "")


def test_the_list_action_takes_the_designs_text(editor: Any) -> None:
    first, second = edited("about.story"), edited("about.team")
    render("Two bakers and a new oven.", "about.story")
    signed_in(editor).post(
        reverse("admin:karni_site_block_changelist"),
        {"action": "take_design_text", "_selected_action": [str(first.pk), str(second.pk)]},
    )
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.html == "Two bakers and a new oven."
    assert second.html == "Three bakers and one oven."  # nothing newer: left alone


def test_without_newer_text_there_is_no_button(editor: Any) -> None:
    block = edited()
    form = signed_in(editor).get(change_url(block)).content.decode()
    assert change_url(block, "compare_design") not in form
