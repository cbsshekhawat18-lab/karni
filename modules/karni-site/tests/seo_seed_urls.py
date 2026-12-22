"""Two pages whose templates give a title and a description, for karni_site_seo_seed."""

from __future__ import annotations

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import include, path


def page(template: str) -> Callable[[HttpRequest], HttpResponse]:
    def view(request: HttpRequest) -> HttpResponse:
        return render(request, template)

    return view


site = (
    [
        path("", page("seed/seo_visit.html"), name="visit"),
        path("story/", page("seed/seo_story.html"), name="story"),
    ],
    "seoseed",
)

urlpatterns = [path("", include("karni_site.urls")), path("", include(site))]
