"""Repeating payments, what a checkout is for, a provider's readiness, and the site's origin.

A payment with an ``interval`` opens a subscription (Stripe: ``subscription``
mode with a recurring price). Each later charge is a new payment that names
the first one. The Stripe SDK is a fake (no network): the tests read the
arguments Karni hands it.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from django.dispatch import receiver
from django.test import RequestFactory, override_settings
from rest_framework.exceptions import ValidationError

from karni_payments import services
from karni_payments.events import payment_status_changed
from karni_payments.models import Payment, WebhookEvent
from karni_payments.providers.base import ParsedEventStatus, RecurringNotSupportedError
from karni_payments.providers.razorpay import RazorpayProvider
from karni_payments.providers.stripe import StripeProvider
from karni_payments.providers.test import TestProvider
from karni_payments.tasks import process_webhook_event
from tests.conftest import CANCEL_URL, SUCCESS_URL

pytestmark = pytest.mark.django_db

#: Invented keys: the fake SDK below never sends them anywhere.
KEYS = {"STRIPE_SECRET_KEY": "sk_test_invented", "STRIPE_WEBHOOK_SECRET": "whsec_invented"}


@pytest.fixture
def stripe_calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """A fake ``stripe`` module that records each Checkout Session it is asked for."""
    calls: list[dict[str, Any]] = []

    def create(**kwargs: Any) -> dict[str, str]:
        calls.append(kwargs)
        return {"id": f"cs_{len(calls)}", "url": f"https://stripe.test/cs_{len(calls)}"}

    module = ModuleType("stripe")
    module.checkout = SimpleNamespace(Session=SimpleNamespace(create=create))  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "stripe", module)
    return calls


@pytest.fixture
def moves() -> Any:
    """Every ``payment_status_changed`` sent while the test runs: (payment, source, target)."""
    seen: list[tuple[Payment, str, str]] = []

    @receiver(payment_status_changed, dispatch_uid="test_recurring.moves")
    def record(sender: Any, payment: Payment, source: str, target: str, **kwargs: Any) -> None:
        seen.append((payment, source, target))

    yield seen
    payment_status_changed.disconnect(dispatch_uid="test_recurring.moves")


def _checkout(user: Any = None, **kwargs: Any) -> tuple[Payment, Any]:
    return services.create_checkout(
        user, amount=Decimal("25.00"), success_url=SUCCESS_URL, cancel_url=CANCEL_URL, **kwargs
    )


# opening a checkout -----------------------------------------------------------------


def test_a_monthly_checkout_is_a_stripe_subscription_with_a_recurring_price(
    stripe_calls: list[dict[str, Any]],
) -> None:
    with override_settings(KARNI_PAYMENTS_PROVIDER="stripe", **KEYS):
        payment, session = _checkout(interval="month", description="Monthly gift: Reading club")
    [call] = stripe_calls
    assert call["mode"] == "subscription"
    [line] = call["line_items"]
    assert line["price_data"]["recurring"] == {"interval": "month"}
    assert line["price_data"]["unit_amount"] == 2500
    assert line["price_data"]["product_data"] == {"name": "Monthly gift: Reading club"}
    assert call["subscription_data"] == {"metadata": {"karni_payment_id": str(payment.pk)}}
    assert payment.interval == "month" and payment.checkout_session_id == session.id == "cs_1"
    assert payment.metadata["description"] == "Monthly gift: Reading club"


def test_a_one_time_checkout_stays_in_payment_mode_and_names_what_is_paid(
    stripe_calls: list[dict[str, Any]],
) -> None:
    with override_settings(KARNI_PAYMENTS_PROVIDER="stripe", **KEYS):
        payment, _session = _checkout(description="Gift: where it is needed most")
        _checkout()
    first, second = stripe_calls
    assert first["mode"] == "payment" and "subscription_data" not in first
    assert "recurring" not in first["line_items"][0]["price_data"]
    assert first["line_items"][0]["price_data"]["product_data"]["name"] == (
        "Gift: where it is needed most"
    )
    assert second["line_items"][0]["price_data"]["product_data"]["name"].startswith("Payment ")
    assert payment.interval == ""


def test_a_provider_that_cannot_charge_again_refuses_an_interval_before_any_row() -> None:
    with (
        override_settings(KARNI_PAYMENTS_PROVIDER="razorpay"),
        pytest.raises(RecurringNotSupportedError, match="razorpay provider cannot charge") as info,
    ):
        _checkout(interval="month")
    assert info.value.code == "PAY010"
    assert not Payment.objects.exists()


def test_an_unknown_interval_is_refused() -> None:
    with pytest.raises(ValidationError) as info:
        _checkout(interval="fortnight")
    assert "interval" in info.value.detail
    assert not Payment.objects.exists()


# readiness --------------------------------------------------------------------------


def test_stripe_is_ready_only_with_both_keys_and_its_sdk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "stripe", ModuleType("stripe"))
    with override_settings(STRIPE_SECRET_KEY="", STRIPE_WEBHOOK_SECRET=""):
        assert StripeProvider().ready() is False
    with override_settings(STRIPE_SECRET_KEY="sk_test_invented", STRIPE_WEBHOOK_SECRET=""):
        assert StripeProvider().ready() is False
    with override_settings(**KEYS):
        assert StripeProvider().ready() is True
        # Keys without the SDK (no karni-payments[stripe]): a checkout would fail.
        monkeypatch.setitem(sys.modules, "stripe", None)
        assert StripeProvider().ready() is False


def test_razorpay_is_ready_only_with_its_three_keys_and_its_sdk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "razorpay", ModuleType("razorpay"))
    keys = {"RAZORPAY_KEY_ID": "k", "RAZORPAY_KEY_SECRET": "s", "RAZORPAY_WEBHOOK_SECRET": ""}
    with override_settings(**keys):
        assert RazorpayProvider().ready() is False
    with override_settings(**{**keys, "RAZORPAY_WEBHOOK_SECRET": "w"}):
        assert RazorpayProvider().ready() is True
        monkeypatch.setitem(sys.modules, "razorpay", None)
        assert RazorpayProvider().ready() is False


def test_the_test_provider_is_ready_while_its_checkout_page_is_served() -> None:
    with override_settings(KARNI_PAYMENTS_TEST_CHECKOUT_PAGE=False):
        assert TestProvider().ready() is False
    with override_settings(KARNI_PAYMENTS_TEST_CHECKOUT_PAGE=True):
        assert TestProvider().ready() is True


# where the customer comes back to ---------------------------------------------------


def test_the_public_sites_address_is_an_allowed_redirect() -> None:
    site = "https://www.example.org/give/?sent=donation"
    with override_settings(KARNI_SITE_URL="https://www.example.org"):
        payment, _session = services.create_checkout(
            None, amount=Decimal("10"), success_url=site, cancel_url=site
        )
    assert payment.status == Payment.Status.PENDING
    with pytest.raises(ValidationError):
        services.create_checkout(None, amount=Decimal("10"), success_url=site, cancel_url=site)


def test_the_page_that_opens_the_checkout_is_an_allowed_redirect() -> None:
    from karni.middleware import _current_request

    request = RequestFactory().get("/give/", HTTP_HOST="charity.example.org")
    back = "http://charity.example.org/give/"
    token = _current_request.set(request)
    try:
        with override_settings(ALLOWED_HOSTS=["charity.example.org"]):
            payment, _session = services.create_checkout(
                None, amount=Decimal("10"), success_url=back, cancel_url=back
            )
            with pytest.raises(ValidationError):
                services.create_checkout(
                    None,
                    amount=Decimal("10"),
                    success_url="https://elsewhere.example.net/",
                    cancel_url=back,
                )
    finally:
        _current_request.reset(token)
    assert payment.pk


# the webhooks of a subscription -----------------------------------------------------


def _stripe_invoice(reason: str, **extra: Any) -> dict[str, Any]:
    invoice = {
        "id": "in_2",
        "billing_reason": reason,
        "subscription": "sub_1",
        "payment_intent": "pi_2",
        "amount_paid": 2500,
        "currency": "usd",
        **extra,
    }
    return {"id": "evt_2", "type": "invoice.paid", "data": {"object": invoice}}


def test_stripe_maps_a_later_charge_of_a_subscription_to_a_renewal() -> None:
    parsed = StripeProvider().map_event(
        "evt_2", "invoice.paid", _stripe_invoice("subscription_cycle")
    )
    assert parsed.renewal is True and parsed.status is ParsedEventStatus.SUCCEEDED
    assert parsed.subscription_id == "sub_1" and parsed.provider_payment_id == "pi_2"
    assert parsed.amount == Decimal("25.00")


def test_stripe_reads_the_subscription_where_newer_api_versions_keep_it() -> None:
    payload = _stripe_invoice(
        "subscription_cycle",
        subscription=None,
        payment_intent=None,
        parent={"subscription_details": {"subscription": "sub_9"}},
    )
    parsed = StripeProvider().map_event("evt_2", "invoice.paid", payload)
    assert parsed.renewal is True and parsed.subscription_id == "sub_9"
    assert parsed.provider_payment_id == "in_2"  # the invoice, when it names no PaymentIntent


def test_the_first_invoice_of_a_subscription_changes_nothing() -> None:
    parsed = StripeProvider().map_event(
        "evt_2", "invoice.paid", _stripe_invoice("subscription_create")
    )
    assert parsed.status is None and parsed.renewal is False


def test_a_completed_subscription_session_names_its_subscription() -> None:
    payload = {
        "id": "evt_1",
        "type": "checkout.session.completed",
        "data": {"object": {"id": "cs_1", "payment_intent": None, "subscription": "sub_1"}},
    }
    parsed = StripeProvider().map_event("evt_1", "checkout.session.completed", payload)
    assert parsed.subscription_id == "sub_1" and parsed.checkout_session_id == "cs_1"


def _webhook(event: dict[str, Any]) -> WebhookEvent:
    """Store and process a signed test event, as the webhook view and its task do."""
    body, headers = TestProvider.build_webhook(event)
    parsed = TestProvider().parse_webhook(body, headers)
    stored = WebhookEvent.objects.create(
        provider="test", event_id=parsed.event_id, event_type="", payload=parsed.raw
    )
    process_webhook_event(str(stored.pk))
    stored.refresh_from_db()
    return stored


def test_a_renewal_is_a_new_succeeded_payment_that_names_the_first(
    moves: list[tuple[Payment, str, str]], user: Any
) -> None:
    first, session = _checkout(user, interval="month", metadata={"gift": "g-1"})
    first.metadata = {**first.metadata, "url": "https://checkout.test/x"}
    first.save()
    _webhook(
        {
            "id": "evt_paid",
            "status": "succeeded",
            "checkout_session_id": session.id,
            "subscription_id": "test_sub_1",
        }
    )
    first.refresh_from_db()
    assert first.status == Payment.Status.SUCCEEDED and first.subscription_id == "test_sub_1"

    event = TestProvider.renewal("test_sub_1", "25.00", event_id="evt_r1", payment_id="test_pi_2")
    assert _webhook(event).processed_at is not None
    renewal = Payment.objects.exclude(pk=first.pk).get()
    assert renewal.status == Payment.Status.SUCCEEDED
    assert renewal.amount == Decimal("25.00") and renewal.interval == "month"
    assert renewal.user == user and renewal.subscription_id == "test_sub_1"
    assert renewal.metadata == {"gift": "g-1", "renewal_of": str(first.pk)}
    assert (renewal, "pending", "succeeded") in [(p, s, t) for p, s, t in moves]

    # The same charge delivered again under another event id records nothing new.
    again = TestProvider.renewal("test_sub_1", "25.00", event_id="evt_r2", payment_id="test_pi_2")
    assert "recorded already" in _webhook(again).error
    assert Payment.objects.count() == 2


def test_a_renewal_of_a_subscription_nobody_opened_is_retried() -> None:
    event = TestProvider.renewal("test_sub_x", "5", event_id="evt_r", payment_id="test_pi_x")
    with pytest.raises(services.UnmatchedWebhookEventError, match="test_sub_x"):
        _webhook(event)
    assert not Payment.objects.exists()
    assert WebhookEvent.objects.get(event_id="evt_r").processed_at is None


def test_the_test_checkout_page_opens_a_subscription_for_a_repeating_payment(
    client: Any,
) -> None:
    with override_settings(KARNI_PAYMENTS_TEST_CHECKOUT_PAGE=True):
        payment, session = _checkout(interval="month")
        response = client.post(f"/payments/test-checkout/{session.id}/", {"outcome": "pay"})
    assert response.status_code == 200  # opened outside a request: no page to go back to
    payment.refresh_from_db()
    assert payment.status == Payment.Status.SUCCEEDED
    assert payment.subscription_id.startswith("test_sub_")
