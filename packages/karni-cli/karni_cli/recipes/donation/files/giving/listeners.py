"""giving's reactions: a gift follows its payment (giving/services.py).

Karni imports this module at startup (``karni.events`` autodiscovery). The payment's
status comes from the provider's signed webhook, never from the page the donor comes
back to, so a gift is paid only once the provider says so.
"""

from __future__ import annotations

from typing import Any

from django.dispatch import receiver
from karni_payments.events import payment_status_changed

from giving import messages, services  # noqa: F401 - messages declares the receipt


@receiver(payment_status_changed)
def follow_the_payment(
    sender: Any, payment: Any, source: str, target: str, **kwargs: Any
) -> None:
    if target == "succeeded":
        services.paid(payment)
    elif target in ("failed", "canceled"):
        services.failed(payment)
    elif target == "refunded":
        services.refunded(payment)
