from __future__ import annotations

from karni.api import Access, BaseViewSet, HasRole, Public

from tests.giftapp.models import Donation, Program


class ProgramViewSet(BaseViewSet):
    model = Program
    access = Access(read=Public(), write=HasRole("staff"))


class DonationViewSet(BaseViewSet):
    model = Donation
    access = Access(read=HasRole("staff"), write=HasRole("staff"), create=Public())
