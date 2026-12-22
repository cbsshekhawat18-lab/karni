"""The gift page and the page of the other ways to give."""

from typing import Any

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from karni import preferences


def organization() -> dict[str, Any]:
    """The name and the tax number the tax box shows (Settings, Details and Giving)."""
    details = preferences.details()
    ein = str(preferences.value("giving.ein", "") or "")
    return {
        "name": details.legal_name or details.name,
        "tax_label": "EIN" if ein else "Tax number",
        "tax_number": ein or details.tax_number,
    }


def give(request: HttpRequest) -> HttpResponse:
    """The gift planner ({% karni_gift %}), or its coming-soon state without a
    payment key."""
    return render(request, "giving/give.html", {"organization": organization()})


def other_ways(request: HttpRequest) -> HttpResponse:
    """Bank transfer, cheque, and how to ask for a receipt: where the coming-soon
    state points."""
    return render(request, "giving/other_ways.html", {"organization": organization()})
