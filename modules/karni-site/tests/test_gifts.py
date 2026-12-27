"""{% karni_gift %}: a design's gift planner, the checkout it opens, and its coming-soon state.

The gift form comes from tests/giftapp (a gift to one of an invented charity's programs,
once or monthly) and its page is tests/giftapp/templates/website/give.html, written the way
a designer's gift planner is: a frequency toggle, preset amount buttons, the visitor's own
amount, their name in a row, an email, an anonymous checkbox and a summary.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from django.template import Context, Template, TemplateSyntaxError
from django.test import Client
from pytest_django import Settings

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.skipif(not getattr(settings, "GIFTS", False), reason="needs karni-payments"),
]

PAGE = "/give/"
FORM = "/forms/donation/gift/"
JSON = {"HTTP_ACCEPT": "application/json"}


def _valid(**changes: Any) -> dict[str, Any]:
    return {
        "frequency": "once",
        "amount": "50",
        "first_name": "Rowan",
        "last_name": "Ashby",
        "email": "rowan@example.com",
        "karni-next": "/give/#giftform",
        **changes,
    }


@pytest.fixture(autouse=True)
def _provider() -> Any:
    from karni_payments.providers.test import TestProvider

    TestProvider.reset()
    yield
    TestProvider.reset()


@pytest.fixture
def programs() -> list[Any]:
    from tests.giftapp.models import Program

    return [
        Program.objects.create(name="Reading club", position=1),
        Program.objects.create(name="Warm meals", position=2),
    ]


def _form(html: str) -> str:
    return html.split('<form id="giftform"', 1)[1].split("</form>", 1)[0]


# the planner ------------------------------------------------------------------------


def test_the_planner_fits_the_designs_markup(client: Client, programs: list[Any]) -> None:
    html = client.get(PAGE).content.decode()
    form = _form(html)
    assert f'action="{FORM}"' in form and "data-karni-gift" in form and "data-karni-follow" in form
    # How often: the design's buttons over the hidden input the form posts.
    assert (
        '<div class="frequency" role="group" aria-labelledby="giftform-frequency-label">'
        '<button type="button" class="chosen" aria-pressed="true" data-karni-frequency="once">'
        "One-time</button>"
        '<button type="button" aria-pressed="false" data-karni-frequency="monthly" '
        'data-karni-per=" / month">Monthly</button></div>'
    ) in form
    assert '<input type="hidden" name="frequency" value="once">' in form
    # The program: a select of the rows a visitor reads, "where needed most" first.
    assert (
        '<option value="">Where needed most</option>'
        f'<option value="{programs[0].pk}">Reading club</option>'
    ) in form
    # The amounts: preset buttons, 100 chosen, then the visitor's own amount.
    assert (
        '<div class="gift-options" role="group" aria-labelledby="giftform-amount-presets">'
        '<button type="button" aria-pressed="false" data-karni-amount="25">$25</button>'
    ) in form
    assert (
        '<button type="button" class="chosen" aria-pressed="true" data-karni-amount="100">'
        "$100</button>"
    ) in form
    assert (
        '<button type="button" aria-pressed="false" data-karni-amount="1000">$1,000</button>'
        in (form)
    )
    amount = re.search(r'<input[^>]*name="amount"[^>]*>', form)
    assert amount, form
    for attribute in ('type="number"', 'value="100"', 'step="0.01"', 'min="1"', "required"):
        assert attribute in amount.group(0)
    assert ">Or enter your own amount (USD) <span" in form
    # The name in the design's row, the anonymous checkbox, the summary and the button.
    assert '<div class="row2">' in form and 'class="karni-field col2"' in form
    assert 'name="anonymous"' in form
    assert '<div class="gift-summary" aria-live="polite" data-karni-gift-summary>' in form
    assert '<div class="eyebrow">Your gift summary</div>' in form
    assert '<strong data-karni-gift-show="program">Where needed most</strong>' in form
    assert '<strong data-karni-gift-show="frequency">One-time</strong>' in form
    assert '<div class="summary-amount" data-karni-gift-show="amount">$100.00</div>' in form
    assert '<button type="submit" class="btn full">Continue to secure giving</button>' in form
    assert 'name="status"' not in form and 'name="payment"' not in form
    assert html.count("karni_site/gift.js") == 1 and html.count("karni_site/forms.js") == 1


def test_a_gift_opens_a_checkout_and_the_visitor_goes_to_the_providers_page(
    client: Client, programs: list[Any]
) -> None:
    from karni_payments.models import Payment

    from tests.giftapp.models import Donation

    response = client.post(FORM, _valid(program=str(programs[0].pk), amount="25.50"))
    assert response.status_code == 303
    donation = Donation.objects.get()
    payment = Payment.objects.get()
    assert donation.payment == payment and donation.status == "pending"
    assert payment.amount == Decimal("25.50") and payment.currency == "usd"
    assert payment.interval == "" and payment.user is None
    assert payment.metadata["description"] == "Donation: Reading club"
    assert payment.metadata["form"] == "donation" and payment.metadata["row"] == str(donation.pk)
    assert (
        response["Location"]
        == f"http://testserver/payments/test-checkout/{payment.checkout_session_id}/"
    )
    back = payment.metadata["test_checkout"]
    assert back["success_url"] == "http://testserver/give/?sent=donation"
    assert back["cancel_url"] == "http://testserver/give/"


def test_a_monthly_gift_repeats_every_month(client: Client) -> None:
    from karni_payments.models import Payment

    response = client.post(FORM, _valid(frequency="monthly"), **JSON)
    assert response.status_code == 201
    body = response.json()
    payment = Payment.objects.get()
    assert body["ok"] is True and body["redirect"].endswith(f"{payment.checkout_session_id}/")
    assert payment.interval == "month" and payment.metadata["description"] == "Donation"


def test_paying_and_coming_back_thanks_the_visitor(client: Client) -> None:
    from karni_payments.models import Payment

    client.post(FORM, _valid())
    payment = Payment.objects.get()
    paid = client.post(
        f"/payments/test-checkout/{payment.checkout_session_id}/", {"outcome": "pay"}
    )
    assert paid["Location"] == "http://testserver/give/?sent=donation"
    html = client.get("/give/?sent=donation").content.decode()
    assert "Thank you for your gift. A receipt is on its way to your email." in html
    payment.refresh_from_db()
    assert payment.status == Payment.Status.SUCCEEDED


@pytest.mark.parametrize(
    ("amount", "message"),
    [("0", "above zero"), ("10.005", "at most two decimals"), ("-5", "above zero")],
)
def test_an_amount_no_provider_can_charge_is_refused_before_any_row(
    client: Client, amount: str, message: str
) -> None:
    from tests.giftapp.models import Donation

    response = client.post(FORM, _valid(amount=amount), **JSON)
    assert response.status_code == 400
    assert message in " ".join(response.json()["errors"]["amount"])
    assert not Donation.objects.exists()


def test_a_refused_gift_shows_the_planner_again_with_the_error(client: Client) -> None:
    from tests.giftapp.models import Donation

    response = client.post(FORM, _valid(email="not an email"))
    assert response.status_code == 400
    html = response.content.decode()
    assert '<form id="giftform"' in html and "Enter a valid email address." in html
    assert not Donation.objects.exists()


def test_the_captcha_guards_a_gift_as_it_guards_a_form(
    client: Client, settings: Settings, monkeypatch: pytest.MonkeyPatch, programs: list[Any]
) -> None:
    from karni_payments.models import Payment

    from karni_site import captcha
    from tests.giftapp.models import Donation

    calls: list[str] = []

    def provider(url: str, data: Any, timeout: float) -> dict[str, Any]:
        calls.append(str(data.get("response")))
        return {"success": data.get("response") == "XXXX.DUMMY.TOKEN.XXXX"}

    monkeypatch.setattr(captcha, "post", provider)
    settings.KARNI_SITE_CAPTCHA = "turnstile"
    settings.KARNI_SITE_CAPTCHA_SITE_KEY = "1x00000000000000000000AA"  # the published test keys
    settings.KARNI_SITE_CAPTCHA_SECRET = "1x0000000000000000000000000000000AA"
    form = _form(client.get(PAGE).content.decode())
    assert 'data-sitekey="1x00000000000000000000AA"' in form
    refused = client.post(FORM, _valid(), **JSON)
    assert refused.status_code == 400 and refused.json()["status"] == "unconfirmed"
    assert not Donation.objects.exists() and not Payment.objects.exists() and calls == []
    sent = client.post(FORM, _valid(**{"cf-turnstile-response": "XXXX.DUMMY.TOKEN.XXXX"}))
    assert sent.status_code in (302, 303) and Donation.objects.count() == 1


def test_the_honeypot_answers_as_sent_and_opens_no_checkout(client: Client) -> None:
    from karni_payments.models import Payment

    from tests.giftapp.models import Donation

    response = client.post(FORM, _valid(homepage="http://spam.example"))
    assert response.status_code == 303 and response["Location"] == "/give/?sent=donation#giftform"
    assert not Donation.objects.exists() and not Payment.objects.exists()


def test_a_failing_provider_fails_the_gift_and_keeps_the_record(
    client: Client, settings: Settings
) -> None:
    from karni_payments.models import Payment

    settings.KARNI_PAYMENTS_PROVIDER = "tests.test_gifts.BrokenProvider"
    settings.KARNI_PAYMENTS_TEST_CHECKOUT_PAGE = True
    response = client.post(FORM, _valid(), **JSON)
    assert response.status_code == 502 and response.json()["status"] == "failed"
    assert Payment.objects.get().status == Payment.Status.FAILED


# coming soon ------------------------------------------------------------------------


def test_without_a_payment_key_the_page_says_coming_soon_and_points_to_other_ways(
    client: Client, settings: Settings
) -> None:
    settings.KARNI_PAYMENTS_PROVIDER = "stripe"
    settings.STRIPE_SECRET_KEY = ""
    settings.STRIPE_WEBHOOK_SECRET = ""
    html = client.get(PAGE).content.decode()
    assert '<div id="giftform" class="karni-form" data-karni-gift-soon>' in html
    assert (
        '<p class="muted">Online giving is coming soon. Until then, please use one of our other '
        "ways to give.</p>"
    ) in html
    assert '<a class="btn full" href="/give/other-ways/">Other ways to give</a>' in html
    # No button at all: nothing that leads nowhere, and no script for a planner that is not there.
    assert "<button" not in html and "<form" not in html and "gift.js" not in html
    # A planner posted from a page opened before the key was removed is refused.
    response = client.post(FORM, _valid(), **JSON)
    assert response.status_code == 403 and response.json()["status"] == "refused"


def test_with_both_stripe_keys_and_its_sdk_the_planner_is_offered(
    client: Client, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys
    import types

    settings.KARNI_PAYMENTS_PROVIDER = "stripe"
    settings.STRIPE_SECRET_KEY = "sk_test_invented"
    settings.STRIPE_WEBHOOK_SECRET = "whsec_invented"
    monkeypatch.setitem(sys.modules, "stripe", None)  # the keys without the SDK
    assert "Online giving is coming soon." in client.get(PAGE).content.decode()
    monkeypatch.setitem(sys.modules, "stripe", types.ModuleType("stripe"))
    assert '<form id="giftform"' in client.get(PAGE).content.decode()


def test_the_coming_soon_state_without_other_ways_has_no_link(settings: Settings) -> None:
    settings.KARNI_PAYMENTS_TEST_CHECKOUT_PAGE = False
    html = Template('{% load karni_site %}{% karni_gift "donation" %}').render(Context({}))
    assert "Online giving is coming soon." in html and "<a" not in html


# the tag ----------------------------------------------------------------------------


def test_the_planners_texts_are_editable_blocks(client: Client) -> None:
    from karni_site.models import Block

    html = Template(
        '{% load karni_site %}{% karni_gift "donation" editable="give.gift" amounts="10,20" %}'
    ).render(Context({}))
    assert 'data-karni-amount="10"' in html
    block = Block.objects.get(key="give.gift.amounts")
    block.html = "15, 30, 60"
    block.save()
    html = Template(
        '{% load karni_site %}{% karni_gift "donation" editable="give.gift" amounts="10,20" %}'
    ).render(Context({}))
    assert 'data-karni-amount="15"' in html and 'data-karni-amount="60"' in html
    assert 'data-karni-amount="10"' not in html
    assert Block.objects.filter(key="give.gift.frequency_label").exists()


def test_frequencies_orders_and_relabels_the_choices_the_field_offers() -> None:
    html = Template(
        "{% load karni_site %}"
        '{% karni_gift "donation" frequencies="monthly: Give monthly | once:" %}'
    ).render(Context({}))
    monthly = html.index('data-karni-frequency="monthly"')
    once = html.index('data-karni-frequency="once"')
    assert monthly < once and ">Give monthly</button>" in html and ">One-time</button>" in html
    # The field's default stays chosen wherever it is shown.
    assert 'aria-pressed="true" data-karni-frequency="once"' in html


def test_frequencies_must_be_the_fields_own_choices() -> None:
    from karni.exceptions import KarniImproperlyConfigured

    with pytest.raises(KarniImproperlyConfigured, match="yearly, which the field") as info:
        Template('{% load karni_site %}{% karni_gift "donation" frequencies="yearly:" %}').render(
            Context({})
        )
    assert info.value.code == "SITE070"


def test_a_form_without_an_amount_is_not_a_gift_form() -> None:
    from karni.exceptions import KarniImproperlyConfigured

    with pytest.raises(KarniImproperlyConfigured, match="has no field 'amount'") as info:
        Template('{% load karni_site %}{% karni_gift "subscriber" %}').render(Context({}))
    assert info.value.code == "SITE070"


def test_the_tag_refuses_an_option_it_does_not_take() -> None:
    with pytest.raises(TemplateSyntaxError, match="SITE021.*karni_gift.*does not take"):
        Template('{% load karni_site %}{% karni_gift "donation" colour="red" %}')


def test_other_ways_must_name_a_page() -> None:
    from karni.exceptions import KarniImproperlyConfigured

    with pytest.raises(KarniImproperlyConfigured, match="neither a URL name nor a path"):
        Template('{% load karni_site %}{% karni_gift "donation" other_ways="nowhere" %}').render(
            Context({})
        )


if getattr(settings, "GIFTS", False):
    from karni_payments.providers.test import TestProvider

    class BrokenProvider(TestProvider):
        """A provider whose gateway is down (KARNI_PAYMENTS_PROVIDER in a test)."""

        def create_checkout(self, payment: Any, success_url: str, cancel_url: str) -> Any:
            raise RuntimeError("gateway down")

        def ready(self) -> bool:
            return True
