"""Giving: the gift page, the payment, the receipt with the EIN, and the inbox."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from django.core import mail
from django.test import Client
from karni import preferences
from karni_payments.models import Payment, WebhookEvent
from karni_payments.tasks import process_webhook_event
from karni_payments.test_checkout import settle
from rest_framework.test import APIClient

from giving.models import Donation, Program
from giving.tests.conftest import EIN, FakeStripe, stripe_signature

pytestmark = pytest.mark.django_db

PAGE = "/give/"
FORM = "/forms/donation/gift/"


def gift(**changes: Any) -> dict[str, Any]:
    return {
        "frequency": "once",
        "amount": "50",
        "first_name": "Rowan",
        "last_name": "Ashby",
        "email": "rowan@example.org",
        "karni-next": PAGE,
        **changes,
    }


def give(client: Client, **changes: Any) -> tuple[Any, Donation]:
    response = client.post(FORM, gift(**changes))
    assert response.status_code == 303, response.content
    return response, Donation.objects.get(email=gift(**changes)["email"])


# the page --------------------------------------------------------------------------


def test_the_gift_page_offers_the_planner_with_the_active_programs(
    client: Client, programs: list[Program]
) -> None:
    html = client.get(PAGE).content.decode()
    assert '<form id="giftform"' in html and f'action="{FORM}"' in html
    assert (
        'data-karni-frequency="monthly"' in html and 'data-karni-amount="100"' in html
    )
    assert "Reading club" in html and "Warm meals" in html
    assert "Old appeal" not in html  # an inactive program is not offered


def test_without_a_payment_key_the_page_says_coming_soon_and_links_the_other_ways(
    client: Client, settings: Any
) -> None:
    settings.KARNI_PAYMENTS_PROVIDER = "stripe"
    settings.STRIPE_SECRET_KEY = ""
    settings.STRIPE_WEBHOOK_SECRET = ""
    html = client.get(PAGE).content.decode()
    assert "Online giving is coming soon." in html
    assert 'href="/give/other-ways/"' in html
    assert (
        '<form id="giftform"' not in html
        and "<button" not in html.split("giving-card")[1]
    )
    assert client.get("/give/other-ways/").status_code == 200
    refused = client.post(FORM, gift())
    assert refused.status_code == 403 and not Donation.objects.exists()


def test_the_tax_box_shows_the_ein_from_the_giving_settings(client: Client) -> None:
    with preferences.override(
        details={"legal_name": "Example Community Trust"}, giving={"ein": EIN}
    ):
        html = client.get(PAGE).content.decode()
    assert f"Example Community Trust EIN: {EIN}" in html


def test_the_ein_is_typed_and_checked() -> None:
    from karni.preferences import PreferenceRefused

    with pytest.raises(PreferenceRefused):
        preferences.save_section("giving", {"ein": "001234567"})
    saved: Any = preferences.save_section("giving", {"ein": EIN})
    assert saved.ein == EIN


# a gift with the test provider -------------------------------------------------


def test_a_gift_is_paid_by_the_webhook_and_the_receipt_names_the_ein(
    client: Client, programs: list[Program], django_capture_on_commit_callbacks: Any
) -> None:
    response, donation = give(client, program=str(programs[1].pk), amount="75")
    payment = donation.payment
    assert payment is not None and response["Location"].endswith(
        f"/payments/test-checkout/{payment.checkout_session_id}/"
    )
    assert donation.status == "pending" and payment.amount == Decimal("75.00")
    assert (
        payment.metadata["description"] == "Donation: Warm meals"
        and payment.interval == ""
    )
    # Coming back to the page is not a payment: only the webhook is.
    assert (
        "Thank you for your gift"
        in client.get(f"{PAGE}?sent=donation").content.decode()
    )
    assert Donation.objects.get(pk=donation.pk).status == "pending" and not mail.outbox
    named = {"legal_name": "Example Community Trust"}
    with (
        preferences.override(details=named, giving={"ein": EIN}),
        django_capture_on_commit_callbacks(execute=True),
    ):
        settle(payment, "pay")
    donation.refresh_from_db()
    assert donation.status == "paid" and donation.receipt_sent_at is not None
    [receipt] = mail.outbox
    assert receipt.to == ["rowan@example.org"]
    assert receipt.subject == "Thank you for your gift to Example Community Trust"
    assert f"EIN: {EIN}" in receipt.body and "Amount: $75.00" in receipt.body
    assert (
        "Supporting: Warm meals" in receipt.body
        and "Frequency: One-time" in receipt.body
    )
    html = receipt.alternatives[0][0]
    assert f"EIN: {EIN}" in html and "<strong>$75.00</strong>" in html
    # The same event again sends nothing more.
    with django_capture_on_commit_callbacks(execute=True):
        settle(Payment.objects.get(pk=payment.pk), "pay")
    assert len(mail.outbox) == 1


def test_a_declined_payment_fails_the_gift_and_sends_no_receipt(
    client: Client, django_capture_on_commit_callbacks: Any
) -> None:
    _response, donation = give(client)
    with django_capture_on_commit_callbacks(execute=True):
        settle(donation.payment, "decline")
    donation.refresh_from_db()
    assert donation.status == "failed" and not mail.outbox


def test_a_visitor_never_sets_the_staff_only_fields(programs: list[Program]) -> None:
    api = APIClient()
    created = api.post(
        "/api/donations/",
        {**gift(), "status": "paid", "notes": "set by a visitor"},
        format="json",
    )
    assert created.status_code == 201, created.content
    row = Donation.objects.get()
    assert row.status == "pending" and row.notes == ""
    assert "status" not in created.json() and "notes" not in created.json()
    refused = api.post(
        "/api/donations/",
        {**gift(email="b@example.org"), "program": str(programs[2].pk)},
    )
    assert refused.status_code == 400 and "program" in refused.json().get(
        "errors", refused.json()
    )


# Stripe -----------------------------------------------------------------------------


def stripe_event(
    client: Client, event: dict[str, Any], signature: str | None = None
) -> Any:
    body = json.dumps(event).encode()
    return client.post(
        "/payments/webhook/stripe/",
        body,
        content_type="application/json",
        HTTP_STRIPE_SIGNATURE=signature
        if signature is not None
        else stripe_signature(body),
    )


def process(event_id: str, capture: Any) -> None:
    stored = WebhookEvent.objects.get(event_id=event_id)
    with capture(execute=True):
        process_webhook_event(str(stored.pk))


def test_a_monthly_gift_opens_a_stripe_subscription_and_each_charge_has_a_receipt(
    client: Client,
    fake_stripe: FakeStripe,
    programs: list[Program],
    django_capture_on_commit_callbacks: Any,
) -> None:
    response, first = give(
        client, frequency="monthly", amount="25", program=str(programs[0].pk)
    )
    assert response["Location"] == "https://pay.example/cs_test_1"
    [session] = fake_stripe.sessions
    assert session["mode"] == "subscription"
    price = session["line_items"][0]["price_data"]
    assert price["recurring"] == {"interval": "month"} and price["unit_amount"] == 2500
    assert price["product_data"]["name"] == "Donation: Reading club"
    assert session["success_url"] == "https://give.example.org/give/?sent=donation"
    assert session["cancel_url"] == "https://give.example.org/give/"

    # A delivery signed with another secret is refused and stores nothing.
    forged = stripe_event(
        client,
        {
            "id": "evt_forged",
            "type": "checkout.session.completed",
            "data": {"object": {}},
        },
        signature=stripe_signature(b"{}", "whsec_someone_else"),
    )
    assert forged.status_code == 400 and not WebhookEvent.objects.exists()

    completed = {
        "id": "evt_completed",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_1",
                "payment_intent": None,
                "subscription": "sub_1",
            }
        },
    }
    assert stripe_event(client, completed).status_code == 200
    process("evt_completed", django_capture_on_commit_callbacks)
    first.refresh_from_db()
    assert first.status == "paid" and first.payment.subscription_id == "sub_1"
    assert (
        len(mail.outbox) == 1 and "Your gift repeats every month" in mail.outbox[0].body
    )

    renewed = {
        "id": "evt_invoice",
        "type": "invoice.paid",
        "data": {
            "object": {
                "id": "in_2",
                "subscription": "sub_1",
                "billing_reason": "subscription_cycle",
                "payment_intent": "pi_2",
                "amount_paid": 2500,
                "currency": "usd",
            }
        },
    }
    assert stripe_event(client, renewed).status_code == 200
    process("evt_invoice", django_capture_on_commit_callbacks)
    later = Donation.objects.get(renewal_of=first)
    assert later.status == "paid" and later.amount == Decimal("25.00")
    assert later.program == programs[0] and later.payment.provider_payment_id == "pi_2"
    assert len(mail.outbox) == 2
    assert mail.outbox[1].subject.startswith("Your monthly gift receipt")


# the inbox --------------------------------------------------------------------------


def test_staff_read_the_gifts_in_the_admin_inbox(
    client: Client, django_user_model: Any, programs: list[Program]
) -> None:
    give(client)
    give(client, email="imani@example.org", first_name="Imani")
    staff = django_user_model.objects.create_superuser(
        "admin@example.org", "pass-for-tests"
    )
    client.force_login(staff)
    admin = "/" + settings.KARNI_ADMIN_PATH.strip("/") + "/giving/donation/"
    page = client.get(admin)
    assert page.status_code == 200
    html = page.content.decode()
    assert "Imani" in html and "Rowan" in html
    assert (
        client.get(f"{admin}?status__exact=paid").content.decode().count("Imani") == 0
    )
