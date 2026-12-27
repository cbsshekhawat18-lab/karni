"""A gift form a charity's site might have: a gift to one of its programs, once or monthly.

Installed only where karni-payments is (tests/settings.py): the gift holds its payment.
"""

from __future__ import annotations

from django.db import models
from karni.fields import EmailField, MoneyField, StateField
from karni.models import BaseModel


class Program(BaseModel):
    name = models.CharField(max_length=80)
    position = models.PositiveIntegerField(default=0)

    class Meta(BaseModel.Meta):
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return self.name


class Donation(BaseModel):
    class Frequency(models.TextChoices):
        ONCE = "once", "One-time"
        MONTHLY = "monthly", "Monthly"

    frequency = models.CharField(max_length=10, choices=Frequency.choices, default=Frequency.ONCE)
    program = models.ForeignKey(
        Program, null=True, blank=True, on_delete=models.PROTECT, verbose_name="program"
    )
    amount = MoneyField(currency="USD", min_value=1)
    first_name = models.CharField(max_length=60)
    last_name = models.CharField(max_length=60)
    email = EmailField()
    anonymous = models.BooleanField(
        "keep my gift anonymous in public acknowledgements", default=False
    )
    payment = models.ForeignKey(
        "karni_payments.Payment", null=True, blank=True, on_delete=models.SET_NULL
    )
    status = StateField(states=["pending", "paid"], transitions={"pending": ["paid"]})

    class Karni:
        field_roles = {"status": ["staff"], "payment": ["staff"]}

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name}"
