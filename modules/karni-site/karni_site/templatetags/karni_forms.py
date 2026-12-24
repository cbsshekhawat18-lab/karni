"""``{% karni_form "<name>" %}``: a public form, with or without JavaScript.

``{% load karni_site %}`` (or ``{% load karni_forms %}``) gives the tag::

    {% karni_form "contact" %}
    {% karni_form "contact" classes="bootstrap" button="Send message" %}
    {% karni_form "booking" rows="name,email|day,service" widgets="service: radios"
       field_class="field" row_class="form-row" button_class="btn btn-primary" %}

It renders the fields a visitor fills (the writable fields of the form
viewset's create serializer) with labels, required marks and limits, the
CSRF token, the viewset's honeypot field and ``karni_site/forms.js``. The
form posts to ``karni_site:form``, which works without JavaScript; the
script submits in place. See :mod:`karni_site.forms` for how the name is
found and :mod:`karni_site.form_views` for what a submission does.

Arguments (every one optional, each a string or a variable):

* ``fields="name,email,message"``: which fields, in this order.
* ``rows="name,email|phone,company"``: fields that share a row element.
* ``labels="name: Your name"``, ``placeholders="email: you@example.com"``,
  ``widgets="topic: radios"`` (input, textarea, select, radios, checkboxes).
* ``row_classes="message: field full | notes: field full"``: the whole class of one
  field's element, as the design gives it (the field's ``field_class`` and the
  row's ``column_class`` are not added to it).
* ``before``, ``before_button``, ``after``: markup the design has inside its form
  besides the fields, such as a consent note: above the fields, above the
  button, below the button. A string written in the template is HTML as it is
  (write attributes in single quotes), a variable is escaped.
* ``attrs="message: rows=4 | guests: min=1 max=8"``: attributes of a field's
  control as the design sets them (rows, cols, min, max, step, pattern,
  size, inputmode, autocomplete), single quotes around a value with spaces.
* ``button``, and the texts ``success``, ``invalid``, ``throttled``,
  ``refused``, ``failed``, ``choose``, ``unconfirmed`` (the captcha's answer
  was missing or refused).
* ``privacy="... {privacy policy}."``: the privacy line under the button, the
  words in braces linked to the privacy page (``KARNI_SITE_PRIVACY_URL``).
  ``privacy="off"`` leaves the line out of this form.
* ``next="/thanks/"``: the page to go to once sent (default: this page).
* ``id``: the form's id (default ``karni-form-<name>``).
* ``classes="bootstrap"``: a preset of class names, and ``<part>_class`` for
  each part (``form_class``, ``row_class``, ``column_class``, ``field_class``,
  ``label_class``, ``input_class``, ``select_class``, ``check_class``,
  ``check_input_class``, ``check_label_class``, ``invalid_class``,
  ``error_class``, ``help_class``, ``message_class``, ``success_class``,
  ``failure_class``, ``button_class``, ``actions_class`` (an element around the
  button, none by default), ``required_class``, ``privacy_class``,
  ``captcha_class``).
* ``template``: another template for the whole form.
* ``editable="contact.enquiry"``: the labels, the placeholders, the button
  and the sent message become editable blocks under that key
  (``contact.enquiry.email.label``, ``contact.enquiry.button``), with the
  texts above as their defaults, and the privacy line is the block
  ``<key>.privacy``. The client changes them in the admin's Page content.

With ``KARNI_SITE_CAPTCHA`` set, every form shows the captcha's widget above
its button (:mod:`karni_site.captcha`).

``{% karni_gift "donation" amounts="25,50,100" other_ways="website:ways" %}``
is a gift form (:mod:`karni_site.gifts`): the same options, and the preset
``amounts``, the chosen ``amount``, the ``symbol``, the ``frequencies`` shown
(``"once: One-time | monthly: Monthly"``), the page of the
``other_ways`` to give, the planner's texts (``frequency_label``,
``amounts_label``, ``summary``, ``supporting``, ``frequency_summary``,
``soon``, ``other_ways_label``... see :data:`karni_site.gifts.GIFT_MESSAGES`) and the
class of each part of the planner (``frequency_class``,
``frequency_button_class``, ``amounts_class``, ``amount_button_class``,
``chosen_class``, ``group_label_class``, ``summary_class``,
``summary_label_class``, ``summary_amount_class``, ``soon_class``).

Override / escape hatch: the settings ``KARNI_SITE_FORM_CLASSES``,
``KARNI_SITE_FORM_PRESETS``, ``KARNI_SITE_FORM_MESSAGES``,
``KARNI_SITE_FORM_TEMPLATE`` and ``KARNI_SITE_FORM_SCRIPT``. The templates
``karni_site/forms/form.html`` and ``karni_site/forms/field.html`` (or
``karni_site/forms/<form>/<field>.html`` for one field). And
``KARNI_SITE_FORM_CLASS`` for the code.
"""

from __future__ import annotations

from typing import Any, Final

from django import template
from django.template.base import FilterExpression, Node, Parser, Token, kwarg_re
from django.template.context import Context
from django.utils.safestring import SafeString, mark_safe
from karni.errorcodes import docs_url

from karni_site.forms import CLASS_KEYS, MESSAGE_KEYS, resolve_form
from karni_site.gifts import GIFT_CLASS_KEYS, GIFT_MESSAGE_KEYS, resolve_gift

__all__ = [
    "GIFT_OPTIONS",
    "OPTIONS",
    "KarniFormNode",
    "KarniGiftNode",
    "do_karni_form",
    "do_karni_gift",
    "register",
]

register = template.Library()

SYNTAX_CODE: Final = "SITE021"

#: Every argument ``{% karni_form %}`` takes.
OPTIONS: Final[frozenset[str]] = frozenset(
    {
        "fields",
        "rows",
        "labels",
        "placeholders",
        "widgets",
        "row_classes",
        "before",
        "before_button",
        "after",
        "attrs",
        "next",
        "id",
        "classes",
        "template",
        "editable",
        *MESSAGE_KEYS,
        *(f"{key}_class" for key in CLASS_KEYS),
    }
)


#: Every argument ``{% karni_gift %}`` takes: the form's, and the planner's own.
GIFT_OPTIONS: Final[frozenset[str]] = OPTIONS | frozenset(
    {
        "amounts",
        "amount",
        "symbol",
        "other_ways",
        "frequencies",
        *GIFT_MESSAGE_KEYS,
        *(f"{key}_class" for key in GIFT_CLASS_KEYS),
    }
)


def _syntax_error(message: str) -> template.TemplateSyntaxError:
    return template.TemplateSyntaxError(f"{SYNTAX_CODE}: {message} See {docs_url(SYNTAX_CODE)}")


class KarniFormNode(Node):
    def __init__(self, name: FilterExpression, options: dict[str, FilterExpression]) -> None:
        self.name = name
        self.options = options

    def render(self, context: Context) -> SafeString:
        request = getattr(context, "request", None)
        if request is None:
            request = context.get("request")
        name = str(self.name.resolve(context))
        options: dict[str, Any] = {
            key: value.resolve(context) for key, value in self.options.items()
        }
        form = resolve_form(name)
        return mark_safe(form.render(request, options))  # noqa: S308 - rendered by a template


class KarniGiftNode(KarniFormNode):
    def render(self, context: Context) -> SafeString:
        request = getattr(context, "request", None)
        if request is None:
            request = context.get("request")
        name = str(self.name.resolve(context))
        options: dict[str, Any] = {
            key: value.resolve(context) for key, value in self.options.items()
        }
        form = resolve_gift(name)
        return mark_safe(form.render(request, options))  # noqa: S308 - rendered by a template


def _options(
    parser: Parser, token: Token, tag: str, known: frozenset[str]
) -> tuple[FilterExpression, dict[str, FilterExpression]]:
    bits = token.split_contents()
    if len(bits) < 2:
        raise _syntax_error(
            f"{{% {tag} %}} needs the form's name, for example {{% {tag} "
            f'"{"donation" if tag == "karni_gift" else "contact"}" %}}.'
        )
    options: dict[str, FilterExpression] = {}
    for bit in bits[2:]:
        match = kwarg_re.match(bit)
        key = match.group(1) if match else None
        if not key or key not in known:
            raise _syntax_error(
                f'{{% {tag} %}} does not take {bit!r}. Write option="value" with one of: '
                f"{', '.join(sorted(known))}."
            )
        if key in options:
            raise _syntax_error(f"{{% {tag} %}} got {key} twice.")
        options[key] = parser.compile_filter(match.group(2))
    return parser.compile_filter(bits[1]), options


@register.tag("karni_form")
def do_karni_form(parser: Parser, token: Token) -> KarniFormNode:
    """``{% karni_form "<name>" option="value" ... %}``."""
    return KarniFormNode(*_options(parser, token, "karni_form", OPTIONS))


@register.tag("karni_gift")
def do_karni_gift(parser: Parser, token: Token) -> KarniGiftNode:
    """``{% karni_gift "<name>" option="value" ... %}``: a gift form (:mod:`karni_site.gifts`)."""
    return KarniGiftNode(*_options(parser, token, "karni_gift", GIFT_OPTIONS))
