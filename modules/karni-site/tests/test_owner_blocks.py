"""The site's role preset (owner, editor, viewer) and blocks a template keeps for a role:
{% editable "give.bank" role="owner" %}. The editor cannot change the bank details; an
owner's change waits for a confirmation (karni-approvals) and emails every owner."""

from __future__ import annotations

from typing import Any

import pytest
from django.core import mail
from django.template import Template, TemplateSyntaxError
from django.test import Client
from django.urls import reverse
from karni.accounts.roles import declared_roles
from karni.exceptions import KarniWriteDeferred
from karni.middleware import current_user
from karni_approvals.models import PendingChange

from karni_site import guard
from karni_site.models import Block
from tests.conftest import make_user
from tests.formapp.models import AppointmentRequest

pytestmark = pytest.mark.django_db

BANK = "Account 0000 1111 at the Invented Savings Bank"


def signed_in(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def page(roles: None) -> dict[str, Block]:
    """The giving page rendered once: its blocks stored, two of them kept for the owner."""
    assert Client().get(reverse("website:bank_details")).status_code == 200
    return {block.key: block for block in Block.objects.filter(page="give")}


@pytest.fixture
def owner(roles: None) -> Any:
    return make_user("owner@example.com", "owner", staff=True)


def test_the_site_declares_owner_editor_and_viewer(roles: None) -> None:
    specs = {spec.slug: spec for spec in declared_roles()}
    assert {"owner", "editor", "viewer"} <= set(specs)
    assert specs["owner"].grants["*"] == "all"
    assert specs["owner"].grants["karni_approvals.pendingchange:approve"] == "all"
    viewer = specs["viewer"].grants
    assert viewer["formapp.appointmentrequest:view"] == "all"
    assert all(pattern.endswith(":view") for pattern in viewer)
    assert "testapp.service:view" not in viewer  # content, not the inbox


def test_role_is_stored_from_the_tag(page: dict[str, Block]) -> None:
    assert page["give.bank"].role == "owner"
    assert page["give.qr"].role == "owner"
    assert page["give.title"].role == ""


def test_role_needs_a_quoted_slug() -> None:
    with pytest.raises(TemplateSyntaxError) as caught:
        Template('{% load karni_site %}{% editable "a.b" role=owner %}x{% endeditable %}')
    assert 'role="owner"' in str(caught.value)


def test_the_editor_cannot_change_the_bank_details(page: dict[str, Block], editor: Any) -> None:
    client = signed_in(editor)
    bank = page["give.bank"]
    url = reverse("admin:karni_site_block_change", args=[bank.pk])
    shown = client.get(url)
    assert shown.status_code == 200  # read-only: the editor sees it, with who may change it
    assert b"Only the owner role changes this block" in shown.content
    assert b'name="text"' not in shown.content
    assert client.post(url, {"text": "Account 6666"}).status_code == 403
    with current_user(editor), pytest.raises(guard.BlockKeptForRole) as refused:
        bank.html = "Account 6666"
        bank.save()
    assert refused.value.code == "SITE060"
    bank.refresh_from_db()
    assert bank.html == BANK
    assert not PendingChange.objects.exists()  # refused, never proposed


def test_the_editor_still_changes_the_rest(page: dict[str, Block], editor: Any) -> None:
    title = page["give.title"]
    url = reverse("admin:karni_site_block_change", args=[title.pk])
    assert signed_in(editor).post(url, {"text": "Give today"}).status_code == 302
    title.refresh_from_db()
    assert title.html == "Give today"


def test_an_owners_change_needs_a_confirmation_and_emails_every_owner(
    page: dict[str, Block], owner: Any, django_capture_on_commit_callbacks: Any
) -> None:
    second = make_user("second-owner@example.com", "owner", staff=True)
    make_user("editor@example.com", "editor", staff=True)
    client = signed_in(owner)
    bank = page["give.bank"]
    with django_capture_on_commit_callbacks(execute=True):
        saved = client.post(
            reverse("admin:karni_site_block_change", args=[bank.pk]), {"text": "Account 2222"}
        )
    pending = PendingChange.objects.get()
    confirm = reverse("admin:karni_approvals_pendingchange_confirm", args=[pending.pk])
    assert saved.status_code == 302 and saved["Location"] == confirm
    bank.refresh_from_db()
    assert bank.html == BANK  # not written yet
    assert pending.roles == ["owner"]
    assert [message.to for message in mail.outbox] == [[second.email]]  # a change waits
    mail.outbox.clear()
    wrong = client.post(confirm, {"password": "not-mine", "confirm": ""})
    assert wrong.status_code == 200 and b"not your password" in wrong.content
    with django_capture_on_commit_callbacks(execute=True):
        done = client.post(confirm, {"password": "s3cret-pass-123", "confirm": ""})
    assert done.status_code == 302
    bank.refresh_from_db()
    assert bank.html == "Account 2222"
    (message,) = mail.outbox
    assert sorted(message.to) == sorted([owner.email, second.email])
    assert "Account 2222" in message.body
    rendered = Client().get(reverse("website:bank_details")).content.decode()
    assert "Account 2222" in rendered


def test_another_owner_may_approve_instead(page: dict[str, Block], owner: Any) -> None:
    from karni_approvals import services

    second = make_user("second-owner@example.com", "owner", staff=True)
    bank = page["give.bank"]
    bank.html = "Account 3333"
    with current_user(owner), pytest.raises(KarniWriteDeferred):
        bank.save()
    services.decide(PendingChange.objects.get(), second, "approve")
    bank.refresh_from_db()
    assert bank.html == "Account 3333"


def test_a_block_whose_page_has_not_rendered_since_is_kept_by_the_template(
    roles: None, editor: Any
) -> None:
    with current_user(None):
        bank = Block.objects.create(key="give.bank", html="old", default_html="old")
    assert bank.role == ""
    assert guard.kept_for(bank) == "owner"  # the template says so
    assert guard.may_change(editor, bank) is False


def test_staff_opening_the_page_stores_its_blocks_as_nobody(roles: None, editor: Any) -> None:
    assert signed_in(editor).get(reverse("website:bank_details")).status_code == 200
    assert Block.objects.get(key="give.bank").role == "owner"
    assert not PendingChange.objects.exists()


def test_reset_leaves_a_block_the_user_may_not_change(page: dict[str, Block], editor: Any) -> None:
    from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME

    with current_user(None):
        Block.objects.filter(key="give.bank").update(html="Account 4444")
    bank = Block.objects.get(key="give.bank")
    signed_in(editor).post(
        reverse("admin:karni_site_block_changelist"),
        {"action": "reset_to_template", ACTION_CHECKBOX_NAME: [bank.pk]},
    )
    bank.refresh_from_db()
    assert bank.html == "Account 4444"


def test_the_viewer_reads_and_exports_the_inbox_and_changes_nothing(roles: None) -> None:
    from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME

    viewer = make_user("viewer@example.com", "viewer", staff=True)
    with current_user(None):
        request = AppointmentRequest.objects.create(
            name="Ada Example", email="ada@example.com", day="2030-01-02"
        )
    client = signed_in(viewer)
    changelist = reverse("admin:formapp_appointmentrequest_changelist")
    assert client.get(changelist).status_code == 200
    exported = client.post(changelist, {"action": "export_csv", ACTION_CHECKBOX_NAME: [request.pk]})
    assert exported.status_code == 200
    body = b"".join(exported.streaming_content).decode()
    assert "ada@example.com" in body
    change = reverse("admin:formapp_appointmentrequest_change", args=[request.pk])
    assert client.post(change, {"name": "Changed"}).status_code == 403
    assert client.get(reverse("admin:karni_site_block_changelist")).status_code == 403


def test_karni_check_names_the_problems(roles: None, settings: Any, capsys: Any) -> None:
    from karni_site import checks, orphans

    settings.KARNI_SITE_OWNER_CONFIRM = "sometimes"
    failures = checks.run_checks()
    assert any(line.startswith("SITE063") for line in failures)
    settings.KARNI_SITE_OWNER_CONFIRM = "maker"
    settings.KARNI_SITE_OWNER_ROLE = "boss"  # the templates still say role="owner"
    orphans.forget()
    failures = checks.run_checks()
    assert any(line.startswith("SITE062") and "give.bank" in line for line in failures)
    settings.KARNI_SITE_OWNER_ROLE = "owner"
    assert not [line for line in checks.run_checks() if line.startswith("SITE06")]
    out = capsys.readouterr().out
    assert "SITE064" in out and "formapp.AppointmentRequest" in out


def test_without_approvals_check_says_the_change_is_not_confirmed(
    roles: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from django.apps import apps

    installed = apps.is_installed
    monkeypatch.setattr(
        apps, "is_installed", lambda name: name != "karni_approvals" and installed(name)
    )
    failures, warnings = guard.problems()
    assert failures == []
    assert any(line.startswith("SITE061") and "give.bank" in line for line in warnings)
