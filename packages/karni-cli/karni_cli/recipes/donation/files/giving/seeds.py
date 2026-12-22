"""giving demo data for karni seed. Each seeder extends the one karni build writes in
giving/karni/seeds.py: steer a field's values here.

The programs, donors and amounts are invented, and every email ends in .example. Gifts
come in every state: paid and thanked ones (most of them), some waiting for the
payment, some failed, one refunded, and monthly gifts with their later charges. A
gift that went through has its payment, the test provider's, made on the spot. No
receipt goes out while the demo is made.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from karni.seeding import SeedContext
from karni_payments.models import Payment

from giving.karni import seeds as karni
from giving.models import Donation, Program

PROGRAMS = [
    ("Reading club", "Weekly reading sessions for children after school."),
    ("Warm meals", "Hot dinners five evenings a week, for anyone who comes."),
    ("Youth mentoring", "Volunteers who meet a young person every fortnight."),
    ("Community garden", "Shared beds, tools and seeds for the neighbourhood."),
]
FIRST = [
    "Rowan",
    "Imani",
    "Teodor",
    "Leila",
    "Callum",
    "Mirela",
    "Jonah",
    "Saskia",
    "Ayo",
]
LAST = ["Ashby", "Whitlock", "Okonjo", "Varga", "Lindgren", "Pereira", "Hale", "Moreau"]
AMOUNTS = ["25", "50", "100", "250", "500", "35", "75", "50", "100", "20"]
#: How the demo's gifts stand, in turn: most went through.
STATES = [
    "paid",
    "thanked",
    "thanked",
    "paid",
    "pending",
    "thanked",
    "failed",
    "paid",
    "refunded",
]
#: Where the demo's payments come from: the ids are drawn from the gift's own.
NAMESPACE = uuid.UUID("6d1f3c52-8a0e-4b7a-9c43-0f2d7e5a1b90")


class ProgramSeeder(karni.ProgramSeeder):
    def seed(self, context: SeedContext) -> list[Any]:
        rows: list[Any] = []
        for number in range(context.count):
            name, description = PROGRAMS[number % len(PROGRAMS)]
            round_ = number // len(PROGRAMS)
            rows += context.create(
                1,
                name=name if not round_ else f"{name} {round_ + 1}",
                description=description,
                active=True,
                position=number + 1,
            )
        return rows


class DonationSeeder(karni.DonationSeeder):
    def seed(self, context: SeedContext) -> list[Any]:
        programs = list(Program.objects.filter(active=True).order_by("position"))
        rows: list[Any] = []
        monthly: list[Donation] = []
        for number in range(context.count):
            first = FIRST[number % len(FIRST)]
            last = LAST[(number * 3) % len(LAST)]
            status = STATES[number % len(STATES)]
            renewing = (
                monthly[number % len(monthly)] if monthly and number % 7 == 6 else None
            )
            if renewing is not None:
                status = "paid"
                values: dict[str, Any] = {
                    name: getattr(renewing, name)
                    for name in (
                        "frequency",
                        "program",
                        "first_name",
                        "last_name",
                        "email",
                    )
                }
                values.update(amount=renewing.amount, anonymous=renewing.anonymous)
            else:
                values = {
                    "frequency": "monthly" if number % 4 == 1 else "once",
                    # Every fifth gift goes where it is needed most (no program).
                    "program": programs[number % len(programs)]
                    if programs and number % 5
                    else None,
                    "first_name": first,
                    "last_name": last,
                    "email": f"{first}.{last}{number}@donors.example".lower(),
                    "amount": Decimal(AMOUNTS[number % len(AMOUNTS)]),
                    "anonymous": number % 6 == 5,
                }
            gift = context.create(
                1,
                **values,
                status=status,
                renewal_of=renewing,
                payment=None,
                notes="",
                receipt_sent_at=None,
            )[0]
            if status != "pending":
                pay(gift, context, number)
            if (
                gift.frequency == "monthly"
                and renewing is None
                and status in ("paid", "thanked")
            ):
                monthly.append(gift)
            rows.append(gift)
        return rows


def pay(gift: Donation, context: SeedContext, number: int) -> None:
    """The gift's payment (the test provider's), and its receipt time when it went
    through."""
    status = {
        "failed": Payment.Status.FAILED,
        "refunded": Payment.Status.REFUNDED,
    }.get(gift.status, Payment.Status.SUCCEEDED)
    first = gift.renewal_of.payment if gift.renewal_of is not None else None
    metadata = {"form": "donation", "model": "giving.donation", "row": str(gift.pk)}
    if first is not None:
        metadata["renewal_of"] = str(first.pk)
    key = uuid.uuid5(NAMESPACE, str(gift.pk))
    payment, _created = Payment.objects.update_or_create(
        id=key,
        defaults={
            "amount": gift.amount,
            "currency": "USD",
            "status": status,
            "provider": "test",
            "provider_payment_id": f"demo_{key.hex[:12]}",
            "interval": "month" if gift.frequency == "monthly" else "",
            "subscription_id": first.subscription_id
            if first is not None
            else (f"demo_sub_{number}" if gift.frequency == "monthly" else ""),
            "metadata": metadata,
        },
    )
    went_through = status != Payment.Status.FAILED
    sent = context.run.anchor if went_through else None
    this = Donation.objects.filter(pk=gift.pk)
    values = {"payment": payment, "receipt_sent_at": sent}
    this.update(**values)  # karni: allow(audited-bulk-write): demo data
    gift.refresh_from_db()
