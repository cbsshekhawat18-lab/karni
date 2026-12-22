# karni-payments

Payments for Karni: hosted checkout, refunds and signature-verified webhooks for Stripe and Razorpay, with a test provider for CI.

[![PyPI](https://img.shields.io/pypi/v/karni-payments)](https://pypi.org/project/karni-payments/) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](https://github.com/cbsshekhawat18-lab/karni/blob/main/LICENSE) [![Docs](https://img.shields.io/badge/docs-online-FB5D08)](https://cbsshekhawat18-lab.github.io/karni/modules/#modules-in-this-repository)

Stripe works through Checkout Sessions and Razorpay through Payment Links. An in-memory test provider runs in CI with no account.

```bash
karni add payments        # wires dependency + INSTALLED_APPS + agent guidance
pip install "karni-payments[stripe]"    # or [razorpay]
```

One line of project wiring (the viewsets ride Karni's auto-router):

```python
# config/urls.py
(path("payments/", include("karni_payments.urls")),)  # the webhook endpoint
```

then `make migrate`. Register `https://<host>/payments/webhook/stripe/` (or
`.../razorpay/`) at the provider.

## What you get

- **Models** (all on `karni.models.BaseModel`): `Payment`, `Refund`,
  `WebhookEvent` (the `(provider, event_id)` dedupe record). The admin is
  derived through `AdminMeta`, with no `admin.py`.
- **Role**: `payments-admin` is declared by the module (the `karni.roles` entry
  point), so `karni migrate` creates it and a project writes nothing in
  `KARNI_ROLES`. Give a person the role to let them refund.
- **API** (auto-routed, authenticated only):
  - `GET /api/payments/`: owner-scoped. The `payments-admin` role sees all.
  - `POST /api/payments/checkout/`: create a pending payment + provider
    session, then redirect the customer to the returned `url`.
  - `POST /api/payments/{id}/refund/`: requires the `payments-admin` role.
    Omit `amount` to refund the full unrefunded remainder.
  - `GET /api/refunds/`: `payments-admin` only.
  - Writes to the resources themselves answer 405: state belongs to webhooks.
- **Webhooks**: `POST /payments/webhook/<provider>/` verifies the signature
  (400 + warning log on failure, nothing persisted), dedupes on
  `(provider, event_id)` and hands processing to a Celery task
  (`process_webhook_event`: row lock + monotonic state machine +
  `processed_at` stamp in one transaction, and 3 retries with backoff). Nothing
  state-changing runs in the request cycle.
- **Services** (`karni_payments.services`): the only module project code
  should call. It holds `create_checkout`, `create_refund` (lock-validated
  against the unrefunded remainder, so over-refunds are impossible) and
  `apply_event`.

## Settings (via the `karni.settings` fragment, all overridable)

| Setting (env var of the same name)  | Default | Meaning |
| --- | --- | --- |
| `KARNI_PAYMENTS_PROVIDER` | `"stripe"` | `"stripe"`, `"razorpay"`, `"test"` or a dotted path to your own `PaymentProvider` subclass. The environment variable wins over a value in `settings.py` or karni.yaml (`FROM_ENVIRONMENT`), so `.env` switches a local try to `test` |
| `KARNI_PAYMENTS_CURRENCY` | `"usd"` | default checkout currency |
| `KARNI_PAYMENTS_CHECKOUT_VALIDATOR` | pass-through | dotted path called with `(user=, amount=, currency=, metadata=)` **before** a Payment exists. Set it, and never trust client amounts |
| `KARNI_PAYMENTS_EVENT_HANDLER` | `karni_payments.services.apply_event` | dotted path the webhook task calls (the state-machine escape hatch) |
| `KARNI_PAYMENTS_ALLOWED_REDIRECTS` | `[]` | extra origins allowed for checkout redirect URLs (on top of `KARNI_FRONTEND_URL`) |
| `KARNI_PAYMENTS_TEST_CHECKOUT_PAGE` | `None` | the test provider's checkout page. `None` serves it while `DEBUG` is on, `True` always, `False` never |
| `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` | `""` | validated lazily at provider use |
| `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` / `RAZORPAY_WEBHOOK_SECRET` | `""` | validated lazily at provider use |

## Semantics worth knowing

- **Monotonic state**: `pending → processing → succeeded →
  partially_refunded → refunded`. `failed`/`canceled` are terminal. Events
  that would regress a status are recorded as a `no-op:` note on the
  `WebhookEvent` and count as processed. Expired checkout sessions map to
  `canceled`.
- **Zero-decimal currencies** (JPY, KRW, …) are handled by
  `providers.base.to_minor_units` / `from_minor_units`. Currencies with 3
  decimals (BHD, KWD, …) are unsupported in v0.1 and raise.
- A provider failure during checkout marks the Payment `failed` before
  re-raising. Abandoned pending payments are not reaped in v0.1, so expire
  them yourself if you need to (sessions that expire at the provider arrive
  as webhook events and cancel the payment).
- Razorpay webhooks take their event id from the `X-Razorpay-Event-Id`
  header. Payment Links have a single `callback_url`, so `cancel_url` is
  unused there.

## Repeating payments, readiness and the way back (experimental)

`services.create_checkout(user, amount=..., currency=..., success_url=...,
cancel_url=..., interval="month", description="Donation: Warm meals")`:

- `interval` (`day`, `week`, `month`, `year`, blank for one payment, stored on
  `Payment.interval`) opens a subscription. Stripe gets a Checkout Session in
  `subscription` mode with a recurring price. Each later charge (Stripe's
  `invoice.paid` with `billing_reason: subscription_cycle`) becomes a new
  `succeeded` Payment beside the first: the same user, currency, interval and
  metadata, `metadata["renewal_of"]` naming the first payment, and
  `payment_status_changed` sent as for any payment that went through. A
  charge recorded already changes nothing. A provider without repeating
  payments (Razorpay here) refuses an interval with `PAY010` before any row
  exists.
- `description` is the product's name on the provider's page (default
  `Payment <id>`).
- `success_url` and `cancel_url` may go back to the site's own address:
  `KARNI_SITE_URL` and the origin of the request that opens the checkout are
  allowed next to `KARNI_PAYMENTS_ALLOWED_REDIRECT_HOSTS`.

`get_provider().ready()` says whether a payment can be taken now, without
calling the provider: Stripe needs both keys and the `stripe` SDK
(`karni-payments[stripe]`, which `karni build` adds for `provider: stripe` in
karni.yaml), Razorpay its three keys and its SDK, and the test provider its
checkout page. A page that offers to pay reads it (karni-site's
`{% karni_gift %}` shows its coming-soon state while it is false).

## Signals (experimental)

`karni_payments.events` sends Django signals any app can receive in its
`listeners.py`, so an order, a booking or an enrolment reacts to its payment
without reading the webhook:

- `payment_status_changed` (`payment`, `source`, `target`): a payment moved,
  for example from `pending` to `succeeded`, `failed` or `refunded`.
- `refund_created` (`refund`, `payment`): `create_refund` asked the provider.
- `refund_status_changed` (`refund`, `payment`, `source`, `target`): a refund
  went through or failed.

They are sent by the webhook state machine inside its transaction: a
receiver that raises undoes the change, and the webhook task retries. A
project that replaces the state machine sends them with
`karni_payments.events.announce(row, source)`.

## Trying a checkout in the browser

With `KARNI_PAYMENTS_PROVIDER = "test"` and `DEBUG` on, a checkout started in
a request points at `/payments/test-checkout/<session>/` on that host
instead of a provider: a page with the amount, **Pay** and **Decline**. A
choice is applied the way the provider's webhook would be (a signed test
event through `KARNI_PAYMENTS_EVENT_HANDLER`, at once), then the page sends
the person to the checkout's `success_url` or `cancel_url`. No money moves.
Session ids never repeat one a stored payment has, so a development server
that restarts keeps working. Replace the template
`karni_payments/test_checkout.html` to change the page.

## Testing your project

Set `KARNI_PAYMENTS_PROVIDER = "test"` in test settings:
`TestProvider` is in-memory and deterministic (`test_cs_1`, `test_re_1`, …),
and `TestProvider.build_webhook({...})` returns a correctly signed
`(body, headers)` pair for driving the full webhook pipeline. Call
`TestProvider.reset()` between tests.

## Development

```bash
pip install -e . --group dev
python -m pytest        # standalone suite (sqlite + eager Celery + TestProvider)
ruff check . && ruff format --check .
```

This module is also the reference implementation of the Karni module
contract. See `docs/modules.md` in the Karni repo.

## Links

- The module in the docs: <https://cbsshekhawat18-lab.github.io/karni/modules/#modules-in-this-repository>
- The module contract it is the reference for: <https://cbsshekhawat18-lab.github.io/karni/modules/>
- React components: <https://www.npmjs.com/package/@karni/payments-ui>
- Karni, the framework this package is part of: <https://github.com/cbsshekhawat18-lab/karni>
- Changelog: <https://github.com/cbsshekhawat18-lab/karni/blob/main/CHANGELOG.md>
- Issues: <https://github.com/cbsshekhawat18-lab/karni/issues>
- License: Apache-2.0. karni-payments is released with every other Karni package, at one version.
