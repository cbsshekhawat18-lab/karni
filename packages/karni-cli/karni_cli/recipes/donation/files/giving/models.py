"""giving models. Each class extends the one karni build writes in
giving/karni/models.py from karni.yaml: add your methods here.

A gift is a Donation row: the gift form ({% karni_gift "donation" %}) saves it
through the API's public create, karni-site opens the payment for it, and
giving/listeners.py moves it when the payment's webhook lands. Staff read the gifts
in the admin (the inbox: newest first, filtered by status) and in the staff app.
Visitors never see or set the fields only staff keep (status, the payment, the
receipt, the notes).
"""

from __future__ import annotations

from typing import ClassVar

from giving.karni import models as karni

#: The roles that see and change the staff-only fields of a gift.
STAFF = ("staff", "giving-staff")


class Program(karni.Program):
    """What a gift can support (Reading club, Warm meals). Only active ones are
    offered."""

    class AdminMeta:
        list_display = ("name", "active", "position")
        list_filter = ("active",)
        search_fields = ("name",)
        ordering = ("position", "name")


class Donation(karni.Donation):
    """One gift: who gave, how much, how often, to what, and where it stands.

    A monthly gift's later charges are Donation rows of their own, each naming the first
    one (``renewal_of``), so the inbox and the receipts list every charge.
    """

    class Karni(karni.Donation.Karni):
        # Only staff see or set these: the API, the gift form and the admin hide them
        # from visitors, who could otherwise post a gift as paid.
        field_roles: ClassVar[dict[str, tuple[str, ...]]] = {
            "status": STAFF,
            "payment": STAFF,
            "renewal_of": STAFF,
            "receipt_sent_at": STAFF,
            "notes": STAFF,
        }

    class AdminMeta:
        # The inbox in the admin: newest first, filtered by status.
        list_display = (
            "first_name",
            "last_name",
            "amount",
            "frequency",
            "status",
            "created_at",
        )
        list_filter = ("status", "frequency", "program", "anonymous")
        search_fields = ("first_name", "last_name", "email")
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name}, {self.amount}"

    @property
    def is_renewal(self) -> bool:
        """A later charge of a monthly gift (not the gift the visitor made)."""
        return self.renewal_of_id is not None
