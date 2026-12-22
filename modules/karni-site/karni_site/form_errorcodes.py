"""The error codes of karni-site's public forms (SITE020 to SITE023, SITE031, and SITE070 for
gift forms), part of ``CODES``."""

from __future__ import annotations

from typing import Final

from karni.errorcodes import ErrorCode

__all__ = ["FORM_CODES"]

_SOURCE = "karni_site"

FORM_CODES: Final[tuple[ErrorCode, ...]] = (
    ErrorCode(
        code="SITE020",
        title="{% karni_form %} names a form Karni cannot find",
        kind="check",
        source=f"{_SOURCE}.forms.resolve_form; {_SOURCE}.form_checks",
        why=(
            'The tag finds a form by the name of its model ("enquiry" for Enquiry, '
            '"booking_request" for BookingRequest, or "app_label.model"), served by the viewset '
            "the API router registered for it, or by an entry in KARNI_SITE_FORMS. A name that "
            "matches no model, a model no viewset serves, or several models leaves the page "
            "without its form. karni check reports it before a visitor does."
        ),
        fix=(
            "Create the form with karni make form <name> <field:type> ..., use the name of a "
            "model a viewset serves, write app_label.model when several apps have the name, or "
            'map the name in KARNI_SITE_FORMS = {"<name>": "app.viewsets.SomeViewSet"}.'
        ),
    ),
    ErrorCode(
        code="SITE021",
        title="{% karni_form %} is written wrongly",
        kind="exception",
        source=f"{_SOURCE}.templatetags.karni_forms",
        why=(
            'The tag takes the form\'s name and then option="value" pairs it knows: fields, '
            "rows, labels, placeholders, widgets, next, id, classes, template, the texts (button, "
            "success, invalid, throttled, refused, failed, choose) and a <part>_class per part "
            'of the markup. labels, placeholders and widgets are "field: text | field: text", '
            "and every field they name must be one a visitor fills."
        ),
        fix=(
            'Write it like {% karni_form "contact" fields="name,email,message" '
            'labels="name: Your name" classes="bootstrap" %}. The karni-site README lists '
            "every option."
        ),
    ),
    ErrorCode(
        code="SITE022",
        title="The form view is not routed",
        kind="exception",
        source=f"{_SOURCE}.forms.SiteForm.action",
        why=(
            "Every {% karni_form %} posts to karni_site's form view (karni_site:form), which "
            "saves the submission through the form's viewset and works without JavaScript. "
            "Without the include in config/urls.py the form has nowhere to post."
        ),
        fix=(
            'Add path("", include("karni_site.urls")) to urlpatterns in config/urls.py, before '
            "the site's own include. karni make form adds it."
        ),
    ),
    ErrorCode(
        code="SITE023",
        title="A notification does not say who to email",
        kind="exception",
        source=f"{_SOURCE}.notify.recipients; {_SOURCE}.notify.notify_recipients",
        why=(
            'karni_site.notify.notify_recipients(row, setting="NAME", ...) emails the '
            "addresses in settings.NAME, and to=[...] emails fixed addresses. It needs exactly "
            "one of the two. A setting that does not exist is a typo or a missing line, and "
            "the email would never go out. An empty list only logs a warning."
        ),
        fix=(
            'Pass setting= or to=. For a setting, add NAME = env.list("NAME", default=[]) to '
            "config/settings.py and NAME=team@example.com to .env (karni make form --notify "
            "NAME writes both)."
        ),
    ),
    ErrorCode(
        code="SITE031",
        title="{% karni_form %} gives a placeholder to a field that has none",
        kind="warning",
        source=f"{_SOURCE}.form_checks.ignored_placeholders",
        why=(
            "A placeholder shows inside an input or a textarea. A select, a group of radio "
            'buttons or a checkbox has none, so placeholders="area: Choose an area" on one is '
            "never shown. A design's select has its own first option instead (the empty "
            '<option value="">Choose an area</option>). karni check prints the warning and never '
            "fails because of it."
        ),
        fix=(
            'Write choose="Choose an area" for the empty first option of every select in the '
            "form (karni make form prints it from the design), and remove the placeholder of "
            "that field."
        ),
    ),
    ErrorCode(
        code="SITE070",
        title="{% karni_gift %} names a form that cannot take a gift",
        kind="exception",
        source=f"{_SOURCE}.gifts (the tag, GiftForm.interval, GiftForm.other_ways)",
        why=(
            "A gift form charges the amount a visitor chooses, so its model needs an amount field "
            "a visitor fills. A frequency choice must name how often the payment repeats (once, "
            "monthly, yearly), and other_ways must lead to a page, or the coming-soon state "
            "would point nowhere. The page fails while it is written, not when a visitor pays."
        ),
        fix=(
            "Give the model an amount (amount: money in karni.yaml, or a MoneyField), use choice "
            "values such as once and monthly for the frequency, and write other_ways as a URL "
            "name (website:other_ways) or a path. Other field names: subclass "
            "karni_site.gifts.GiftForm (amount_field, frequency_field) and name it in "
            "KARNI_SITE_GIFT_CLASS."
        ),
    ),
)
