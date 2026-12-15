"""The error codes of karni-site's public forms (SITE020 to SITE023, SITE050 to SITE054), part of
``CODES``."""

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
        code="SITE050",
        title="A form emails staff, but production has no mail server",
        kind="warning",
        source=f"{_SOURCE}.deploy_checks.check_form_email (deploy)",
        why=(
            "A project that calls karni_site.notify.notify_recipients (karni make form --notify) "
            "tells staff about each submission by email. Without EMAIL_URL, Django sends to an "
            "SMTP server at localhost:25, which a web server rarely runs: the queued email fails "
            "in the worker or the web process, nobody is told, and the submission waits unseen "
            "in the admin. karni check --deploy fails on it, so the site is not launched so."
        ),
        fix=(
            "Set EMAIL_URL (smtp+tls://user:password@smtp.example.com:587) and DEFAULT_FROM_EMAIL "
            "in .env.prod, then send a test with karni mail test you@example.com. A server that "
            "really relays through its own SMTP server sets EMAIL_URL=smtp://localhost:25. A "
            "project that sends no email on purpose adds 'karni.SITE050' to "
            "SILENCED_SYSTEM_CHECKS."
        ),
    ),
    ErrorCode(
        code="SITE051",
        title="The form captcha is set up wrongly",
        kind="check",
        source=f"{_SOURCE}.captcha.provider; {_SOURCE}.captcha.problems",
        why=(
            "KARNI_SITE_CAPTCHA turns a captcha on for every {% karni_form %}: 'turnstile' "
            "(Cloudflare Turnstile), 'hcaptcha', or a dotted path to a "
            "karni_site.captcha.Provider. The widget needs the public site key and the form "
            "view needs the secret key to check each answer. A name Karni does not know or a "
            "missing key would stop every form from being sent, so karni check fails first."
        ),
        fix=(
            "Write a provider Karni knows, or empty KARNI_SITE_CAPTCHA to turn the captcha off. "
            "Set KARNI_SITE_CAPTCHA_SITE_KEY and KARNI_SITE_CAPTCHA_SECRET in the environment "
            "(.env for development, .env.prod for production), from the provider's dashboard. "
            "Never write a key in settings.py or another file of the repository."
        ),
    ),
    ErrorCode(
        code="SITE052",
        title="The form captcha uses the provider's test keys in production",
        kind="warning",
        source=f"{_SOURCE}.deploy_checks.check_captcha_keys (deploy)",
        why=(
            "Cloudflare and hCaptcha publish keys for tests that accept every visitor (or "
            "none). They are right in development and in tests. In production they let every "
            "script through, so the captcha protects nothing."
        ),
        fix=(
            "Create a site in the provider's dashboard for the site's domain and set its own "
            "KARNI_SITE_CAPTCHA_SITE_KEY and KARNI_SITE_CAPTCHA_SECRET in .env.prod."
        ),
    ),
    ErrorCode(
        code="SITE053",
        title="The form captcha's provider did not answer",
        kind="exception",
        source=f"{_SOURCE}.captcha.verify (logged)",
        why=(
            "The form view asks the provider whether the visitor's answer is good before "
            "anything is saved. When the provider cannot be reached in "
            "KARNI_SITE_CAPTCHA_TIMEOUT seconds, or answers something that is not JSON, the "
            "form is not sent (the visitor sees the 'failed' text and may try again) and the "
            "log gets this line. Nothing is saved without a checked answer."
        ),
        fix=(
            "Check that the server reaches the provider over https (a firewall that blocks "
            "outgoing traffic, a DNS failure) and the provider's status page. Raise "
            "KARNI_SITE_CAPTCHA_TIMEOUT for a slow network."
        ),
    ),
    ErrorCode(
        code="SITE054",
        title="The forms' privacy line has no page to link, or a form has two",
        kind="check",
        source=f"{_SOURCE}.forms.privacy_url; {_SOURCE}.checks",
        why=(
            "Every {% karni_form %} ends with a privacy line that links to the site's privacy "
            "page (KARNI_SITE_FORM_PRIVACY). The page is KARNI_SITE_PRIVACY_URL, else the URL "
            "named privacy, privacy_policy or privacy-policy. A setting that names no page "
            "stops the form from rendering. A site without such a page shows no line, and "
            "karni check says so. A template that already writes its own privacy note next to "
            "the tag would show it twice."
        ),
        fix=(
            "Set KARNI_SITE_PRIVACY_URL to the privacy page's path or URL name, or add the "
            "page (karni make view privacy). For a form that keeps the design's own note, "
            'write privacy="off" on its tag, or remove the note. KARNI_SITE_FORM_PRIVACY = '
            "False turns the line off for every form."
        ),
    ),
)
