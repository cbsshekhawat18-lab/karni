---
description: "karni.admin: every model gets a derived django-unfold admin with columns, filters, search and autocompletes, and how to override any part of it."
---

# karni.admin

No project writes `admin.py` for routine models. When Django starts,
`karni.admin` autodiscovers every unregistered concrete model and registers a
derived admin on a django-unfold UI. A model with zero admin code appears
fully configured, with sensible columns, filters, search, date drilldown and
audit fields read-only.

Scope note (v0.1): third-party apps that register their own admins
(django-celery-beat/results, SimpleJWT's token blacklist, `auth.Group`, …)
keep their stock admin classes, because autodiscovery never re-registers an
existing admin. A re-registration pass that restyles those is future work.

## The screens

The admin is made for the people who run an app day to day. Every model gets
the same few screens, with clear buttons that show only when the user's
permissions allow them. The sections below describe what each screen holds.

### The home page and the guide

The home page lists the sections and models the user may open, in the side
menu's groups when `KARNI_ADMIN_MENU` is set ([the side
menu](#the-side-menu)). Above the list sits a **Getting started** panel with
three parts: the first steps (add your first record, invite a user, set roles,
each with a link when the user may do it), a list of what each section is for
(the one-line help of its models, below), and links to these docs. The panel
has a **Dismiss** button. It stays dismissed for that user only, and the user
menu (the name at the bottom of the sidebar) has **Show the getting started
guide** to bring it back. The dismissal is one row in the
`karni_admin_guidedismissal` table, so run `migrate` after upgrading.
`KARNI_ADMIN_GUIDE = False` removes the panel and the menu entry.

*Add your first record* links the first model of the project's own apps that
the user may add to, in the order of the home page. An app is the project's
own when its code lives in the project folder (`BASE_DIR`) and not among the
installed packages, so Django's groups, a Karni module's pages and a
third-party app's tables are never the first record. A user who may add to
none of the project's models gets the step without a link. Only a project with
no model of its own links the first model the user may add to, whatever its
app. To name another first step, override the panel's template,
`karni_admin/includes/guide_panel.html` (`guide.steps` holds each step).

### The list of a model

- The top right has a primary **Add \<model\>** button, and **Import** beside
  it, both only for users who may add. A user who may not has neither.
- Under the page title is one line of help: `class Karni: help = "..."` on the
  model (the spec's `help:`), else nothing. The docstring is for developers and
  is never shown. Set
  `karni_help = "..."` (through `AdminMeta.extra`) to change it for the admin
  alone, or `""` to hide it.
- The search box and a **Filters** button sit above the rows. A model with soft
  delete has a **Deleted** filter (not deleted, deleted, all).
- Each row ends with an **Actions** column: **Edit** and **Delete** for users who
  may change and delete, **View** for a user who may only look, and **Restore**
  instead of both on a deleted row. Delete opens a confirmation that names the
  row. The buttons are named for their row (`Delete Note 1`) for screen
  readers. A read-only model (an external table, a history) shows **View** only.
  `karni_row_actions = False` removes the column, and `row_actions_column` is the
  hook to draw other buttons.
- The columns are at most six: the name or title first, then the key fields in
  declaration order, then the updated time. Set `AdminMeta.list_display` to
  choose them.
- A list with no rows shows **No \<models\> yet.**, one sentence, and the Add
  and Import buttons. A search or filter that finds nothing shows **No
  \<models\> match these filters** with a button that clears them.
- A bar at the bottom of every list says `Showing 1 to 25 of 312 notes`, with
  previous and next, page numbers with gaps (`1 2 3 ... 13`) and the page size
  (25, 50 or 100, kept in the URL as `?per_page=`). One page shows the count and
  no page links. The default is `KARNI_ADMIN_PER_PAGE` (25), one model's is
  `AdminMeta.per_page` (or `list_per_page` on an admin class), and the offered
  sizes are `karni_per_page_choices`. On PostgreSQL a table above
  `KARNI_ADMIN_COUNT_ESTIMATE_ABOVE` rows (100000, `0` always counts) shows the
  planner's estimate, said as "about", instead of a `COUNT` on every page.
- Active filters are chips above the table, each with a remove button, and
  **Clear all** when there are several. A search shows its term, `12 results for
  "paper"`, and a clear button.
- A list always has an order, so pages never shuffle: `AdminMeta.ordering`, the
  model's `Meta.ordering`, else newest updated first, newest created, then the
  newest key (`get_ordering` is the hook). A sortable column shows an arrow on
  hover, and the sorted one its direction. The header row stays in view while
  the rows scroll, and the Actions heading sits over its buttons.
- A model without its own `verbose_name_plural` shows a correct English plural
  (Categories, Entries, Log entries) in the menu, the home page and titles. Its
  `Meta` is not changed, so no migration comes of it, and a plural the model
  declares always wins.

### Bulk actions

Tick rows (or the box in the header for the whole page) and pick an action.
After the header box, **Select all 312 notes** extends the selection to every
row of the list, filters and search included, and each action below honours it.
Each action checks the user's permission, writes an admin log entry per row,
and replaces the API response cache tokens once when it ends.

| Action | For | What it does |
|---|---|---|
| Delete selected | users who may delete | A confirmation shows the count and the first ten rows, then deletes. A model with soft delete moves the rows to Deleted, keeps the rows that refer to them (a `PROTECT` foreign key does not block it), and the page says they can be restored |
| Restore selected | soft-delete models, users who may change | Restores the selected deleted rows, one `restore()` each (open the **Deleted** filter to select them) |
| Edit selected | users who may change | A form lists the fields the user may change. Tick **Change** beside each field to set, give one value, confirm. Every selected row is saved one by one in one transaction |
| Export selected as CSV or XLSX | users who may view | Karni's export of the selection, columns the user may see |
| Hard delete selected | superusers | Real deletion, after a confirmation (soft-delete models) |

**Edit selected** saves each row with `obj.save()`, never `QuerySet.update()`, so
signals, `updated_at` and the change history ([audit](change-history.md)) work as
for a single edit. If one row fails validation or a listener refuses it, no
row changes and the page shows which row and why. Each row has to be inside
the user's `change` scope. A field the user may not change or see
(`Karni.field_roles`, `readonly_fields`) is not offered, and neither are the
primary key, unique fields, many-to-many, file and image fields, lifecycle
states (each row's legal moves differ), JSON fields and the audit fields.
At most `KARNI_ADMIN_BULK_EDIT_MAX` rows (default 500) at a time. A bigger
selection, including a select-across one, gets a message to narrow the list, and
nothing changes.
`karni_bulk_edit = False` removes the action and `bulk_editable_fields` is the
hook to offer fewer or more fields.

### The form of a model

- One line of help sits above the form, as on the list.
- Fields show their help text under them, not on hover.
- Technical fields (the id, `created_at`, `updated_at`, `deleted_at`, who
  created and changed the row, any field the form cannot edit) are not in the
  form. On an existing row they come last in a collapsed, read-only **Details**
  section, and a new row shows no Details. `karni_details = False` keeps them
  in the form's own fieldsets, and an admin that declares `fieldsets` is left
  as written.
- A bar fixed to the bottom has **Save** (the primary button, first), **Save and
  add another**, **Save and continue editing**, **Cancel**, and **Delete** apart on
  the right. Each shows only when the user may use it, so a user who may only
  view gets **Cancel** alone.

## How registration works

`KarniAdminConfig.ready()` runs `karni.admin.autodiscover()` (disable with
`KARNI_ADMIN_AUTODISCOVER = False`). For each concrete model (proxies
included) it derives a `KarniModelAdmin` subclass and registers it on the
site named by `KARNI_ADMIN_SITE` (dotted path, default
`"django.contrib.admin.site"`). Skipped:

- Models already registered. Project `admin.py` files and third-party apps
  run first, so **explicit registration always wins**.
- Models matched by `KARNI_ADMIN_EXCLUDE`, which takes app labels or
  `app_label.ModelName` entries. The default is
  `["sessions", "contenttypes", "admin", "auth.Permission",
  "django_celery_results.ChordCounter"]` (env: comma list).
- Models whose `AdminMeta.exclude` is `True`.
- `AbstractBaseUser` subclasses, unless their `AdminMeta` sets
  `register = True`. The default user model is covered explicitly by
  `karni.accounts`' `KarniUserAdmin` (see [docs/accounts.md](accounts.md)).

A second pass fills in `autocomplete_fields` for FK/M2M fields whose target
admin (on the same site) has search fields. `autodiscover()` is idempotent
and accepts `site=` for custom sites.

### App ordering

`karni_settings()` places `unfold` before `django.contrib.admin` (validation
enforces this even for a hand-written `INSTALLED_APPS`) and `karni.admin`
last. Every app's `admin.py` is imported before Karni derives anything, also
when `karni.admin` is listed before `django.contrib.admin`: Karni then runs
Django's admin autodiscovery itself first. Keep `karni.admin` last anyway. An
app listed *after* it whose `ready()` (not its `admin.py`)
registers admins will hit `AlreadyRegistered` against the auto-derived admin.
Either keep such apps before `karni.admin` or exclude their models via
`KARNI_ADMIN_EXCLUDE`. (`unfold.contrib.filters` is not installed in v0.1.
Adopting it for nicer FK filters is a noted follow-up.)

## What gets derived

Audit fields (`id`, `created_at`, `updated_at`, `deleted_at`), UUID pks and
password-named fields are skipped everywhere. Password-named fields are also
excluded from forms.

| attribute | rule | cap |
|---|---|---|
| `list_display` | Char/Slug/Email/URL/numeric/Boolean/Date(Time)/FK fields (never Text/JSON/File/Image/M2M) in declaration order with a field named `name`, `title`, `label`, `display_name`, `full_name` or `subject` first and `updated_at` last, falling back to `__str__` | `KARNI_ADMIN_LIST_DISPLAY_MAX` (6) |
| `list_filter` | booleans, choice fields, FKs (`RelatedOnlyFieldListFilter`), date/datetime | `KARNI_ADMIN_LIST_FILTER_MAX` (6) |
| `search_fields` | Char/Slug/Email/Text without choices | `KARNI_ADMIN_SEARCH_MAX` (5) |
| `date_hierarchy` | first declared non-audit date field, else `created_at` | none |
| `readonly_fields` | audit fields present on the model + `AdminMeta.read_only` (shown in the collapsed Details section) | none |
| `list_select_related` | FKs appearing in the derived `list_display` (no N+1 changelists) | none |
| `autocomplete_fields` | FK/M2M whose target admin has search fields (second pass) | none |
| `fieldsets` | `Karni.field_groups`: a fieldset per group, the form's fields in no group last under Other ([field groups](ui.md#field-groups-and-column-sets)). `derive_fieldsets` is the hook | none |

Each rule is a pure function in `karni.admin.derive` and a classmethod hook
on `KarniModelAdmin`. Override either one per project.

Documented v0.1 costs: `RelatedOnlyFieldListFilter` issues a DISTINCT
subquery per FK filter on the changelist, and the `created_at` fallback puts
a date drilldown on every `BaseModel` changelist. Trim with `AdminMeta` if a
table is huge.

## Per-model overrides: `AdminMeta`

The admin twin of `APIMeta`, declared on the model:

```python
class Invoice(BaseModel):
    ...
    class AdminMeta:
        list_display = ["number", "customer", "total"]
        list_filter = ["status"]
        search_fields = ["number"]
        read_only = ["total"]          # extends derived readonly_fields
        date_hierarchy = "issued_at"
        ordering = ["-issued_at"]
        per_page = 50                  # rows per page, else KARNI_ADMIN_PER_PAGE
        extra = {"list_per_page": 25}  # any ModelAdmin attrs, applied last
```

Other recognized attrs are `exclude = True` (skip registration),
`inline_on = "fk_field"`, `can_add`, `can_delete` and `mixins` (below), and
`register = True` (opt an `AbstractBaseUser` subclass in). `inline_on` goes
on the child side and
generates a `TabularInline` on the parent's admin. A list of FK names is
allowed, and the child stays registered on its own too. A tabular inline
names its columns only in the table head, so Karni gives each input of its
rows an `aria-label` with the column's name
(`karni.admin.inlines.label_tabular_fields`, which `KarniInlineMixin` calls
for a tabular inline of your own too). `extra` is the catch-all escape hatch:
it takes anything a `ModelAdmin` accepts, functions included (they become
methods of the admin). `inlines` in `extra` replaces the ones `inline_on`
declares.

Precedence: an admin registered by hand (project `admin.py`) is used instead
of the derived one. Within any Karni admin, what its class sets (or a parent
class or mixin of it) > `AdminMeta` > derived defaults.

### A simple admin for a team

!!! warning "Experimental"
    `AdminMeta.simple` is [experimental](stability.md#experimental-names).

For content a non-technical team edits, `AdminMeta.simple = True` keeps the
list plain: no date drill-down, no import or export, and rows sorted by
dragging the `position` column (which is then hidden). It sets
`date_hierarchy = None`, `karni_transfer = False`, `ordering_field =
"position"` and `hide_ordering_field = True`. Any option the same
`AdminMeta` sets (`date_hierarchy`, an entry of `extra`) wins. The model needs
a `position` field: inherit [`OrderedModel`](models.md#ordered-lists), which
also puts a new row last. `karni make model Name ... --admin simple` writes
the whole model.

### Rows the system makes: `can_add` and `can_delete`

For a model whose rows code makes (a table of translations, computed totals,
an import's results), switch adding or deleting off in the admin:

```python
class Translation(BaseModel):
    ...
    class AdminMeta:
        can_add = False     # no Add button, the add page is a 403, no import
        can_delete = False  # no Delete button, the delete page is a 403, no bulk delete
```

With `can_add = False` the list and the home page have no Add button, the
add page and *Save as new* answer 403 (Django's answer without the
permission), and the *Import* button and page are gone, since an import adds
rows. With `can_delete = False` the form and the list's rows have no Delete
button, the delete page answers 403, and *Delete selected* and *Hard delete
selected* are not offered. Changing a row, *Edit selected* and export stay.
The model's inlines follow too: no blank row to add from, and no delete box.
An admin registered by hand takes the two options like any other
(`karni_can_add` and `karni_can_delete` on the class, which a subclass may set
back to `True`).

This is not a permission. [Role grants](#who-may-open-a-page) and Django's
permissions say *who* may add or delete, and a superuser holds every grant.
`can_add` and `can_delete` say that *nobody* adds or deletes that model's rows
in the admin, superusers included, whatever the roles grant. They change the
admin only: the API follows the model's `access` declaration, and code still
creates and deletes rows.

### Adding behaviour: `AdminMeta.mixins`

To give the derived admin a method or a template of your own, list mixins on
the model instead of registering an admin by hand. Each entry is a dotted
path or a class. They go in front of the derived class, in the order written,
so their methods run first and reach Karni's through `super()`:

```python
# shop/models.py
class Invoice(BaseModel):
    ...
    class AdminMeta:
        list_display = ["number", "customer", "total"]
        mixins = ["shop.admin_mixins.TotalsPanel"]
```

```python
# shop/admin_mixins.py
class TotalsPanel:
    change_form_after_template = "shop/totals_panel.html"  # a block under the form

    def render_change_form(self, request, context, *args, **kwargs):
        context["totals"] = totals_for(kwargs.get("obj"))
        return super().render_change_form(request, context, *args, **kwargs)

    def save_model(self, request, obj, form, change):
        obj.recalculate()
        super().save_model(request, obj, form, change)
```

The rest of `AdminMeta` still applies, and an attribute the mixin sets wins
over it. A path that cannot be imported, an entry that is not a class, or
mixins whose bases cannot be combined stop startup with
[`E306`](errors.md#e306). Keep mixins in a module that registers no admin of
its own, such as `admin_mixins.py`. Mixins are for the derived admin: an
admin registered by hand names its mixins in its own bases.

### A subclass registered by hand

A `KarniModelAdmin` subclass you register yourself keeps the model's
configuration. It takes each `AdminMeta` option it does not set itself
(`list_display`, `per_page`, `read_only`, `extra`, ...) and the inlines other
models declare with `inline_on`, and derives the rest. Here the columns, the
rows per page and the inline of the invoice's lines still come from the
models:

```python
# shop/admin.py
from django.contrib import admin
from karni.admin import KarniModelAdmin
from shop.models import Invoice

@admin.register(Invoice)
class InvoiceAdmin(KarniModelAdmin):
    actions = ["send_reminder"]  # its own: wins over AdminMeta.extra

    @admin.action(description="Send a reminder")
    def send_reminder(self, request, queryset): ...
```

An attribute counts as set when the class, a parent class or a mixin of it
declares it. A class that sets `inlines` keeps exactly those, and
`self.derive_inlines(self.model)` gives the declared ones to add in
`get_inlines()`. The classmethods `admin_meta_options(model)` and
`derive_inlines(model)` are the hooks: return `{}` or `[]` to keep one admin
class off `AdminMeta` or `inline_on`.

## Who may open a page

A staff user opens a model's admin page for an action when they hold the
grant for it through a role (`app_label.model:<action>`, see
[roles as data](accounts.md#roles-as-data)), or Django's model permission
for it. The grants are the same data the API reads for `access = Granted()`,
so a role that may change orders through the API may change them in the
admin too, and no Django permission needs ticking:

```python
KARNI_ROLES = {
    "staff": {"name": "Staff", "system": True, "grants": {"*": "all"}},
    "front_desk": {"grants": {"clinic.appointment:*": "all", "clinic.patient:view": "all"}},
}
```

A person with staff status and the `front_desk` role sees Appointments and
Patients on the admin index, opens and changes appointments, and reads
patients. The index, the app pages and the sidebar list exactly the models
the user may open ([the side menu](#the-side-menu) may list fewer). Every
other page is a 403.

- Signing in to the admin still needs `is_staff` (Django's own rule). A
  role alone never opens the admin.
- Superusers hold every grant.
- Rows still follow the grant's scope (below), and a [veto](#vetoes) still
  refuses an action.
- A user without a grant for a model keeps Django's model permissions for
  it, as before.
- Inlines follow the same rule for the inline's model. Generated inlines
  have it, and `karni.admin.KarniInlineMixin` gives it to your own:
  `class LineInline(KarniInlineMixin, TabularInline)`.
- Only a superuser changes `is_superuser` and `user_permissions`, or edits
  or deletes a superuser's account, on `KarniUserAdmin`. A grant on the user
  model still lets its holder give roles to people, so grant
  `<user model>:change` only to someone trusted with every role.

`KARNI_ADMIN_GRANTS_OPEN_PAGES = False` restores the rule before 0.5.0:
only Django's model permissions open pages, and the grants decide the rows.
To keep one admin on Django's permissions, override `granted()`:

```python
class LedgerAdmin(KarniModelAdmin):
    def granted(self, request, action):
        return False  # Django's model permissions only, for this page
```

## The side menu

Without a setting, the side menu lists every app the user may open,
alphabetical, as the home page does. `KARNI_ADMIN_MENU` puts it in groups of
your own, in the order written:

```python
KARNI_ADMIN_MENU = [
    {"title": "Catalogue", "icon": "inventory_2", "items": ["shop"]},
    {"title": "Orders", "icon": "receipt_long", "items": ["sales.Order", "sales.Refund"]},
    {"title": "People", "icon": "group", "items": ["karni_accounts.User", "karni_accounts.Role"]},
]
```

- An item is an app label (every model of the app, in the home page's
  order), a model label (`app_label.ModelName`, in any case) or `"@project"`:
  every app whose code lives in the project folder, the rule the guide's
  first step uses. A model goes to the first group that names it by its own
  label, else to the first that names its app, else to the first
  `"@project"`.
- `icon` is optional, a [Material Symbols](https://fonts.google.com/icons)
  name shown on each entry of the group.
- Each user sees the entries they may open, the ones the home page lists for
  them: a role's grant ([who may open a page](#who-may-open-a-page)) or a
  Django permission. A group with none is left out.
- What the menu does not name is hidden, except from superusers, who keep the
  full list: the rest comes last, in a collapsed group *Other*, by app.
- The home page and the guide's *What each section is for* follow the menu:
  the same groups, in the same order, with the same entries the side menu
  shows that user. A superuser's *Other* there lists each entry as
  *App › Model*.
- `"@inbox"` stands for every model that declares
  [`Karni.dashboard`](models.md#the-staff-dashboard) (a form's messages from `karni make form`,
  a shop's orders), each with a badge: the number of its new rows (see
  [the simple admin](#the-simple-admin)). A model goes to the first
  `"@inbox"` before the first `"@project"`.
- An item may also be a mapping that names one model in plain words:
  `{"model": "karni_site.Block", "title": "Words & pictures on pages", "icon":
  "edit_note", "query": "kind__exact=text", "badge": True}`. `title` replaces
  the model's plural name in the menu, on the home page and as the heading of
  its list, `icon` the group's icon, `query` is added to the link, and `badge`
  shows the number of new rows.
- A label that names no installed app or model is the warning
  [`karni.W301`](errors.md#w301), and a group of the wrong shape stops
  startup with a message that says what is missing.

The menu decides what is listed, and the grants decide what a user may open.
Hiding an entry changes no permission: an entry the menu leaves out still
opens from its address (a bookmark, a link) for a user who may open it, as
before, and an entry the menu names stays hidden from a user who may not.

A site project starts with karni-site's menu. Its settings say
`KARNI_ADMIN_MENU = KARNI_SITE_ADMIN_MENU`: the project's apps (*Content*),
karni-site's pages (*Site*), then users and roles (*People*). Task results,
schedules, tokens and sign-in codes are not in it, so only superusers see
them. A site project made before 0.8.0 adds that line to get it.

`KARNI_ADMIN_MENU = None`, the default, keeps the list of every app, in the
side menu and on the home page. The menu is unfold's `UNFOLD["SIDEBAR"]`,
which `karni_settings()` sets to
`{"navigation": "karni.admin.menu.sidebar_navigation", ...}` (a function that
builds the groups for each request). A `SIDEBAR` of your own replaces it, the
home page then keeps its list of every app, and
[`karni.W302`](errors.md#w302) warns while `KARNI_ADMIN_MENU` is set as well.
An `app_list` passed in the index's `extra_context` wins over the groups.

## The simple admin

!!! warning "Experimental"
    `KARNI_ADMIN_SIMPLE`, karni-site's `KARNI_SITE_ADMIN_SIMPLE`, `karni add
    admin-simple` and `karni remove admin-simple`, the `"@inbox"` item and the
    mapping items of the side menu are new in 0.8.0 and may change. No
    project uses them yet.

The people who run a site day to day want the admin in their own words: what
is on the website, what came in, what to do next. `karni add admin-simple`
writes one dict at the end of `config/settings.py`, and that dict holds every
part:

```python
KARNI_ADMIN_SIMPLE = {
    **KARNI_SITE_ADMIN_SIMPLE,  # a site project: karni-site's menu, jobs, help, page names
    "sign_in": {"text": "Sign in to manage the website.", "picture": "website/img/team.jpg"},
}
```

| Key | What it sets | Default |
| --- | --- | --- |
| `menu` | The side menu: a [`KARNI_ADMIN_MENU`](#the-side-menu) value, which it replaces while it is set. | `KARNI_ADMIN_MENU` |
| `jobs` | The dashboard's big buttons: `{"title", "icon", "model", "action", "query"}` (`action` is `list` or `add`) or `{"title", "icon", "url"}`. A user sees the ones their rights open. | an "Add new" button per model of the project |
| `inbox` | The dashboard's cards: model labels, or `{"model", "title", "icon", "filter"}`. | every model with `Karni.dashboard` |
| `welcome` | `{"title", "text"}` above the jobs. | "Welcome to" the admin's header |
| `help` | Short lines under the cards. | none |
| `sign_in` | `{"title", "text", "picture", "quote"}` of the sign-in page. `picture` is a static path or a URL. | "Welcome back", unfold's `LOGIN` image |
| `add_label` | The words of every add button, `{name}` the model's name. | `"Add new {name}"` |
| `pages` | Page names for karni-site's blocks list: `{"get_involved": "Get involved"}`. | the key in words |
| `app_list` | `True` keeps the list of every section under the dashboard. | `False` |
| `date_drilldown` | `True` keeps the year and month row above lists. | `False` |

`KARNI_ADMIN_SIMPLE = True` is every default. What it changes:

- **The side menu** speaks plain words, and the inbox's entries show the
  number of new rows.
- **The home page** is a dashboard: a welcome, the jobs, a card per inbox model
  with the number of new rows and the newest four, and the help lines. It
  replaces the [Getting started panel](#the-home-page-and-the-guide).
- **The sign-in page** shows the admin's name, a welcome line and the picture
  beside unfold's own form on wide screens. It names the site only, never the
  tools it is built with.
- **Lists** carry the menu's plain name as their heading, with no year and
  month row above them, and **add buttons** say "Add new news story".
- **Colours** are the design tokens. A site project's `karni-theme.css`
  (`KARNI_THEME_CSS`, which `karni import design` writes from the design)
  sets them from the design's palette, so the admin wears the site's colours
  with no colour in the dict.

New rows of a model are the inbox entry's own `filter`, else the first state
its `Karni.dashboard` counts, when it counts by a `StateField` (a form's
`status` of `new`), else the rows of its last `new_days` days, else every row. Every count reads the model
admin's own rows, so a user counts only what the [row scope](#row-scope) lets
them see. A card's *Open the list* opens the list filtered the same way.

karni-site's `KARNI_SITE_ADMIN_SIMPLE` starts a site with *Website* (*Words &
pictures on pages*, *Menus*, *Page titles for Google*), *Inbox*, *Content*
(the project's own apps) and *Settings* (*Site details*, *Logins*), the jobs
"Change words on a page", "Replace a picture on a page", "Change the menus",
"Change page titles for Google" and "Update name, logo or email", and four
help lines. *Words & pictures on pages* then lists each block by what it shows
and the page it is on, by the page's name, filters by page name and by words
or pictures, hides the template key, and offers no delete (a page makes its
blocks again). *Site details* opens the project's own settings model when
`KARNI_SITE_SETTINGS_MODEL` names one.

A job or inbox entry that names no installed model is the warning
[`karni.W303`](errors.md#w303), an inbox `filter` its model cannot apply
[`karni.W304`](errors.md#w304), a menu label [`karni.W301`](errors.md#w301),
and a key or entry of the wrong shape stops startup with a message that says
what is wrong.

Escape hatches: leave any key out for its default, change any part in the
dict, set `KARNI_ADMIN_SIMPLE = None` (or run `karni remove admin-simple`) to
turn it off, or replace the templates
`karni_admin/includes/simple_dashboard.html` and
`karni_admin/sign_in_layout.html`. `karni explain KARNI_ADMIN_SIMPLE` prints
the keys.

## Row scope

The admin shows the rows the user's grants reach (ADR 0002, P2). That is the
same answer the API gives for `access = Granted()`. A grant or a Django
permission opens a page ([above](#who-may-open-a-page)). The roles' grants
(`KARNI_ROLES` → `RolePermission`, see [roles as data](accounts.md#roles-as-data))
decide which rows those pages show and accept:

- `get_queryset()` keeps only the rows the user's `view` grants reach, so the
  changelist, its search and list filters, the autocomplete endpoint and
  every action start from the same set. A branch manager sees their
  branch. A staff user with Django permissions but **no grant sees
  nothing**. Superusers hold every grant.
- `has_view_permission`, `has_change_permission` and `has_delete_permission`
  with an object also require the row to be inside the matching grant's
  scope, so a change-form URL for another scope's row is refused (and the
  changelist never offered it).
- FK and M2M widgets list only target rows the user may view, which is what
  the API's relation fields accept.

A soft-deleted row inside the scope stays reachable (the owner can restore
it). An admin that must show every row to whoever may open it opts out:

```python
class SupportConsoleAdmin(KarniModelAdmin):
    scope_exempt = True
    scope_exempt_reason = "support staff look up any customer's rows"
```

The reason is required (`E210` without it), and `karni check` prints every
exemption in the project on each run. Viewsets have the same switch
([Access control](api.md#access-control)). The one-line test that a role
cannot reach another scope's rows through the admin is
[`assert_isolated`](testing.md#isolation-the-test-people-forget).

## Field visibility

`Karni.field_roles` ([API reference](api.md#field-visibility)) applies to
the admin too. A field the staff user may not read is absent from the
changelist columns, the change form (fields and fieldsets), search, list
filters and sortable columns, and a changelist lookup on it (`?salary__gte=`)
is refused. A field they may read but not change is shown read-only. No
admin class needs to know. The hooks (`get_list_display`, `get_fields`,
`get_search_fields`, `get_sortable_by`, `get_readonly_fields`,
`lookup_allowed`, …) call `super()` and then drop what the user's roles do
not reach, so an explicit `AdminMeta` or subclass still works.

## Change history

A model that opts in with `class Karni: audit = True` gets its field-level
changes on the History tab of its change page, with the same visibility
rules applied. The tab shows date, user, action and each field's old → new,
above Django's own admin-action log. Each older version has **Restore this
version**, which shows what would change before it restores. See
[change history](change-history.md#restore-this-version).

## Permission matrix

Roles → **Permission matrix** is the screen that changes who may do what
without a deploy. It has roles across, models down, one scope selector per
action, bulk selectors per row and column, a confirmation diff before
anything is saved, and the matrix's own change history underneath. **Effective
permissions** (on the same changelist, and as a button on every user's change
page) answers "why can this person see this?". It lists every permission a
user holds, with the role that grants it and at which scope. Both pages are
gated on the grants (`karni_accounts.rolepermission:view` to look, `:change`
to edit) and work at tablet width. The rules, the guard rails and the API are
in [accounts](accounts.md#permission-matrix).

## The API cache screen

The admin index lists **Karni → API cache** (`<admin>/karni/api-cache/`), for
superusers only. It shows whether [response caching](api.md#response-caching)
is on, the cache backend and alias in use, how a clear works with that
backend (`delete_pattern` deletes the entries, otherwise the version tokens
are replaced), the daily flush `KARNI_API_CACHE_FLUSH` schedules, and every
routed resource with its TTL and the models it reads. **Clear everything**
drops every cached response, and **Clear** on a row drops one resource's.
The bulk actions of every changelist (delete selected, restore, your own)
invalidate the cache once per action, not once per row.

Override / escape hatch: subclass `karni.admin.cache.ApiCacheScreen` (its
`has_permission(request)` lets a role in) and call
`karni.admin.cache.install(site, screen=MyScreen)` from an `admin.py`. The
template is `karni_admin/api_cache.html`.

## Import and export

Every changelist has **Export selected as CSV / XLSX** and an **Import**
button. Export takes the selection, or every filtered row with "select all",
through the row scope and the role's field visibility. Import lets you
upload, map columns to fields, preview the dry run and commit, all on one
page, with progress for large files and a downloadable template.
`karni_transfer = False` on an admin class removes both. See
[import and export](import-export.md).

## Vetoes

The admin honours [`karni.vetoes`](api.md#vetoes) the way the API gate does.
`has_add_permission`, `has_change_permission` and `has_delete_permission`
also require that no registered veto refuses the action. `get_actions`
drops vetoed action names (`delete_selected`, `export_csv`, …) from the
menu, and the *Import* page refuses when `import` is vetoed.
`KarniAdminMixin.vetoed(request, action)` is the one call behind all of
them, so use it in a custom view. The `karni-impersonation` module registers
the veto that blocks dangerous actions while a support user acts as someone
else.

## External tables and views

!!! warning "Experimental"
    `KarniModelAdmin.is_read_only` is [experimental](stability.md#experimental-names).

An [external model](models.md#external-tables-views-and-a-second-database)
(`class Karni: external = True`) is registered like any other, with derived
columns, filters, search and row scope. Unless it declares `writable =
True`, its admin is read-only: no add, change or delete permission, so the
change view shows every field read-only, the bulk delete action and the
import page are gone, and the export actions stay. An inline of such a model
(`AdminMeta.inline_on`) shows its rows and changes none.
`KarniModelAdmin.is_read_only()` decides it: override it to make one admin
writable, or any admin read-only. A model on a second database
(`Karni.database`) is read and written there.

## Tree models

A [tree model](models.md#tree-models)'s changelist lists the rows in tree
order, a parent and then its branch, with the name indented by depth
(the `tree_label` column, first in the derived columns). Filters and search
still apply, and a row whose parent they leave out starts a branch. A list
sorted by a column is flat, and so is one with more than
`tree_changelist_max_rows` (10,000) rows. Set it to 0 on an admin to turn
tree order off.

The menu of [navigation from data](navigation.md) (`KARNI_NAVIGATION =
"db"`) is such a tree: *Navigation items* lists the entries in
tree order, and its *Menu preview* button shows the menu one user gets.

## Soft-deleted models in the admin

For `karni.models.SoftDeleteModel` subclasses the derived admin is
soft-delete aware:

- The changelist defaults to **alive rows only**, and the **Deleted** filter
  switches to only-deleted or everything. The change form can open deleted
  rows. The admin queryset lifts the `soft_delete` scope, and only that one
  (`objects.without("soft_delete", reason=...)`), so any other scope, such as
  a tenant, still applies.
- Django's built-in *delete selected* action stays and is **soft** on soft
  models (it is a real delete everywhere else). Extra actions: *restore
  selected*, and *hard delete selected*, which is superuser-only and routed
  through Django's usual confirmation page.
- Autocomplete responses only offer alive rows. FK fields pointing at a
  soft-delete model still validate rows that already reference a deleted
  object (the current value is kept in the field's queryset, and new choices
  stay alive-only).

Behavioural fine print (by design, see the `karni/models.py` docstrings):

- Soft deletes send **no** `pre_delete`/`post_delete` signals and do **not**
  cascade to related rows. Hard deletion is only ever the explicit
  `hard_delete()` / admin hard-delete action.
- A soft delete changes only the selected rows, so neither the row's Delete
  page nor *Delete selected* lists related rows or refuses a row that a
  `PROTECT` foreign key points from: they soft-delete it, as the API does, and
  say that the rows that refer to it are kept. *Hard delete selected* still
  lists what the cascade removes and refuses a row that `PROTECT` keeps. A row
  the user may not delete is refused on both.

## Languages

The admin lists the project's languages in its user menu on every page, so
every code in `LANGUAGES` must be one Django can describe: one of the codes of
`django.conf.locale.LANG_INFO`, or a regional code whose language is (`de-at`
is described as `de`). A code with a `locale/<code>/` folder passes Django's
own check even when it is not, and the first admin page then answers `500`
with `KeyError: 'Unknown language code fil.'`, whether or not
`UNFOLD["SHOW_LANGUAGES"]` is on. `karni.E971` finds it at startup instead,
once for each such code, with the entry to add to `settings.py`:

```python
from django.conf.locale import LANG_INFO

LANG_INFO.update(
    {
        "fil": {"bidi": False, "code": "fil", "name": "Filipino", "name_local": "Filipino"},
    }
)
```

`name` is the language's English name and `name_local` its own name, `bidi`
is `True` for a language written right to left, and `code` is the code in
`LANGUAGES`. The other fix is to take the code out of `LANGUAGES`. In a
project without `django.contrib.admin` only a template of the project that
lists the languages can fail, so the same finding is the warning
`karni.W971`.

## Theming

The admin, the welcome page and `@karni/ui` are one product: the same
colours, radius, spacing and font stack. They share one source, `@karni/ui`'s token stylesheet
(`packages/karni-ui/src/styles.css`, published as `@karni/ui/styles.css`).
The `karni` package ships a byte-for-byte copy of it as the static file
`karni/tokens.css`, and a test fails, printing the `cp` command, until a
change to the tokens is copied. Copying a file, rather than generating a
palette, keeps a single set of values: no build step, and nothing on the
Django side to keep in step by hand.

Unfold reads the `UNFOLD` setting. Karni's default:

- Sets the site title and header from `KARNI_ADMIN_TITLE` (env, default
  `"<PROJECT_NAME> admin"`).
- Loads `karni/tokens.css` and `karni/unfold-theme.css` through `STYLES`.
  The second file draws unfold with the tokens: `@karni/ui`'s system font
  stack instead of the Inter that unfold bundles, `--karni-space-unit` as
  unfold's spacing step, text on primary buttons in the primary-foreground
  colour, and on a touch screen (`pointer: coarse`) 44px sidebar rows,
  inputs, selects and save buttons.
- Points `COLORS["primary"]` and the text colours (`COLORS["font"]`) at the
  tokens (`var(--karni-color-primary)` and tints of it), so buttons, links,
  focus rings and the active sidebar entry are `@karni/ui`'s primary in both
  themes: near-black on light, near-white on dark.
- Sets `COLORS["base"]` to the same Tailwind gray the tokens use. Unfold picks
  different steps of this scale in light and dark mode, so it holds fixed
  values rather than `var()`s, written exactly as `tokens.css` writes them.
  The test pins each step to its token.
- Sets `BORDER_RADIUS` to `var(--karni-radius-md)`, the radius of
  `@karni/ui`'s buttons and inputs.
- Shows the admin in light mode only, with no light / dark switch (below).

The admin is light only. `UNFOLD["THEME"]` is `"light"`, so unfold shows no
switch on any page or on the login screen, and a browser in dark mode still gets
the light admin (no stylesheet follows the system scheme). There is no Karni
setting for it. A project that wants something else sets `UNFOLD["THEME"]`
itself and its value wins. `karni/admin-a11y.js`, loaded through
`UNFOLD["SCRIPTS"]`, adds the landmarks and the names unfold's pages lack for
screen readers.

The project's own brand comes from the file its staff app loads:
`frontend/src/karni-theme.css`, which `karni ui detect` writes. `KARNI_THEME_CSS`
names it, `karni.admin.theme.ProjectThemeFinder` serves it as the static file
`karni/project-theme.css`, and `STYLES` loads it third. One file, both
screens: see [theming](theming.md#one-theme-for-the-staff-app-and-the-admin).
To give the admin overrides of its own instead, append a static file after
Karni's three:

```css
/* static/css/admin-theme.css */
:root,
.dark {
  --karni-color-primary: oklch(0.55 0.2 250);
  --karni-color-primary-foreground: white;
}
```

```python
from django.templatetags.static import static

karni_settings(globals())

UNFOLD["STYLES"].append(lambda request: static("css/admin-theme.css"))
```

`--karni-color-*` values change the primary scale, the text colours and
Karni's own admin pages together. The neutral `base` scale is fixed, so set
`UNFOLD["COLORS"]["base"]` too if you change the greys. Other ways to change
the theme:

```python
# a static scale of your own instead of the tokens: all eleven steps, "50" to "950"
UNFOLD["COLORS"]["primary"] = MY_PRIMARY_SCALE

# unfold's own look: drop Karni's stylesheets and colours
UNFOLD["STYLES"] = []
del UNFOLD["COLORS"]

# or replace the whole setting (assign after the call: your value wins)
UNFOLD = {"SITE_TITLE": "Ops", "SITE_HEADER": "Ops"}
```

A replaced `UNFOLD` has no `SITE_LOGO` or `SITE_ICON` entry, so
`KARNI_ADMIN_LOGO` then shows nothing, and startup fails with `karni.E508`
while it is set. Change `UNFOLD` in place instead, or put the two entries
back: `"SITE_LOGO": karni.conf.admin_logo.site_logo` and `"SITE_ICON":
karni.conf.admin_logo.site_icon`.

A static primary of your own keeps Karni's `unfold-theme.css`, which colours
text on primary buttons with `--karni-color-primary-foreground`. That token is
dark in dark mode, because Karni's primary is light there. If your primary
stays dark in dark mode, set that token to a light colour for `.dark` as well.
Defining `UNFOLD` *before* the call also works, because the call uses
setdefault semantics.

Karni's own admin pages (import, the permission matrix and its review,
effective permissions) load `karni/admin-pages.css`, and `karni/tokens.css`
too when `STYLES` did not, so they keep their look even if you replace
`STYLES`. Their controls are at least 44px tall, wide tables scroll sideways
inside the page, and nothing depends on hover. To restyle them, override the
template `karni_admin/includes/page_styles.html`.

The header and login screen carry no logo by default, because the admin is
yours, not Karni's. `KARNI_ADMIN_LOGO` adds one. `"karni"` uses Karni's own
mark (the black-ground mark in light mode, the light-ground one in dark mode,
the small variant as the site icon), or you can give static paths of your own:

```python
KARNI_ADMIN_LOGO = {"light": "img/mark.svg", "dark": "img/mark-dark.svg", "icon": "img/icon.svg"}
```

Each value is passed to `static()`, and `dark` and `icon` fall back to
`light`. `KARNI_ADMIN_LOGO = None` (the default, also the env value `""`)
leaves the text header.

Every admin page, the login page included, declares a favicon, so a browser
never asks for `/favicon.ico` and gets a 404. It is the logo's `icon` when
`KARNI_ADMIN_LOGO` is set (Karni's small mark for `"karni"`), else a neutral
admin icon Karni ships (`karni/admin-icon.svg`, dark on a light tab bar and
light on a dark one). `UNFOLD["SITE_FAVICONS"]` holds it: set your own list
there (`[{"rel": "icon", "href": "/static/img/icon.png"}]`, an `href` may be
a callable taking the request) or `[]` for none.

The admin reads the setting on every request: `UNFOLD["SITE_LOGO"]` and
`UNFOLD["SITE_ICON"]` hold `karni.conf.admin_logo.site_logo` and
`site_icon`, which unfold calls with the request. So the setting works
wherever `settings.py` assigns it, above or below `karni_settings()`, and an
invalid value fails startup validation (`E303`). The login screen shows the
same logo above its title: `karni.admin` gives the admin site the
`karni_admin/login.html` template, which extends unfold's login page. A site
that sets its own `login_template` keeps it.

More escape hatches:

- `KARNI_ADMIN_BASE` (default `"unfold.admin.ModelAdmin"`) is the base class
  `KarniModelAdmin` extends, resolved lazily. Point it at your own subclass
  to inject behaviour into every derived admin.
- `KARNI_ADMIN_SITE` is the dotted path to the `AdminSite` instance used for
  registration and by the test/project URLconf.
- `KARNI_ADMIN_AUTODISCOVER = False` opts out entirely. Use
  `karni.admin.KarniModelAdmin` as a hand-registered base class instead.
