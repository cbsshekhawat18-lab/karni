"""What the giving tests share: the payment settings, programs, and a stand-in for
the Stripe SDK.

No test reaches a payment provider. The Stripe tests put :class:`FakeStripe` in place of
the ``stripe`` package: it records each Checkout Session it is asked for and checks a
webhook's ``Stripe-Signature`` the way Stripe documents it (an HMAC-SHA256 of
``"<timestamp>.<body>"`` with the endpoint's signing secret). The keys are invented.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sys
import time
import types
from collections.abc import Iterator
from typing import Any

import pytest
from karni_payments.providers.test import TestProvider

from giving.models import Program

#: Invented keys: the format of Stripe's test keys, no account behind them.
SECRET_KEY = "sk_test_invented_for_the_tests"
SIGNING_SECRET = "whsec_invented_for_the_tests"
#: An invented EIN (no EIN starts with 00).
EIN = "00-1234567"


@pytest.fixture(autouse=True)
def _giving_settings(settings: Any) -> Iterator[None]:
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.KARNI_SITE_URL = "https://give.example.org"
    settings.KARNI_PAYMENTS_PROVIDER = "test"
    settings.KARNI_PAYMENTS_TEST_CHECKOUT_PAGE = True
    TestProvider.reset()
    yield
    TestProvider.reset()


@pytest.fixture
def programs(db: None) -> list[Program]:
    return [
        Program.objects.create(name="Reading club", active=True, position=1),
        Program.objects.create(name="Warm meals", active=True, position=2),
        Program.objects.create(name="Old appeal", active=False, position=3),
    ]


class FakeStripe(types.ModuleType):
    """The part of the ``stripe`` package karni-payments calls, without a network."""

    def __init__(self) -> None:
        super().__init__("stripe")
        self.sessions: list[dict[str, Any]] = []
        fake = self

        class Session:
            @staticmethod
            def create(**kwargs: Any) -> dict[str, Any]:
                number = len(fake.sessions) + 1
                fake.sessions.append(kwargs)
                return {
                    "id": f"cs_test_{number}",
                    "url": f"https://pay.example/cs_test_{number}",
                }

        class Webhook:
            @staticmethod
            def construct_event(
                body: bytes, header: str, secret: str
            ) -> dict[str, Any]:
                parts = dict(
                    item.split("=", 1) for item in header.split(",") if "=" in item
                )
                signed = f"{parts.get('t', '')}.".encode() + body
                expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
                if not hmac.compare_digest(expected, parts.get("v1", "")):
                    raise ValueError(
                        "No signatures found matching the expected signature."
                    )
                return dict(json.loads(body))

        self.checkout = types.SimpleNamespace(Session=Session)
        self.Webhook = Webhook


def stripe_signature(body: bytes, secret: str = SIGNING_SECRET) -> str:
    """The ``Stripe-Signature`` header Stripe sends with ``body``."""
    stamp = str(int(time.time()))
    digest = hmac.new(
        secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256
    ).hexdigest()
    return f"t={stamp},v1={digest}"


@pytest.fixture
def fake_stripe(settings: Any, monkeypatch: pytest.MonkeyPatch) -> FakeStripe:
    """Stripe as the provider, with invented keys and the stand-in SDK."""
    fake = FakeStripe()
    monkeypatch.setitem(sys.modules, "stripe", fake)
    settings.KARNI_PAYMENTS_PROVIDER = "stripe"
    settings.STRIPE_SECRET_KEY = SECRET_KEY
    settings.STRIPE_WEBHOOK_SECRET = SIGNING_SECRET
    return fake
