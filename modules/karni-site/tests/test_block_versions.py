"""A block's versions: restore one from the History tab, and preview an unsaved change.

A restore is an ordinary change: an editor cannot restore a block kept for the
owner, and an owner's restore of one waits for the confirmation like any edit.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from karni.audit.models import ChangeLog
from karni_approvals.models import PendingChange

from karni_site.models import Block
from tests.conftest import make_user

pytestmark = pytest.mark.django_db

BANK = "Account 0000 1111 at the Invented Savings Bank"


def signed_in(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture(autouse=True)
def _fresh_cache() -> Any:
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def page(roles: None) -> dict[str, Block]:
    assert Client().get(reverse("website:bank_details")).status_code == 200
    return {block.key: block for block in Block.objects.filter(page="give")}


def _edit(client: Client, block: Block, text: str) -> None:
    url = reverse("admin:karni_site_block_change", args=[block.pk])
    assert client.post(url, {"text": text}).status_code == 302


def test_the_editor_restores_an_earlier_text(page: dict[str, Block], editor: Any) -> None:
    client = signed_in(editor)
    title = page["give.title"]
    _edit(client, title, "First words")
    _edit(client, title, "Second words")
    first = ChangeLog.objects.for_object(title).order_by("timestamp", "id").first()
    assert first is not None and first.diff["html"][1] == "First words"
    history = client.get(reverse("admin:karni_site_block_history", args=[title.pk]))
    url = reverse("admin:karni_site_block_restore_version", args=[title.pk, first.pk])
    assert url in history.content.decode()
    ask = client.get(url)
    assert b"Second words" in ask.content and b"First words" in ask.content
    assert client.post(url).status_code == 302
    title.refresh_from_db()
    assert title.html == "First words"
    assert "First words" in Client().get(reverse("website:bank_details")).content.decode()


def _owner_edit(client: Client, block: Block, text: str) -> None:
    """An owner's change of a kept block: saved, then confirmed with the password."""
    client.post(reverse("admin:karni_site_block_change", args=[block.pk]), {"text": text})
    pending = PendingChange.objects.filter(status="pending").get()
    client.post(
        reverse("admin:karni_approvals_pendingchange_confirm", args=[pending.pk]),
        {"password": "s3cret-pass-123", "confirm": ""},
    )


@pytest.fixture
def bank_versions(page: dict[str, Block]) -> tuple[Block, Client, ChangeLog]:
    """The bank details changed twice by an owner: its first version and the owner's client."""
    owner = make_user("owner@example.com", "owner", staff=True)
    client = signed_in(owner)
    bank = page["give.bank"]
    _owner_edit(client, bank, "Account 2222")
    _owner_edit(client, bank, "Account 3333")
    bank.refresh_from_db()
    assert bank.html == "Account 3333"
    first = ChangeLog.objects.for_object(bank).order_by("timestamp", "id").first()
    assert first is not None and first.diff["html"][1] == "Account 2222"
    return bank, client, first


def test_the_editor_cannot_restore_the_bank_details(
    bank_versions: tuple[Block, Client, ChangeLog], editor: Any
) -> None:
    bank, _owner, first = bank_versions
    url = reverse("admin:karni_site_block_restore_version", args=[bank.pk, first.pk])
    client = signed_in(editor)
    history = client.get(reverse("admin:karni_site_block_history", args=[bank.pk]))
    assert history.status_code == 200 and url not in history.content.decode()
    assert client.post(url).status_code == 403
    bank.refresh_from_db()
    assert bank.html == "Account 3333"


def test_an_owners_restore_waits_for_the_confirmation(
    bank_versions: tuple[Block, Client, ChangeLog],
) -> None:
    bank, client, first = bank_versions
    url = reverse("admin:karni_site_block_restore_version", args=[bank.pk, first.pk])
    answer = client.post(url)
    pending = PendingChange.objects.filter(status="pending").get()
    confirm = reverse("admin:karni_approvals_pendingchange_confirm", args=[pending.pk])
    assert answer.status_code == 302 and answer["Location"] == confirm
    bank.refresh_from_db()
    assert bank.html == "Account 3333"  # not written before the confirmation
    client.post(confirm, {"password": "s3cret-pass-123", "confirm": ""})
    bank.refresh_from_db()
    assert bank.html == "Account 2222"


def test_preview_shows_the_unsaved_text_on_the_page_and_saves_nothing(
    page: dict[str, Block], editor: Any
) -> None:
    title = page["give.title"]
    before = title.html
    client = signed_in(editor)
    change = client.get(reverse("admin:karni_site_block_change", args=[title.pk]))
    url = reverse("admin:karni_site_block_preview", args=[title.pk])
    assert url in change.content.decode() and b"Preview on the page" in change.content
    shown = client.post(url, {"text": "Words not saved yet"})
    assert shown.status_code == 200
    body = shown.content.decode()
    assert "Words not saved yet" in body and "data-karni-preview" in body
    assert shown["X-Robots-Tag"] == "noindex" and "no-store" in shown["Cache-Control"]
    title.refresh_from_db()
    assert title.html == before
    assert (
        "Words not saved yet" not in Client().get(reverse("website:bank_details")).content.decode()
    )


def test_preview_cleans_the_text_as_a_save_would(page: dict[str, Block], editor: Any) -> None:
    title = page["give.title"]
    url = reverse("admin:karni_site_block_preview", args=[title.pk])
    shown = signed_in(editor).post(url, {"text": "Hi <script>alert(1)</script>"})
    assert "<script>alert(1)</script>" not in shown.content.decode()


def test_no_preview_for_a_block_the_user_may_not_change(
    page: dict[str, Block], editor: Any
) -> None:
    bank = page["give.bank"]
    client = signed_in(editor)
    change = client.get(reverse("admin:karni_site_block_change", args=[bank.pk]))
    assert b"Preview on the page" not in change.content
    url = reverse("admin:karni_site_block_preview", args=[bank.pk])
    assert client.post(url, {"text": "Account 6666"}).status_code == 403


def test_preview_before_any_page_showed_the_block_says_so(roles: None, editor: Any) -> None:
    block = Block.objects.create(key="lonely.text", html="x", default_html="x")
    url = reverse("admin:karni_site_block_preview", args=[block.pk])
    answer = signed_in(editor).post(url, {"text": "y"})
    assert answer.status_code == 404 and b"Open the page on the site once" in answer.content
