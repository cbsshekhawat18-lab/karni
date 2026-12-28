"""A member books a slot and pays for it from the app's own screens.

The booking form (pages: Booking form) picks a slot by its title, the
booking's page offers Pay while the booking is pending (x-karni-actions),
Pay answers with the checkout page, and the payment brings the member back
to the booking, confirmed.
"""

from typing import Any
from urllib.parse import urlsplit

import pytest
from django.conf import settings
from karni.testing.api import client_as
from karni.testing.factories import create
from karni.testing.schema import generate_schema
from karni_payments.models import Payment
from karni_payments.providers.test import TestProvider

from bookings.models import Booking, Resource, Slot

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _test_payments(settings: Any) -> None:
    settings.KARNI_PAYMENTS_PROVIDER = "test"
    settings.KARNI_PAYMENTS_TEST_CHECKOUT_PAGE = True  # the page a local run pays on
    TestProvider.reset()


def test_a_slot_is_named_by_its_resource_and_start() -> None:
    booth = create(Resource, name="Podcast Booth")
    slot = create(Slot, title="", resource=booth, capacity=2)
    named = create(Slot, title="Open evening", resource=booth, capacity=2)
    assert slot.title.startswith("Podcast Booth, ")
    booth.name = "Booth One"
    booth.save()
    slot.refresh_from_db()
    named.refresh_from_db()
    assert slot.title.startswith("Booth One, ")
    assert named.title == "Open evening"  # a title staff wrote stays


def test_the_screens_offer_the_form_and_the_actions() -> None:
    pages = settings.BASE_DIR / "frontend" / "src" / "pages" / "karni"
    if pages.is_dir():  # karni build writes them (pages: Booking form)
        assert (pages / "booking-form.tsx").is_file()
    schema = generate_schema()
    assert "post" in schema["paths"]["/api/bookings/"]  # the booking form posts here
    actions = schema["paths"]["/api/bookings/"]["get"]["x-karni-actions"]
    assert actions["pay"]["from"] == ["pending"]
    assert actions["pay"]["by"] == {"owned": "member"}
    assert "title" in schema["components"]["schemas"]["BookingsSlot"]["properties"]


def test_a_member_books_pays_and_comes_back_to_the_confirmed_booking() -> None:
    member = client_as("customer")
    slot = create(Slot, title="", capacity=3)
    booked = member.post("/api/bookings/", {"slot": str(slot.pk)}, format="json")
    assert booked.status_code == 201, booked.content
    assert booked.json()["member"] == str(member.user.pk)  # left blank: the member
    paid = member.post(f"/api/bookings/{booked.json()['id']}/pay/")
    assert paid.status_code == 200, paid.content
    page = urlsplit(paid.json()["url"]).path  # the checkout page the Pay button opens
    assert member.get(page).status_code == 200
    back = member.post(page, {"outcome": "pay"})
    assert back.status_code == 302
    booking = f"{settings.KARNI_FRONTEND_URL}/bookings/bookings/{booked.json()['id']}"
    assert back["Location"] == f"{booking}?paid=1"  # the member's booking, in the app
    assert Booking.objects.get(pk=booked.json()["id"]).status == "confirmed"
    payment = Payment.objects.get(pk=paid.json()["payment"])
    assert payment.status == Payment.Status.SUCCEEDED
