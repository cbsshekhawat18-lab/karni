"""Restore this version: the History tab puts a row back as it was after one change."""

from __future__ import annotations

import decimal
from typing import Any

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.test import Client
from django.urls import reverse

from karni.audit.models import ChangeLog
from karni.audit.versions import changes_to_restore, restore, values_after
from karni.middleware import current_user
from tests.testapp.models import Price

pytestmark = pytest.mark.django_db


def _root() -> Any:
    return get_user_model().objects.create_superuser(
        email="root@example.com", password="a-strong-password-123"
    )


def _three_versions(user: Any) -> tuple[Price, list[ChangeLog]]:
    with current_user(user):
        price = Price.objects.create(amount=decimal.Decimal("10.00"), currency="EUR", note="a")
        price.amount, price.currency = decimal.Decimal("12.00"), "USD"
        price.save()
        price.amount, price.note = decimal.Decimal("15.00"), "b"
        price.save()
    entries = list(ChangeLog.objects.for_object(price).order_by("timestamp", "id"))
    assert [entry.action for entry in entries] == ["create", "update", "update"]
    return price, entries


def test_values_after_each_entry_rebuild_the_row() -> None:
    price, (created, second, third) = _three_versions(_root())
    assert values_after(price, created)["amount"] == "10.00"
    assert values_after(price, created)["currency"] == "EUR"
    assert values_after(price, second)["amount"] == "12.00"
    assert values_after(price, second)["currency"] == "USD"
    assert values_after(price, third)["amount"] == "15.00"
    assert "note" not in values_after(price, created)  # redacted in the history


def test_restore_puts_the_row_back_and_is_recorded() -> None:
    root = _root()
    price, (created, _second, _third) = _three_versions(root)
    assert changes_to_restore(price, created) == {
        "amount": (decimal.Decimal("15.00"), decimal.Decimal("10.00")),
        "currency": ("USD", "EUR"),
    }
    with current_user(root):
        changed = restore(price, created)
    assert sorted(changed) == ["amount", "currency"]
    price.refresh_from_db()
    assert price.amount == decimal.Decimal("10.00") and price.currency == "EUR"
    assert price.note == "b"  # redacted: the history cannot bring it back
    newest = ChangeLog.objects.for_object(price).first()
    assert newest is not None and newest.diff["amount"] == ["15.00", "10.00"]


def test_the_history_tab_offers_restore_and_asks_first() -> None:
    if Price not in admin.site._registry:
        pytest.skip("Price is not registered on the default admin site")
    root = _root()
    price, (created, _second, third) = _three_versions(root)
    client = Client()
    client.force_login(root)
    history = client.get(reverse("admin:testapp_price_history", args=[price.pk]))
    body = history.content.decode()
    url = reverse("admin:testapp_price_restore_version", args=[price.pk, created.pk])
    assert url in body
    assert reverse("admin:testapp_price_restore_version", args=[price.pk, third.pk]) not in body

    ask = client.get(url)
    assert ask.status_code == 200
    page = ask.content.decode()
    assert "Restore this version" in page and "15.00" in page and "10.00" in page

    done = client.post(url)
    assert done.status_code == 302
    assert done["Location"] == reverse("admin:testapp_price_change", args=[price.pk])
    price.refresh_from_db()
    assert price.amount == decimal.Decimal("10.00")


def test_a_user_without_change_permission_cannot_restore() -> None:
    if Price not in admin.site._registry:
        pytest.skip("Price is not registered on the default admin site")
    root = _root()
    price, (created, _second, _third) = _three_versions(root)
    viewer = get_user_model().objects.create_user(
        email="viewer@example.com", password="a-strong-password-123", is_staff=True
    )
    viewer.user_permissions.add(
        Permission.objects.get(
            content_type=ContentType.objects.get_for_model(Price), codename="view_price"
        )
    )
    client = Client()
    client.force_login(viewer)
    url = reverse("admin:testapp_price_restore_version", args=[price.pk, created.pk])
    assert (
        url
        not in client.get(reverse("admin:testapp_price_history", args=[price.pk])).content.decode()
    )
    assert client.post(url).status_code in (403, 404)  # not theirs to change, or not theirs to see
    price.refresh_from_db()
    assert price.amount == decimal.Decimal("15.00")
