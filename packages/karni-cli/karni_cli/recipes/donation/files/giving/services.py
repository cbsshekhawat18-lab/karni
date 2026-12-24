"""What happens to a gift when its payment moves (giving/listeners.py calls these).

* paid: the gift moves from pending to paid, and the donor gets the receipt.
* a monthly gift's later charge: a new gift beside the first (``renewal_of``), paid,
  with its own receipt.
* failed or canceled: a pending gift moves to failed.
* refunded: a paid (or thanked) gift moves to refunded.

A payment that no gift opened (another part of the project) is left alone, and a
webhook delivered twice changes nothing the second time.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone
from karni_payments.services import RENEWAL_KEY

from giving.models import Donation

#: The model label karni-site writes in a gift's payment metadata.
MODEL = "giving.donation"
COPIED = ("frequency", "program_id", "first_name", "last_name", "email", "anonymous")


def gift_of(payment: Any) -> Donation | None:
    """The gift ``payment`` pays for: by its payment, else by the checkout's
    metadata."""
    found = Donation.objects.filter(payment=payment).first()
    if found is not None:
        return found
    metadata = payment.metadata or {}
    if metadata.get("model") == MODEL and metadata.get("row"):
        found = Donation.objects.filter(pk=metadata["row"]).first()
        if found is not None and found.payment_id is None:
            found.payment = payment
            found.save(update_fields=["payment", "updated_at"])
        return found
    return None


@transaction.atomic
def paid(payment: Any) -> Donation | None:
    """The gift went through: mark it paid (or record the monthly charge), and send
    the receipt."""
    first = (payment.metadata or {}).get(RENEWAL_KEY)
    gift = renewal(payment, str(first)) if first else gift_of(payment)
    if gift is None:
        return None
    if gift.status == "pending":
        gift.transition("status", "paid")
    pk = gift.pk
    transaction.on_commit(lambda: send_receipt_once(pk))
    return gift


def renewal(payment: Any, first_payment: str) -> Donation | None:
    """A later charge of the monthly gift ``first_payment`` opened: a gift of its
    own."""
    found = Donation.objects.filter(payment=payment).first()
    if found is not None:
        return found
    first = Donation.objects.filter(payment_id=first_payment, renewal_of=None).first()
    if first is None:
        return None
    return Donation.objects.create(
        **{name: getattr(first, name) for name in COPIED},
        amount=payment.amount,
        payment=payment,
        renewal_of=first,
        status="pending",
    )


def failed(payment: Any) -> Donation | None:
    """The payment failed or the donor left the checkout: a pending gift failed."""
    gift = gift_of(payment)
    if gift is not None and gift.status == "pending":
        gift.transition("status", "failed")
    return gift


def refunded(payment: Any) -> Donation | None:
    """The whole payment came back: the gift is refunded."""
    gift = gift_of(payment)
    if gift is not None and "refunded" in gift.allowed_transitions("status"):
        gift.transition("status", "refunded")
    return gift


def send_receipt_once(pk: Any) -> bool:
    """Send the gift's receipt unless it went out already. Returns whether it was
    sent now."""
    from giving import messages

    unsent = Donation.objects.filter(pk=pk, receipt_sent_at=None)
    # One claim in one statement: two deliveries of an event never send two receipts.
    # receipt_sent_at is not in the change history (karni.yaml: audit).
    mark = {"receipt_sent_at": timezone.now()}
    claimed = unsent.update(**mark)  # karni: allow(audited-bulk-write): a claim
    if not claimed:
        return False
    gift = Donation.objects.select_related("program").get(pk=pk)
    messages.send_receipt(gift)
    return True
