"""giving API. Each viewset extends the one karni build writes in giving/karni/api.py
from karni.yaml: add your actions here.

Anyone may create a gift (the gift form posts through this API) and only staff read
them. A visitor never sets the staff-only fields (giving/models.py, field_roles).
"""

from typing import Any

from giving.karni import api as karni
from giving.models import Program


class ProgramViewSet(karni.ProgramViewSet):
    """The base class comes from karni.yaml (karni build). Add your own code here."""


class DonationViewSet(karni.DonationViewSet):
    """A gift goes to an active program, or to where it is needed most (no program)."""

    def get_serializer(self, *args: Any, **kwargs: Any) -> Any:
        serializer = super().get_serializer(*args, **kwargs)
        field = getattr(serializer, "fields", {}).get("program")
        if field is not None and getattr(field, "queryset", None) is not None:
            field.queryset = Program.objects.filter(active=True)
        return serializer
