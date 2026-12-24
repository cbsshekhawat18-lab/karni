"""Pages for the instant navigation tests: three pages of a site with ``{% karni_seo %}``,
one with a form, one that fails, and the admin, the API and the form view beside them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import include, path
from django.utils.module_loading import import_string

_admin_site = import_string(settings.KARNI_ADMIN_SITE)


def page(template: str) -> Callable[[HttpRequest], HttpResponse]:
    def view(request: HttpRequest) -> HttpResponse:
        return render(request, template)

    return view


def broken(request: HttpRequest) -> HttpResponse:
    return HttpResponse("The page failed.", status=500, content_type="text/plain")


def jsonld(request: Any, site: Any) -> dict[str, Any]:
    """Per-page JSON-LD (KARNI_SITE_JSONLD), so a swap has something of its own to replace."""
    return {"@context": "https://schema.org", "@type": "WebPage", "url": request.path}


site = (
    [
        path("", page("nav/one.html"), name="one"),
        path("two/", page("nav/two.html"), name="two"),
        path("three/", page("nav/three.html"), name="three"),
        path("broken/", broken, name="broken"),
    ],
    "nav",
)

urlpatterns = [
    path("admin/", _admin_site.urls),
    path("api/", include("karni.api.urls")),
    path("", include("karni_site.urls")),
    path("", include(site)),
]
