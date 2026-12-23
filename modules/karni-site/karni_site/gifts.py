"""Experimental. A gift form: what ``{% karni_gift %}`` renders and what its submission does.

A gift form is a public form (:mod:`karni_site.forms`) whose model holds a
gift: an ``amount`` the visitor chooses, an optional ``frequency`` (once or
monthly), and any other field a visitor fills (a program to support, their
name and email, a wish to stay anonymous). The tag renders what a design's
gift planner shows:

* the frequency as buttons (``data-karni-frequency``) over a hidden input,
  labelled and ordered by ``frequencies="once: One-time | monthly: Monthly"``;
* the preset amounts as buttons (``amounts="25,50,100"``) beside the
  visitor's own amount, an ordinary number input;
* the other fields as ``{% karni_form %}`` renders them, in ``fields=``
  order, rows included;
* a summary of the gift (the program, the frequency, the amount), kept up to
  date by ``karni_site/gift.js``;
* the button, which posts to the form view like every public form.

A submission is saved through the model's viewset (access, rate limit,
honeypot and validation as for every form), then
:func:`karni_payments.services.create_checkout` opens a checkout for the
saved row's amount, every month for a monthly gift (the frequency's value
names the interval: :data:`INTERVALS`), and the visitor is sent to the
provider's page. The payment is stored on the row's ``payment`` field when
it has one, and its metadata names the row (``form``, ``model``, ``row``).
The provider brings the visitor back to the page with ``?sent=<form>``,
where the tag thanks them.

Until a payment can be taken (karni-payments is not installed, or its
provider is not :meth:`~karni_payments.providers.base.PaymentProvider.ready`:
no key yet), the tag renders the "coming soon" state instead: the ``soon``
text and a link to the other ways to give (``other_ways=``, a URL name or a
path). There is never a button that leads nowhere.

Override / escape hatch: every ``{% karni_form %}`` option and setting
applies. ``KARNI_SITE_GIFT_CLASS`` swaps :class:`GiftForm` (override
:meth:`GiftForm.online`, :meth:`GiftForm.interval`,
:meth:`GiftForm.description`, :meth:`GiftForm.checkout` or the field names
:attr:`GiftForm.amount_field`, :attr:`GiftForm.frequency_field`,
:attr:`GiftForm.program_field` and :attr:`GiftForm.payment_field`). The
markup comes from ``karni_site/gifts/form.html``, ``frequency.html``,
``amount.html``, ``summary.html`` and ``soon.html``, which a project
replaces in its own templates, and from the class names
(:data:`GIFT_CLASSES`, the tag's ``<part>_class`` arguments).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from django.apps import apps
from django.http import HttpRequest, QueryDict
from django.template import loader
from django.urls import NoReverseMatch, reverse
from django.utils.module_loading import import_string
from django.utils.translation import gettext_lazy as _
from karni.exceptions import KarniImproperlyConfigured

from karni_site import conf, whitelabel
from karni_site.forms import (
    FieldView,
    FormView,
    Outcome,
    SiteForm,
    _merged,
    _pairs,
    _text,
    outcome_of,
    resolve_form,
)

__all__ = [
    "GIFT_CLASSES",
    "GIFT_CLASS_KEYS",
    "GIFT_MESSAGES",
    "GIFT_MESSAGE_KEYS",
    "INTERVALS",
    "SYMBOLS",
    "GiftForm",
    "GiftView",
    "Preset",
    "gift_class",
    "resolve_gift",
]

logger = logging.getLogger("karni_site")

_CODE: Final = "SITE070"

#: The class each part of a gift planner carries, before the tag's ``<part>_class``.
GIFT_CLASSES: Final[dict[str, str]] = {
    "frequency": "karni-gift-frequency",  # the group of frequency buttons
    "frequency_button": "",  # each frequency button
    "amounts": "karni-gift-amounts",  # the group of preset amount buttons
    "amount_button": "",  # each preset amount button
    "chosen": "is-chosen",  # added to the pressed button (aria-pressed is set too)
    "group_label": "",  # the label above a group of buttons
    "summary": "karni-gift-summary",  # the summary of the gift
    "summary_label": "",  # the summary's heading
    "summary_amount": "karni-gift-total",  # the amount in the summary
    "soon": "karni-gift-soon",  # the "coming soon" note
}
GIFT_CLASS_KEYS: Final[tuple[str, ...]] = tuple(GIFT_CLASSES)
#: The defaults that differ under ``KARNI_WHITE_LABEL``: class names without the tool's name.
WHITE_LABEL_GIFT_CLASSES: Final[dict[str, str]] = {
    key: value.removeprefix("karni-") for key, value in GIFT_CLASSES.items() if value
}

#: The texts of a gift planner, before KARNI_SITE_FORM_MESSAGES and the tag's arguments.
GIFT_MESSAGES: Final[dict[str, Any]] = {
    "button": _("Continue to secure giving"),
    "success": _("Thank you for your gift. A receipt is on its way to your email."),
    "frequency_label": _("How often would you like to give?"),
    "amounts_label": _("Choose an amount"),
    "summary": _("Your gift"),
    "supporting": _("Supporting:"),
    "frequency_summary": _("Frequency:"),
    "per_day": _(" / day"),
    "per_week": _(" / week"),
    "per_month": _(" / month"),
    "per_year": _(" / year"),
    "soon": _(
        "Online giving is coming soon. Until then, please use one of our other ways to give."
    ),
    "other_ways_label": _("Other ways to give"),
}
GIFT_MESSAGE_KEYS: Final[tuple[str, ...]] = tuple(GIFT_MESSAGES)
#: The texts ``editable="<key>"`` makes blocks of, next to the form's own.
_EDITABLE: Final = (
    "frequency_label",
    "amounts_label",
    "summary",
    "supporting",
    "frequency_summary",
    "soon",
    "other_ways_label",
)

#: A frequency's value and the interval the payment repeats at ("" for one gift).
INTERVALS: Final[dict[str, str]] = {
    "": "",
    "once": "",
    "one_time": "",
    "onetime": "",
    "single": "",
    "daily": "day",
    "day": "day",
    "weekly": "week",
    "week": "week",
    "monthly": "month",
    "month": "month",
    "yearly": "year",
    "annually": "year",
    "annual": "year",
    "year": "year",
}

#: The sign written before an amount, by currency. Others get the code: "CHF 25".
SYMBOLS: Final[dict[str, str]] = {
    "usd": "$",
    "cad": "$",
    "aud": "$",
    "nzd": "$",
    "sgd": "$",
    "eur": "€",
    "gbp": "£",
    "inr": "₹",
    "jpy": "¥",
    "cny": "¥",
}

#: Currencies charged in whole units (no cents), as karni-payments counts them.
_WHOLE: Final = frozenset(
    {"bif", "clp", "djf", "gnf", "jpy", "kmf", "krw", "mga", "pyg", "rwf", "ugx", "vnd", "vuv"}
    | {"xaf", "xof", "xpf"}
)


class UnknownGift(KarniImproperlyConfigured):
    """``{% karni_gift %}`` names a form that cannot take a gift (``SITE070``)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code=_CODE)


@dataclass
class Preset:
    """One button of the planner: a preset amount or a frequency.

    ``value`` is what it puts in the form, ``label`` what it shows, ``css``
    its class (the part's class, and the chosen class when ``chosen``), and
    ``per`` what the summary adds after the amount for a repeating gift.
    """

    value: str
    label: str
    chosen: bool
    css: str = ""
    per: str = ""


@dataclass
class GiftView(FormView):
    """The gift form as ``karni_site/gifts/form.html`` sees it: a :class:`FormView` and more."""

    online: bool = True
    gift_classes: dict[str, str] = field(default_factory=dict)
    texts: dict[str, Any] = field(default_factory=dict)
    presets: list[Preset] = field(default_factory=list)
    frequencies: list[Preset] = field(default_factory=list)
    symbol: str = "$"
    places: int = 2
    amount: FieldView | None = None
    frequency: FieldView | None = None
    program: FieldView | None = None
    total: str = ""
    other_ways: str = ""
    gift_script: bool = False
    #: The static path of gift.js: ``karni_site/gift.js``, or under the site's own folder.
    gift_script_path: str = "karni_site/gift.js"
    per: dict[str, str] = field(default_factory=dict)

    @property
    def frequency_label(self) -> str:
        """The label of the chosen frequency, for the summary."""
        if self.frequency is None:
            return ""
        chosen = [choice.label for choice in self.frequency.choices if choice.selected]
        return chosen[0] if chosen else ""

    @property
    def program_label(self) -> str:
        """The label of the chosen program (the empty choice's text when none is)."""
        if self.program is None:
            return ""
        chosen = [choice.label for choice in self.program.choices if choice.selected]
        return chosen[0] if chosen else str(self.messages.get("choose", ""))


def _amount_text(value: Decimal, symbol: str, places: int, *, cents: bool) -> str:
    """``$1,000`` for a button, ``$1,000.00`` for the summary (``cents=True``)."""
    shown = places if cents or value != value.to_integral_value() else 0
    number = f"{value:,.{shown}f}"
    return f"{symbol}{number}"


def _css(base: str, chosen: str, on: bool) -> str:
    return " ".join(part for part in (base, chosen if on else "") if part)


def _decimal(value: Any) -> Decimal | None:
    try:
        found = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None
    return found if found.is_finite() else None


def gift_class() -> type[GiftForm]:
    """The class ``KARNI_SITE_GIFT_CLASS`` names (:class:`GiftForm` by default)."""
    configured = conf.get("KARNI_SITE_GIFT_CLASS")
    found = configured if isinstance(configured, type) else import_string(str(configured))
    if not (isinstance(found, type) and issubclass(found, GiftForm)):
        raise KarniImproperlyConfigured(
            f"KARNI_SITE_GIFT_CLASS = {configured!r} is not a karni_site.gifts.GiftForm subclass.",
            code=_CODE,
        )
    return found


def resolve_gift(name: str) -> GiftForm:
    """The gift form called ``name``: the form :func:`resolve_form` finds, as a gift form."""
    plain = resolve_form(name)
    return gift_class()(plain.name, plain.viewset)


class GiftForm(SiteForm):
    """A public form that takes a gift: the row through its viewset, then a checkout.

    Override / escape hatch: subclass it and point ``KARNI_SITE_GIFT_CLASS``
    at the subclass (see the module docstring).
    """

    #: The field of the amount the visitor gives.
    amount_field: str = "amount"
    #: The field that says how often (a choice field), when the model has one.
    frequency_field: str = "frequency"
    #: The field the summary names as what the gift supports, when the model has one.
    program_field: str = "program"
    #: The foreign key to ``karni_payments.Payment`` the checkout's payment is stored in.
    payment_field: str = "payment"
    #: Read by the form view's plain page: it renders ``{% karni_gift %}`` for this form.
    is_gift: bool = True

    def action(self) -> str:
        """``karni_site:gift``: the view that saves the gift and opens its checkout."""
        try:
            return reverse("karni_site:gift", args=[self.name])
        except NoReverseMatch:
            return super().action()  # names the missing include (SITE022)

    # what the gift is

    def currency(self) -> str:
        """The currency of the gift: the amount field's (MoneyField), else the payments one."""
        found = getattr(self.model_field(self.amount_field), "currency", None)
        if found:
            return str(found).lower()
        if apps.is_installed("karni_payments"):
            from karni_payments import conf as payments_conf

            return str(payments_conf.get("KARNI_PAYMENTS_CURRENCY")).lower()
        return "usd"

    def places(self) -> int:
        """The decimal places of the currency: 0 for yen, 2 for most."""
        return 0 if self.currency() in _WHOLE else 2

    def interval(self, frequency: str) -> str:
        """The interval a frequency value repeats the payment at (``""``: one gift).

        :raises UnknownGift: ``SITE070`` for a value :data:`INTERVALS` does not know.
        """
        key = str(frequency or "").strip().lower().replace("-", "_").replace(" ", "_")
        if key not in INTERVALS:
            raise UnknownGift(
                f"{{% karni_gift {self.name!r} %}}: the frequency {frequency!r} names no interval. "
                f"Use one of {', '.join(sorted(k for k in INTERVALS if k))} as the choice's "
                "value (once, monthly, yearly), or override GiftForm.interval()."
            )
        return INTERVALS[key]

    def online(self) -> bool:
        """Whether a gift can be taken now: karni-payments is installed and its provider ready."""
        if not apps.is_installed("karni_payments"):
            return False
        from karni_payments.providers.base import get_provider

        try:
            return bool(get_provider().ready())
        except Exception:
            logger.exception("karni_site: the payment provider could not be read")
            return False

    def description(self, row: Any) -> str:
        """What the checkout page says the visitor pays for: ``Donation: Reading club``."""
        text = str(self.model._meta.verbose_name).capitalize()
        program = (
            getattr(row, self.program_field, None) if self.model_field(self.program_field) else None
        )
        return f"{text}: {program}" if program else text

    def check_model(self, names: list[str]) -> None:
        """Raise ``SITE070`` when the form has no amount a visitor fills."""
        if self.amount_field not in names:
            raise UnknownGift(
                f"{{% karni_gift {self.name!r} %}}: {self.model._meta.label} has no field "
                f"{self.amount_field!r} a visitor fills, so there is no gift to take. Add an "
                "amount (a money field), or subclass GiftForm with amount_field = '<field>' "
                "(KARNI_SITE_GIFT_CLASS)."
            )

    # rendering

    def layout(self, request: HttpRequest | None, options: Mapping[str, Any]) -> GiftView:
        """The :class:`GiftView` for the tag's ``options``."""
        texts = self.gift_texts(request, options)
        plain = dict(options)
        plain.setdefault("button", texts["button"])
        plain.setdefault("success", texts["success"])
        if plain.get("editable") is None:
            plain.pop("editable", None)
        base = super().layout(request, plain)
        names = [view.name for view in base.fields]
        self.check_model(names)
        by_name = {view.name: view for view in base.fields}
        defaults = (
            {**GIFT_CLASSES, **WHITE_LABEL_GIFT_CLASSES} if whitelabel.enabled() else GIFT_CLASSES
        )
        classes = {
            key: " ".join(str(options.get(f"{key}_class", defaults[key]) or "").split())
            for key in GIFT_CLASS_KEYS
        }
        places = self.places()
        symbol = _text(options.get("symbol")) or SYMBOLS.get(
            self.currency(), f"{self.currency().upper()} "
        )
        amount = by_name[self.amount_field]
        amount.template = loader.get_template("karni_site/gifts/amount.html")
        amount.attributes["step"] = "1" if places == 0 else str(Decimal(1).scaleb(-places))
        amount.attributes.setdefault("min", "1")
        amount.attributes[f"data-{base.prefix}-gift-amount"] = True
        presets_text = texts["amounts"]
        chosen = _decimal(amount.value) or _decimal(options.get("amount"))
        if not amount.value and chosen is not None:
            amount.value = f"{chosen:f}"
            amount.attributes["value"] = amount.value
        presets: list[Preset] = []
        for part in str(presets_text or "").split(","):
            value = _decimal(part)
            if value is None or value <= 0:
                continue
            presets.append(
                Preset(
                    value=f"{value:f}",
                    label=_amount_text(value, symbol, places, cents=False),
                    chosen=chosen is not None and value == chosen,
                )
            )
        frequency = by_name.get(self.frequency_field)
        if frequency is not None:
            shown = _pairs(options.get("frequencies"), "frequencies")
            if shown:
                known = {choice.value: choice for choice in frequency.choices}
                missing = [key for key in shown if key not in known]
                if missing:
                    named = ", ".join(missing)
                    raise UnknownGift(
                        f"{{% karni_gift {self.name!r} %}} frequencies= names {named}, "
                        f"which the field {self.frequency_field} does not offer "
                        f"({', '.join(known) or 'nothing'})."
                    )
                frequency.choices = [known[key] for key in shown]
                for key, label in shown.items():
                    if label:
                        known[key].label = label
            for choice in frequency.choices:
                self.interval(choice.value)  # an unknown value fails at render, not at payment
            if not any(choice.selected for choice in frequency.choices) and frequency.choices:
                frequency.choices[0].selected = True
            frequency.template = loader.get_template("karni_site/gifts/frequency.html")
        per = {
            choice.value: str(texts.get(f"per_{self.interval(choice.value)}", ""))
            for choice in (frequency.choices if frequency is not None else [])
            if self.interval(choice.value)
        }
        frequencies = [
            Preset(
                value=choice.value,
                label=choice.label,
                chosen=choice.selected,
                css=_css(classes["frequency_button"], classes["chosen"], choice.selected),
                per=per.get(choice.value, ""),
            )
            for choice in (frequency.choices if frequency is not None else [])
        ]
        for preset in presets:
            preset.css = _css(classes["amount_button"], classes["chosen"], preset.chosen)
        interval = ""
        if frequency is not None:
            interval = next((self.interval(c.value) for c in frequency.choices if c.selected), "")
        total = ""
        if chosen is not None and chosen > 0:
            total = _amount_text(chosen, symbol, places, cents=True)
            total += str(texts.get(f"per_{interval}", "")) if interval else ""
        script = bool(conf.get("KARNI_SITE_FORM_SCRIPT"))
        if script and request is not None:
            script = not getattr(request, "_karni_gift_script", False)
            request._karni_gift_script = True
        values = {key: getattr(base, key) for key in FormView.__dataclass_fields__}
        values["follow"] = True
        return GiftView(
            **values,
            online=self.online(),
            gift_classes=classes,
            texts=texts,
            presets=presets,
            frequencies=frequencies,
            symbol=symbol,
            places=places,
            amount=amount,
            frequency=frequency,
            program=by_name.get(self.program_field),
            total=total,
            other_ways=self.other_ways(options.get("other_ways")),
            gift_script=script,
            gift_script_path=whitelabel.static_path("gift.js"),
            per=per,
        )

    def gift_texts(self, request: HttpRequest | None, options: Mapping[str, Any]) -> dict[str, Any]:
        """The planner's texts: defaults, ``KARNI_SITE_FORM_MESSAGES``, the tag, the blocks."""
        given = {key: options[key] for key in (*GIFT_MESSAGE_KEYS, "amounts") if options.get(key)}
        texts = _merged(
            {**GIFT_MESSAGES, "amounts": "25,50,100,250"},
            {
                key: value
                for key, value in (conf.get("KARNI_SITE_FORM_MESSAGES") or {}).items()
                if key in GIFT_MESSAGE_KEYS
            },
            given,
        )
        prefix = self.editable_key(options)
        if prefix:
            for key in (*_EDITABLE, "amounts"):
                texts[key] = self.editable_text(f"{prefix}.{key}", str(texts[key]), request)
        return texts

    def other_ways(self, target: Any) -> str:
        """The address of the other ways to give: a URL name, a path or an address."""
        text = _text(target).strip()
        if not text or text.startswith(("/", "http://", "https://", "mailto:", "#")):
            return text
        try:
            return reverse(text)
        except NoReverseMatch as exc:
            raise UnknownGift(
                f'{{% karni_gift {self.name!r} %}} other_ways="{text}" is neither a URL name nor '
                "a path. Name the page of the other ways to give (website:more_ways_to_give) or "
                "write its path (/give/other-ways/)."
            ) from exc

    def render(self, request: HttpRequest | None, options: Mapping[str, Any]) -> str:
        """The planner, or the "coming soon" state while no payment can be taken."""
        view = self.layout(request, options)
        chosen = _text(options.get("template"))
        name = chosen or (
            "karni_site/gifts/form.html" if view.online else "karni_site/gifts/soon.html"
        )
        template = loader.get_template(name)
        return str(template.render({"form": view, "gift": view}, request))

    # taking a gift

    def precheck(self, request: HttpRequest) -> Outcome | None:
        """Refuse an amount no provider can charge before any row exists (``None``: fine)."""
        raw = request.POST.get(self.amount_field, "")
        value = _decimal(raw)
        if raw and value is None:
            return None  # the serializer says what is wrong with it
        if value is not None and value <= 0:
            return Outcome(
                400, "invalid", {self.amount_field: [str(_("Enter an amount above zero."))]}
            )
        if value is not None:
            places = self.places()
            if value != value.quantize(Decimal(1).scaleb(-places)):
                text = (
                    _("Enter a whole amount.") if places == 0 else _("Enter at most two decimals.")
                )
                return Outcome(400, "invalid", {self.amount_field: [str(text)]})
        return None

    def submit(self, request: HttpRequest) -> Outcome:
        """Save the gift through the viewset, then open its checkout (:meth:`checkout`)."""
        if not self.online():
            return Outcome(403, "refused")
        refused = self.check_captcha(request)  # before any row exists, as a plain form does
        if refused is not None:
            return refused
        early = self.precheck(request)
        if early is not None:
            return early
        response = self.create_view(request)
        retry = response.headers.get("Retry-After") if hasattr(response, "headers") else None
        data = getattr(response, "data", None)
        outcome = outcome_of(response.status_code, data, retry)
        if not outcome.ok or response.status_code != 201 or not isinstance(data, Mapping):
            return outcome  # refused, invalid, or the honeypot's quiet 202: no row, no payment
        row = self.model._default_manager.filter(pk=data.get("id")).first()
        if row is None:
            return Outcome(500, "failed")
        try:
            outcome.redirect = self.checkout(request, row)
        except Exception:
            logger.exception(
                "karni_site: the checkout of %s %s failed", self.model._meta.label, row.pk
            )
            return Outcome(502, "failed")
        return outcome

    def checkout(self, request: HttpRequest, row: Any) -> str:
        """Open the payment for ``row`` and return the provider's page to send the visitor to."""
        from karni_payments.services import create_checkout

        from karni_site.form_views import page_of
        from karni_site.notify import site_origin

        origin = site_origin() or request.build_absolute_uri("/").rstrip("/")
        page = page_of(request)
        path, _sep, _fragment = page.partition("#")
        base, _q, query = path.partition("?")
        params = QueryDict(query, mutable=True)
        param = conf.get("KARNI_SITE_FORM_SENT_PARAM")
        if param:
            params.pop(param, None)
        rest = params.urlencode()
        back = f"{origin}{base}{'?' + rest if rest else ''}"
        sent = QueryDict(rest, mutable=True)
        if param:
            sent[param] = self.name
        success = f"{origin}{base}?{sent.urlencode()}" if sent else f"{origin}{base}"
        frequency = (
            getattr(row, self.frequency_field, "") if self.model_field(self.frequency_field) else ""
        )
        user = getattr(request, "user", None)
        payment, session = create_checkout(
            user if user is not None and user.is_authenticated else None,
            amount=Decimal(getattr(row, self.amount_field)),
            currency=self.currency(),
            success_url=success,
            cancel_url=back,
            interval=self.interval(str(frequency or "")),
            description=self.description(row),
            metadata={"form": self.name, "model": self.model._meta.label_lower, "row": str(row.pk)},
        )
        if self.model_field(self.payment_field) is not None:
            setattr(row, self.payment_field, payment)
            row.save(update_fields=[self.payment_field, "updated_at"])
        return str(session.url)
