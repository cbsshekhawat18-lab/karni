"""The email giving sends: the donor's receipt (``giving.receipt``, karni.mail).

The receipt names the organization (Settings, Details: the legal name, else the name),
its EIN (Settings, Giving: typed and checked, else the details' tax number), the gift's
amount, date, program and frequency, and the line every receipt ends with. Staff
rewrite it on the Settings page (Emails) with the merge fields declared here. The files
under giving/templates/giving/email/ are where an edit starts from.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils import timezone
from karni import preferences
from karni.mail import register_kind, send_templated

from giving.models import Donation

#: What a receipt may show, as plain values.
FIELDS = {
    "donor.first_name": "The donor's first name",
    "donor.last_name": "The donor's last name",
    "gift.amount": "The amount, with its currency ($50.00)",
    "gift.date": "The day the gift was paid",
    "gift.program": "What it supports",
    "gift.frequency": "One-time or Monthly",
    "gift.monthly": "Whether it repeats every month",
    "gift.renewal": "Whether it is a later charge of a monthly gift",
    "gift.number": "The receipt's number",
    "organization.name": "The organization's legal name (else its name)",
    "organization.tax_label": "EIN, or Tax number outside the US",
    "organization.tax_number": "The EIN (Settings, Giving)",
    "organization.email": "Where donors write to",
    "receipt_note": "The receipt's closing line (Settings, Giving)",
}

#: What the editor's preview shows before the first gift.
SAMPLES: dict[str, Any] = {
    "donor": {"first_name": "Rowan", "last_name": "Ashby"},
    "gift": {
        "amount": "$50.00",
        "date": "1 October 2026",
        "program": "Where needed most",
        "frequency": "Monthly",
        "monthly": True,
        "renewal": False,
        "number": "G-1A2B3C4D",
    },
    "organization": {
        "name": "Example Community Trust",
        "tax_label": "EIN",
        "tax_number": "00-0000000",
        "email": "giving@example.org",
    },
    "receipt_note": "No goods or services were provided in exchange for this gift.",
}

#: How the receipt names each frequency (the gift page relabels them the same way).
FREQUENCIES = {"once": "One-time", "monthly": "Monthly"}
SYMBOLS = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "INR": "₹",
    "CAD": "CA$",
    "AUD": "A$",
}


def _latest() -> dict[str, Any] | None:
    found = (
        Donation.objects.filter(status__in=("paid", "thanked"))
        .order_by("-created_at")
        .first()
    )
    return receipt_context(found) if found is not None else None


register_kind(
    "giving.receipt",
    title="Gift receipt",
    template="giving/email/receipt",
    audience="the donor",
    describe="Sent when a gift is paid, and for each charge of a monthly gift.",
    fields=FIELDS,
    sample=_latest,
    samples=SAMPLES,
)


def amount_text(donation: Donation) -> str:
    """``$50.00``: the amount with the currency's symbol, or its code after it."""
    currency = str(getattr(Donation._meta.get_field("amount"), "currency", "") or "USD")
    symbol = SYMBOLS.get(currency)
    value = Decimal(donation.amount)
    return f"{symbol}{value:,.2f}" if symbol else f"{value:,.2f} {currency}"


def receipt_context(donation: Donation) -> dict[str, Any]:
    """What the receipt renders with: plain values, so an edited receipt reads them
    too."""
    details = preferences.details()
    giving = preferences.get("giving")
    ein = str(getattr(giving, "ein", "") or "")
    paid = (
        timezone.localtime(donation.updated_at)
        if donation.updated_at
        else timezone.now()
    )
    return {
        "donor": {"first_name": donation.first_name, "last_name": donation.last_name},
        "gift": {
            "amount": amount_text(donation),
            "date": f"{paid.day} {paid:%B %Y}",
            "program": donation.program.name
            if donation.program
            else "Where needed most",
            "frequency": FREQUENCIES.get(
                donation.frequency, donation.get_frequency_display()
            ),
            "monthly": donation.frequency == "monthly",
            "renewal": donation.is_renewal,
            "number": f"G-{str(donation.pk).replace('-', '')[:8].upper()}",
        },
        "organization": {
            "name": details.legal_name or details.name,
            "tax_label": "EIN" if ein else "Tax number",
            "tax_number": ein or details.tax_number,
            "email": details.email,
        },
        "receipt_note": str(getattr(giving, "receipt_note", "") or ""),
    }


def send_receipt(donation: Donation) -> int:
    """The donor's receipt. Returns how many emails went out (0 when switched off)."""
    return send_templated(
        "giving/email/receipt",
        to=[donation.email],
        context=receipt_context(donation),
        kind="giving.receipt",
    )
