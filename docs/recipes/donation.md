---
description: "The donation recipe: a site's gift page with a design's gift planner, one-time or monthly gifts to a program paid through Stripe, receipts with the EIN, and the gifts in the staff inbox."
---

# Recipe: donation

!!! warning "Experimental"
    Recipes are [experimental](../stability.md#experimental-names). See
    [recipes](index.md).

A public site that takes gifts: one-time or monthly, to a program or to where
the need is greatest, with preset amounts and the donor's own, and the choice
to stay anonymous. The donor pays on Stripe's page, the signed webhook marks
the gift paid and sends the receipt with the organization's EIN, and staff
read every gift in the admin. Until the payment keys are set, the page says
that online giving is coming soon and links to the other ways to give.

```sh
karni new "Harbour Community Trust" --recipe donation
```

The project is kind `site` ([a site project](../public-site.md#start-a-site-project)): the gift page is a Django
template on [karni-site](../public-site.md), and the staff app is there for
staff.

## Entities and roles

The app `giving`:

| Entity | Fields | Who reads, who writes |
|---|---|---|
| Program | name, description, active, position | anyone reads, staff write |
| Donation | frequency (`once`, `monthly`), program, amount (`money`, in `app.currency`), first_name, last_name, email, anonymous, status (`state`), payment, renewal_of, receipt_sent_at, notes | anyone creates, staff read and write |

A gift's status moves `pending > paid`, `pending > failed`, `paid > thanked`,
`paid > refunded` and `thanked > refunded`, each move in its change history.
Visitors never see or set `status`, `payment`, `renewal_of`,
`receipt_sent_at` and `notes` (`field_roles` in `giving/models.py`), so a
visitor cannot post a gift as paid. A gift only goes to an active program,
or to none (where it is needed most).

Roles: `staff` (a system role, everything), `giving-staff` (the gifts, the
programs, the payments and the Giving settings) and karni-site's `editor`.
Nobody signs up: staff give each account its role.

## The gift page

`/give/` (`giving/templates/giving/give.html`) puts the gift planner in the
page with [`{% karni_gift "donation" %}`](../public-site.md#gift-forms): the
frequency buttons, the preset amounts, the donor's own amount, the program,
the name in a row, the email, the anonymous box and the summary. Every
option keeps a design's own markup, as `{% karni_form %}` does. The texts
are blocks staff edit in the admin (`editable="give.gift"`), the preset
amounts among them.

1. The donor fills the planner and presses the button. The form posts to
   karni-site, which saves the gift through the API's public create (the
   rate limit, the honeypot and the validation are the API's) and opens a
   Stripe Checkout Session for it: `payment` mode for a one-time gift,
   `subscription` mode with a monthly price for a monthly one. The
   product's name is `Donation: <program>`.
2. The donor pays on Stripe's page and comes back to `/give/?sent=donation`,
   which thanks them. Coming back is not a payment.
3. Stripe's webhook, verified with `STRIPE_WEBHOOK_SECRET`, marks the
   payment succeeded. `giving/listeners.py` moves the gift to `paid` and
   sends the receipt once (a second delivery of the event sends nothing).
4. Each later month, Stripe's `invoice.paid` for the subscription
   (`billing_reason: subscription_cycle`) records a new payment, and the
   listener a new gift that names the first one (`renewal_of`), paid, with
   its own receipt.

A failed or abandoned payment moves the gift to `failed`, and a full refund
to `refunded`.

**Until the keys are set.** While `STRIPE_SECRET_KEY` or
`STRIPE_WEBHOOK_SECRET` is missing, the tag renders the coming-soon state in
place of the planner: "Online giving is coming soon", and a link to
`/give/other-ways/` (`other_ways="giving:other_ways"`). It renders no button,
and the form view refuses a gift with 403. To try a gift locally, set
`modules.payments.provider: test` in karni.yaml and run `karni build`: with
`DEBUG` on, the test provider's own page stands in for Stripe's (Pay or
Decline), and its answer goes through the same listener.

## The receipt

`giving.receipt` (`giving/messages.py`, templates under
`giving/templates/giving/email/`, text and HTML) names the organization
(Settings, Details: the legal name, else the name), its EIN, the amount, the
date, the program, the frequency and a receipt number, and ends with the
receipt's closing line. Staff rewrite it in Settings, Emails with the merge
fields it declares, and switch it off there.

Settings, Giving (`giving/preferences.py`, changed by `giving-staff`) has:

| Setting | What |
|---|---|
| `ein` | the organization's EIN, written `12-3456789`. Any other form is refused. Empty: the receipt shows Settings, Details' tax number instead, as "Tax number" |
| `receipt_note` | the receipt's closing line (default: "No goods or services were provided in exchange for this gift.") |

The gift page's tax box shows the same name and number.

## The inbox

Staff read the gifts in the admin (Giving, Donations): newest first,
filtered by status, frequency, program and the anonymous box, searched by
name and email. The staff app has the same list and each gift's page, and
its home counts the paid gifts not thanked yet.

## Modules and settings

- `payments` (karni-payments) with `provider: stripe`. Its currency follows
  `app.currency` (`USD`). The build writes the dependency as
  `karni-payments[stripe]`, the extra with the Stripe SDK. Without the SDK the
  page stays in its coming-soon state, keys or not.
- `preferences` (core, required): Settings, Giving above.
- `site` (karni-site), with the `editor` role for the people who only change
  the site's words and pictures.

Pages: the gift page and the other ways to give (Django templates), and in
the staff app the dashboard, the gifts (list, detail) and the programs
(list, form). Demo data: 4 programs and 30 gifts in every state, with their
test payments and some monthly charges. No receipt goes out while the demo
is made.

## Domain code

277 lines beyond what `karni build` writes in the same files:

- `giving/models.py`: the staff-only fields (`field_roles`) and the admin
  inbox (`AdminMeta`).
- `giving/viewsets.py`: a gift goes to an active program.
- `giving/services.py` and `giving/listeners.py`: the gift follows its
  payment (`payment_status_changed`): paid, a monthly charge, failed,
  refunded, and the receipt sent once.
- `giving/messages.py`, `giving/preferences.py` and the email templates: the
  receipt and its settings.
- `giving/views.py`, `giving/urls.py` and the two pages: the gift page and
  the other ways to give, included in `config/urls.py` by the first build
  (`urls` in recipe.toml).
- `giving/tests/test_giving.py`: the planner, the coming-soon state, the
  EIN's check, a gift paid by the webhook with its receipt, a declined one,
  the staff-only fields, a monthly gift through Stripe (a stand-in for the
  SDK that checks the webhook's signature as Stripe documents it, invented
  keys, no network) with its later charge, and the admin inbox.
- `giving/seeds.py` and `giving/tests/test_seeds.py`: the demo data, the
  same for one seed.

## What people usually change

| Change | Where |
|---|---|
| the programs a gift can support | Programs in the admin or the staff app |
| the preset amounts and the texts | the blocks under `give.gift` in the admin, or `amounts=` and the labels in `give.html` |
| the design's gift planner | move `{% karni_gift %}` into the design's page with its classes ([gift forms](../public-site.md#gift-forms)) |
| the provider and the currency | `modules.payments: {provider: razorpay}` and `app.currency` in karni.yaml (Razorpay has no monthly gifts here: leave the `monthly` choice out) |
| the EIN and the receipt's closing line | Settings, Giving |
| the gift states | `apps.giving.entities.Donation.fields.status` (keep `pending`, `paid`, `failed` and `refunded`: the listener moves gifts to them) |

Then run `karni build` for a change in karni.yaml.
