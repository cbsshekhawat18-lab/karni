"""A white-labelled site for test_white_label.py: a page with the head tags, two forms,
an editable text and image, a design's sized image and a menu list as the import writes
them, a gift page (where karni-payments is installed), beside the module's own form pages,
the form view and the admin."""

from __future__ import annotations

from django.conf import settings
from django.urls import include, path
from django.utils.module_loading import import_string

from tests.urls import page

_admin_site = import_string(settings.KARNI_ADMIN_SITE)

site = (
    [
        path("", page("white/home.html"), name="home"),
        path("other/", page("white/other.html"), name="other"),
        path("book/", page("website/book.html"), name="book"),
        path("apply/", page("website/apply.html"), name="apply"),
        *([path("give/", page("white/give.html"), name="give")] if settings.GIFTS else []),
    ],
    "website",
)

urlpatterns = [
    path("admin/", _admin_site.urls),
    path("api/", include("karni.api.urls")),
    path("", include("karni_site.urls")),
    *([path("payments/", include("karni_payments.urls"))] if settings.GIFTS else []),
    path("", include(site)),
]

handler404 = "karni_site.views.page_not_found"
handler500 = "karni_site.views.server_error"
