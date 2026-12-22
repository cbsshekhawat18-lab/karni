"""Per-row guards and a maker who confirms alone: approval_when, approver_roles as a method
and approval_confirm = "maker" (a team of one confirms with their password; every holder of
the row's role is emailed once it is written)."""

from __future__ import annotations

from typing import Any

import pytest
from django.core import mail
from django.test import Client
from django.urls import reverse
from karni.exceptions import KarniWriteDeferred
from karni.middleware import current_user

from karni_approvals import services
from karni_approvals.meta import approval_policy
from karni_approvals.models import PendingChange
from tests.conftest import make_user
from tests.testapp.models import Payee

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner() -> Any:
    return make_user("owner@example.com", "owner", staff=True)


@pytest.fixture
def payee() -> Payee:
    return Payee.objects.create(name="Bank", account="111", role="owner")


def held(row: Payee, user: Any, **values: Any) -> PendingChange:
    for name, value in values.items():
        setattr(row, name, value)
    with current_user(user), pytest.raises(KarniWriteDeferred) as caught:
        row.save()
    assert caught.value.admin_view == "karni_approvals_pendingchange_confirm"
    return PendingChange.objects.get(pk=caught.value.admin_args[0])


def test_the_policy_reads_the_three_options() -> None:
    policy = approval_policy(Payee)
    assert policy is not None
    assert (policy.when, policy.roles_method, policy.confirm) == (
        "is_locked",
        "locked_for",
        "maker",
    )


def test_a_row_the_method_does_not_lock_is_written_at_once(owner: Any) -> None:
    open_row = Payee.objects.create(name="Open", account="1")
    with current_user(owner):
        open_row.account = "2"
        open_row.save()
    open_row.refresh_from_db()
    assert open_row.account == "2"
    assert not PendingChange.objects.exists()


def test_the_maker_confirms_with_their_password_and_every_owner_is_emailed(
    owner: Any, payee: Payee, django_capture_on_commit_callbacks: Any
) -> None:
    other = make_user("second-owner@example.com", "owner")
    make_user("clerk@example.com", "clerk")
    with django_capture_on_commit_callbacks(execute=True):
        pending = held(payee, owner, account="999")
    assert pending.roles == ["owner"]
    # The other owner hears a change waits; the maker is not asked to approve their own.
    assert [message.to for message in mail.outbox] == [[other.email]]
    with pytest.raises(services.ApprovalError) as wrong:
        services.confirm(pending, owner, "not-my-password")
    assert wrong.value.code == "APR008"
    payee.refresh_from_db()
    assert payee.account == "111"
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        services.confirm(pending, owner, "s3cret-pass-123")
    payee.refresh_from_db()
    pending.refresh_from_db()
    assert payee.account == "999"
    assert pending.status == PendingChange.Status.APPROVED
    (message,) = mail.outbox
    assert message.subject.startswith("[Changed]")
    assert sorted(message.to) == sorted([owner.email, other.email])


def test_only_the_maker_confirms_and_others_decide_as_usual(owner: Any, payee: Payee) -> None:
    other = make_user("second-owner@example.com", "owner")
    pending = held(payee, owner, account="999")
    assert services.may_confirm(other, pending)[0] is False
    with pytest.raises(services.ApprovalError) as maker:
        services.decide(pending, owner, "approve")
    assert maker.value.code == "APR002"
    services.decide(pending, other, "approve")
    payee.refresh_from_db()
    assert payee.account == "999"


def test_a_role_outside_the_row_cannot_decide(payee: Payee, owner: Any) -> None:
    checker = make_user("checker@example.com", "finance")
    pending = held(payee, owner, account="999")
    allowed, why = services.may_decide(checker, pending)
    assert not allowed and "owner" in why


def test_the_maker_withdraws(owner: Any, payee: Payee) -> None:
    pending = held(payee, owner, account="999")
    services.withdraw(pending, owner)
    pending.refresh_from_db()
    payee.refresh_from_db()
    assert (pending.status, payee.account) == (PendingChange.Status.REJECTED, "111")


def test_a_model_without_maker_confirmation_refuses_it(maker: Any, checker: Any) -> None:
    from decimal import Decimal

    from tests.testapp.models import Invoice

    invoice = Invoice.objects.create(number="1", amount=Decimal("10"))
    invoice.amount = Decimal("20")
    with current_user(maker), pytest.raises(KarniWriteDeferred) as caught:
        invoice.save()
    assert caught.value.admin_view is None
    pending = PendingChange.objects.get()
    with pytest.raises(services.ApprovalError) as refused:
        services.confirm(pending, maker, "s3cret-pass-123")
    assert refused.value.code == "APR003"


def test_the_admin_save_opens_the_confirmation_page(owner: Any, payee: Payee) -> None:
    client = Client()
    client.force_login(owner)
    response = client.post(
        reverse("admin:testapp_payee_change", args=[payee.pk]),
        {"name": "Bank", "account": "999", "role": "owner"},
    )
    pending = PendingChange.objects.get()
    confirm_url = reverse("admin:karni_approvals_pendingchange_confirm", args=[pending.pk])
    assert response.status_code == 302 and response["Location"] == confirm_url
    page = client.get(confirm_url)
    assert page.status_code == 200
    assert b"Confirm the change" in page.content and b"999" in page.content
    wrong = client.post(confirm_url, {"password": "nope", "confirm": ""})
    assert wrong.status_code == 200 and b"not your password" in wrong.content
    done = client.post(confirm_url, {"password": "s3cret-pass-123", "confirm": ""})
    assert done.status_code == 302
    payee.refresh_from_db()
    assert payee.account == "999"


def test_someone_else_cannot_open_the_confirmation_page(owner: Any, payee: Payee) -> None:
    pending = held(payee, owner, account="999")
    other = make_user("second-owner@example.com", "owner", staff=True)
    client = Client()
    client.force_login(other)
    url = reverse("admin:karni_approvals_pendingchange_confirm", args=[pending.pk])
    assert client.get(url).status_code == 404
