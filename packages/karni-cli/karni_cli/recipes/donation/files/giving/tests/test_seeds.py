"""The demo data karni seed writes: gifts in every state, the same on every run."""

import datetime as dt
from typing import Any

import pytest
from django.core import mail
from karni.seeding import seed, seeders

from giving.models import Donation, Program

pytestmark = pytest.mark.django_db

NOW = dt.datetime(2026, 10, 1, tzinfo=dt.UTC)


def snapshot() -> list[tuple[str, ...]]:
    names = [
        "frequency",
        "amount",
        "first_name",
        "last_name",
        "email",
        "anonymous",
        "status",
    ]
    return sorted(tuple(map(str, row)) for row in Donation.objects.values_list(*names))


def test_the_same_seed_gives_the_same_gifts_and_the_yaml_counts(settings: Any) -> None:
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    seed(seed=7, now=NOW, reset=True)
    first = snapshot()
    for model in (Program, Donation):
        assert model.objects.count() == seeders()[model].row_count(10), model
    seed(seed=7, now=NOW, reset=True)
    assert snapshot() == first
    assert not mail.outbox  # no receipt goes out while the demo is made


def test_every_state_is_there_and_a_gift_that_went_through_has_its_payment() -> None:
    seed(seed=3, now=NOW, reset=True)
    states = set(Donation.objects.values_list("status", flat=True))
    assert {"pending", "paid", "thanked", "failed", "refunded"} <= states
    for gift in Donation.objects.exclude(status="pending").select_related("payment"):
        assert gift.payment is not None and gift.payment.amount == gift.amount
    for gift in Donation.objects.filter(status="pending"):
        assert gift.payment is None
    renewals = Donation.objects.exclude(renewal_of=None).select_related("renewal_of")
    assert renewals.exists()
    for gift in renewals:
        assert (
            gift.renewal_of.frequency == "monthly"
            and gift.email == gift.renewal_of.email
        )
