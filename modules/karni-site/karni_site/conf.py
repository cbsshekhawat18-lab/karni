"""Settings vocabulary for karni-site: the ``karni.settings`` entry point.

Import-light by contract: plain data plus django-environ reads, never
``django.conf.settings`` at import time. Module code reads settings through
:func:`get`, so it also works without ``karni_settings()``.

The settings that differ between deployments of one project (the site's
address, whether search engines may index it, the image copies' queue,
seeding on render, the closed site's robots tag, the notifications' sender)
are read from the environment the way Karni's own are: ``KARNI_SITE_URL`` in
``.env`` or ``.env.prod`` sets ``KARNI_SITE_URL``. Leave a variable unset for
its default: an empty one is a value (``""``, or ``False`` for a yes-or-no).

Override / escape hatch: define any of these names in the project's
settings.py, which wins over the environment.
"""

from __future__ import annotations

from typing import Any

import environ
from django.conf import settings

#: The reader the environment-backed defaults below use: django-environ, as karni.conf's.
env = environ.Env()

DEFAULTS: dict[str, Any] = {
    # The admin's side menu a site project starts with (its settings say
    # KARNI_ADMIN_MENU = KARNI_SITE_ADMIN_MENU): the project's own apps, then this
    # module's pages, then the people. The rest (task results, schedules, tokens)
    # shows to superusers only, in a last group. See Karni's docs/admin.md.
    "KARNI_SITE_ADMIN_MENU": [
        {"title": "Content", "icon": "article", "items": ["@project"]},
        {"title": "Site", "icon": "web", "items": ["karni_site"]},
        {
            "title": "People",
            "icon": "group",
            "items": ["karni_accounts.User", "karni_accounts.Role"],
        },
    ],
    # The simple admin a site project starts with (karni add admin-simple writes
    # KARNI_ADMIN_SIMPLE = {**KARNI_SITE_ADMIN_SIMPLE, ...}). The website's
    # words, pictures, menus and page titles first, then the inbox (every model with
    # Karni.dashboard: a form's messages), the content, the settings. Karni's own
    # technical tables stay reachable for superusers under Other. See Karni's docs/admin.md.
    "KARNI_SITE_ADMIN_SIMPLE": {
        "menu": [
            {
                "title": "Website",
                "icon": "web",
                "items": [
                    {
                        "model": "karni_site.Block",
                        "title": "Words & pictures on pages",
                        "icon": "edit_note",
                    },
                    {"model": "karni_site.Menu", "title": "Menus", "icon": "menu"},
                    {
                        "model": "karni_site.PageSeo",
                        "title": "Page titles for Google",
                        "icon": "travel_explore",
                    },
                ],
            },
            {"title": "Inbox", "icon": "inbox", "items": ["@inbox"]},
            {"title": "Content", "icon": "article", "items": ["@project"]},
            {
                "title": "Settings",
                "icon": "settings",
                "items": [
                    {
                        "model": "karni_site.SiteSettings",
                        "title": "Site details (name, logo, email)",
                        "icon": "storefront",
                    },
                    {"model": "karni_accounts.User", "title": "Logins", "icon": "manage_accounts"},
                ],
            },
        ],
        "jobs": [
            {
                "title": "Change words on a page",
                "icon": "edit_note",
                "model": "karni_site.Block",
                "query": "kind__exact=text",
            },
            {
                "title": "Replace a picture on a page",
                "icon": "image",
                "model": "karni_site.Block",
                "query": "kind__exact=image",
            },
            {"title": "Change the menus", "icon": "menu", "model": "karni_site.Menu"},
            {
                "title": "Change page titles for Google",
                "icon": "travel_explore",
                "model": "karni_site.PageSeo",
            },
            {
                "title": "Update name, logo or email",
                "icon": "storefront",
                "model": "karni_site.SiteSettings",
            },
        ],
        "help": [
            "Change words or a picture: open Words & pictures on pages, choose the page, "
            "click the text, change it and press Save.",
            "Lists: use Add new to add one, click a row to change it.",
            "Messages from the website show a number in the menu. Open one and set its status "
            "when it is done.",
            "Made a mistake? In Words & pictures on pages, tick the row and choose Reset to "
            "the template's text or image.",
        ],
        "sign_in": {"text": "Sign in to manage the website."},
        "pages": {"shared": "Every page (header & footer)"},
    },
    # The function {% ifactive %} asks whether a pattern names the current page:
    # (request, pattern) -> bool. A dotted path, so a project can swap the rule.
    "KARNI_SITE_IS_ACTIVE": "karni_site.navigation.is_active",
    # The templates karni_site.views.server_error tries in order. The first that
    # renders is the page. The last is this module's plain page, which needs nothing.
    "KARNI_SITE_SERVER_ERROR_TEMPLATES": ["500.html", "karni_site/500.html"],
    # The same for karni_site.views.page_not_found.
    "KARNI_SITE_NOT_FOUND_TEMPLATES": ["404.html", "karni_site/404.html"],
    # The model `site` is in every template: "app_label.ModelName". A project with
    # fields of its own subclasses karni_site.models.AbstractSiteSettings and names
    # its model here, before karni_site's first migrate (like AUTH_USER_MODEL).
    "KARNI_SITE_SETTINGS_MODEL": "karni_site.SiteSettings",
    # What a client types around words to highlight them, in an editable block and in a
    # field rendered with {{ value|highlight }}, and the element (with its class) the
    # words render in. A backslash before the marker keeps it as typed. An empty marker
    # turns it off.
    "KARNI_SITE_HIGHLIGHT": {"marker": "==", "tag": "mark", "class": ""},
    # The inline markup an edited block keeps: element -> the attributes it keeps.
    # Everything else is removed, its text kept. The highlight element joins it.
    "KARNI_SITE_INLINE_TAGS": {
        "b": [],
        "strong": [],
        "i": [],
        "em": [],
        "br": [],
        "a": ["href", "title", "target", "rel"],
    },
    # The schemes a link in an edited block may use. A relative link always may.
    "KARNI_SITE_LINK_SCHEMES": ["http", "https", "mailto", "tel"],
    # The function that cleans a block's HTML: (html) -> html. A dotted path.
    "KARNI_SITE_SANITIZER": "karni_site.sanitize.sanitize",
    # The file types an image upload may be (by extension, checked against the
    # file's own bytes). SVG is left out on purpose: an SVG file can carry script.
    "KARNI_SITE_IMAGE_TYPES": ["jpg", "jpeg", "png", "gif", "webp", "avif", "ico"],
    # The cache alias blocks, menus, redirects, page SEO entries and the settings live in.
    "KARNI_SITE_CACHE": "default",
    # Seconds a cached entry lives. Every save clears what it changed, so this is a backstop.
    "KARNI_SITE_CACHE_TIMEOUT": 3600,
    # Whether the first render of a template stores its defaults (blocks, a menu's
    # seed, the site's details). False: nothing is written while a page renders.
    "KARNI_SITE_SEED_ON_RENDER": env.bool("KARNI_SITE_SEED_ON_RENDER", default=True),
    # Block keys code of your own stores through karni_site.blocks.text() or image() (a view,
    # a tag of your own given a variable), which no template names. Shell wildcards: "promo.*".
    # They are never orphans (karni_site.orphans, manage.py karni_site_orphans, SITE025).
    "KARNI_SITE_CODE_BLOCKS": [],
    # The rows a menu item's "children from" model contributes: (model, item) ->
    # iterable of rows with get_absolute_url(). A dotted path.
    "KARNI_SITE_MENU_ROWS": "karni_site.menus.menu_rows",
    # At most this many rows per "children from" item.
    "KARNI_SITE_MENU_ROWS_LIMIT": 100,
    # True: a menu item is active (item.active) on every page under its own path too, so
    # "Services" at /services/ stays marked on /services/web/. The home page (/) never is.
    # False: an item is active on its own page and when one of its children is.
    "KARNI_SITE_MENU_SECTIONS": True,
    # True: a menu seeded from a template ({% get_menu ... seed="..." %}) follows it, as an
    # editable block follows its text: the items nobody changed take the seed's new links.
    # False: the seed makes the menu once and never changes it afterwards.
    "KARNI_SITE_MENU_FOLLOW_SEED": True,
    # False: an admin redirect answers only where the site has no page (a 404), and a
    # request for a page that exists costs nothing. True: every request is looked up
    # before the view runs, one cache read each.
    "KARNI_SITE_REDIRECTS_BEFORE_VIEWS": False,
    # The slug of the content editor role this module declares (karni.roles), or None
    # to declare none. A role of the same slug in KARNI_ROLES replaces it.
    "KARNI_SITE_EDITOR_ROLE": "editor",
    # Grants added to the editor role, merged over its own (karni_site.roles.editor_grants()):
    # {"website.article:*": "all"}. Plain data: "app_label.model:action" ("*" for either part)
    # -> a scope ("all", "own", "related:<key>", "custom:<name>", "tree:<path>"), as in
    # KARNI_ROLES. An entry the role cannot grant is left out and karni check names it
    # (SITE026). A role of the same slug in KARNI_ROLES still replaces the whole role.
    "KARNI_SITE_EDITOR_GRANTS": {},
    # The slug of the owner role this module declares (karni.roles): every model and
    # action, the only role that changes a {% editable "key" role="owner" %} block,
    # and the one that decides its pending changes. None declares none. A role of the
    # same slug in KARNI_ROLES replaces it.
    "KARNI_SITE_OWNER_ROLE": "owner",
    # The slug of the viewer role this module declares: it reads the inbox (the rows of
    # every model a public form creates) and exports it, and changes nothing. None
    # declares none. A role of the same slug in KARNI_ROLES replaces it.
    "KARNI_SITE_VIEWER_ROLE": "viewer",
    # Who confirms a change to a block only a role may change ({% editable "key"
    # role="owner" %}), through karni-approvals: "maker" (the person who made it types
    # their password again, or another holder of the role approves it) or "checker"
    # (another holder of the role must approve it). Read when the models load.
    "KARNI_SITE_OWNER_CONFIRM": env("KARNI_SITE_OWNER_CONFIRM", default="maker"),
}


def get(name: str) -> Any:
    """``settings.<name>`` if the project defines it, else the module default."""
    return getattr(settings, name, DEFAULTS[name])


# --- Public forms ({% karni_form %}, karni_site.forms, karni_site.notify) -------
# Kept as one block at the end of the file: each key is read through get() like the ones above.
DEFAULTS |= {
    # Form name -> the dotted path of the BaseViewSet that saves it, or a model label
    # ("shop.Enquiry"). Without an entry, {% karni_form "enquiry" %} finds the model by name.
    "KARNI_SITE_FORMS": {},
    # The class that renders and submits a form. A dotted path to a karni_site.forms.SiteForm
    # subclass, to change how fields are described or how a submission is saved.
    "KARNI_SITE_FORM_CLASS": "karni_site.forms.SiteForm",
    # The class that renders a gift form ({% karni_gift %}) and opens its checkout. A dotted
    # path to a karni_site.gifts.GiftForm subclass (its field names, intervals, description).
    "KARNI_SITE_GIFT_CLASS": "karni_site.gifts.GiftForm",
    # The template {% karni_form %} renders. Each field renders karni_site/forms/field.html, or
    # karni_site/forms/<form>/<field>.html or karni_site/forms/<form>/field.html when one exists.
    "KARNI_SITE_FORM_TEMPLATE": "karni_site/forms/form.html",
    # Class names on the form's markup, merged over the module's plain defaults:
    # form, row, column, field, label, input, select, check, check_input, check_label,
    # invalid, error, help, message, success, failure, button, required.
    "KARNI_SITE_FORM_CLASSES": {},
    # Named sets of class names a tag picks with classes="<name>", merged over the shipped
    # "bootstrap" preset (Bootstrap 5). {"salon": {"field": "field", "row": "form-row"}}.
    "KARNI_SITE_FORM_PRESETS": {},
    # The texts a form shows, merged over the defaults: success, invalid, throttled, refused,
    # failed, choose (a select's empty option) and button. A tag's own success="..." wins.
    "KARNI_SITE_FORM_MESSAGES": {},
    # The text after a required field's label.
    "KARNI_SITE_FORM_REQUIRED_MARK": "*",
    # Whether {% karni_form %} adds karni_site/forms.js (submit in place, inline errors).
    # False leaves the form working without JavaScript, and a site may load its own script.
    "KARNI_SITE_FORM_SCRIPT": True,
    # Whether {% karni_seo %} adds karni_site/nav.js to every page:
    # links to the site's own pages are fetched on pointer rest and swapped in place
    # (karni_site.instantnav). Off: every page loads as usual.
    "KARNI_SITE_INSTANT_NAV": False,
    # More paths whose links load as usual with KARNI_SITE_INSTANT_NAV, from the site's
    # root: ["/downloads/"]. The API, the staff app, static and media files always do.
    "KARNI_SITE_INSTANT_NAV_SKIP": [],
    # The prefix of the data attributes the forms and the site's pages carry: data-<prefix>-*.
    # None: "karni", or "form" under KARNI_WHITE_LABEL (karni_site.whitelabel).
    "KARNI_SITE_DATA_PREFIX": None,
    # The static folder the module's scripts are served from under KARNI_WHITE_LABEL:
    # /static/<folder>/forms.js, gift.js and nav.js, in place of /static/karni_site/.
    "KARNI_SITE_STATIC_DIR": "site",
    # The query parameter the page gets after a form was sent without JavaScript: ?sent=<form>.
    "KARNI_SITE_FORM_SENT_PARAM": "sent",
    # The page that shows a form with its errors when the page it was sent from cannot be
    # rendered again (no page, a page that needs a POST, a page that fails).
    "KARNI_SITE_FORM_PAGE_TEMPLATE": "karni_site/forms/page.html",
    # The sender of karni_site.notify emails. Empty: Django's DEFAULT_FROM_EMAIL.
    "KARNI_SITE_NOTIFY_FROM": env("KARNI_SITE_NOTIFY_FROM", default=""),
    # Whether every {% karni_form %} ends with the privacy line ("By sending this form, you
    # agree to our privacy policy."), linked to KARNI_SITE_PRIVACY_URL. False: no form has it.
    # A tag's privacy="off" leaves it out of that form, privacy="..." changes its text.
    "KARNI_SITE_FORM_PRIVACY": env.bool("KARNI_SITE_FORM_PRIVACY", default=True),
    # The privacy page the line links to: a path ("/privacy/") or a URL name
    # ("website:privacy"). None: the first URL named privacy, privacy_policy or
    # privacy-policy in any namespace. With no page found, no form shows the line.
    "KARNI_SITE_PRIVACY_URL": env("KARNI_SITE_PRIVACY_URL", default=None),
    # A captcha on every {% karni_form %}: "turnstile" (Cloudflare Turnstile), "hcaptcha", a
    # dotted path to a karni_site.captcha.Provider, or "" (none). Its keys come from the
    # environment only, never from the repository.
    "KARNI_SITE_CAPTCHA": env("KARNI_SITE_CAPTCHA", default=""),
    # The captcha's public site key, from the provider's dashboard.
    "KARNI_SITE_CAPTCHA_SITE_KEY": env("KARNI_SITE_CAPTCHA_SITE_KEY", default=""),
    # The captcha's secret key, which the form view sends to the provider to check an answer.
    "KARNI_SITE_CAPTCHA_SECRET": env("KARNI_SITE_CAPTCHA_SECRET", default=""),
    # Seconds the form view waits for the provider's answer. A provider that does not answer
    # in time fails the submission ("failed"), and the visitor may send it again.
    "KARNI_SITE_CAPTCHA_TIMEOUT": 10,
}


# SEO and images: {% karni_seo %}, {% image %}, the sitemap, robots.txt, karni check --seo.
DEFAULTS |= {
    # The site's own address, "https://www.example.com". Canonical links, share tags, the
    # sitemap and robots.txt use it. None: the address each request came to.
    "KARNI_SITE_URL": env("KARNI_SITE_URL", default=None),
    # Whether search engines may index the site. None: only when DJANGO_ENV is "prod", so a
    # development or staging copy is never indexed. True or False decides for every environment.
    "KARNI_SITE_ALLOW_INDEXING": env.bool("KARNI_SITE_ALLOW_INDEXING", default=None),
    # What a closed site tells search engines on every page, while indexing is not allowed: the
    # X-Robots-Tag header of every response (karni_site.middleware.RedirectMiddleware) and the
    # robots meta tag of {% karni_seo %}. robots.txt alone is not enough: a proxy or CDN may
    # rewrite it. "" sends neither, and robots.txt is then the only signal.
    "KARNI_SITE_ROBOTS_TAG": env("KARNI_SITE_ROBOTS_TAG", default="noindex, nofollow"),
    # Paths robots.txt asks crawlers to stay out of while indexing is allowed: ["/search/"].
    "KARNI_SITE_ROBOTS_DISALLOW": [],
    # URL names and paths the sitemap leaves out, shell wildcards allowed:
    # ["website:thanks", "/drafts/*"]. The admin, the API and redirects are never in it.
    "KARNI_SITE_SITEMAP_EXCLUDE": [],
    # URL names and paths added to Karni's own technical routes (the health and readiness
    # probes, the welcome page), which no sitemap or menu choice lists: ["status", "/ping"].
    "KARNI_SITE_TECHNICAL_ROUTES": [],
    # The function that lists the sitemap's sections: () -> {name: Sitemap}. A dotted path.
    "KARNI_SITE_SITEMAPS": "karni_site.sitemaps.sitemaps",
    # Boolean fields that mark a row as public, tried in order on a model in the sitemap
    # without a filter of its own (class Karni: sitemap = {"filter": {...}}).
    "KARNI_SITE_PUBLISHED_FIELDS": [
        "published",
        "is_published",
        "is_public",
        "public",
        "visible",
        "is_visible",
    ],
    # The schema.org type of the site's JSON-LD: "auto" (LocalBusiness when the site has
    # opening hours, else Organization), any schema.org type ("Bakery", "Dentist"), or None.
    "KARNI_SITE_SCHEMA_TYPE": "auto",
    # The function that builds the JSON-LD: (request, site) -> dict or None. A dotted path.
    "KARNI_SITE_JSONLD": "karni_site.jsonld.build",
    # The function that finds the object a page is about: (context, request) -> object or None.
    "KARNI_SITE_SEO_OBJECT": "karni_site.metadata.page_object",
    # How a title taken from the page's object is written. {title} and {site}.
    "KARNI_SITE_TITLE_FORMAT": "{title} | {site}",
    # The longest description taken from the page's object, in characters.
    "KARNI_SITE_DESCRIPTION_LENGTH": 160,
    # The widths, in pixels, of the WebP copies made of each uploaded image (those below its own
    # width, and its own width when it is not a WebP). [] makes none. 64 and 128 are for a logo
    # or an icon shown small: a copy always exists near its displayed size (karni check --seo).
    "KARNI_SITE_IMAGE_WIDTHS": [64, 128, 320, 480, 640, 800, 960, 1280, 1600, 1920],
    # The WebP quality of those copies, 1 to 100.
    "KARNI_SITE_IMAGE_QUALITY": 80,
    # An uploaded image wider or taller than this many pixels is scaled down to fit. None keeps it.
    "KARNI_SITE_IMAGE_MAX_SIZE": 2560,
    # Whether an upload, and the first page that shows an image without copies, queue the
    # copies (a Celery task). False: make them yourself (karni_site.renditions.make).
    "KARNI_SITE_QUEUE_RENDITIONS": env.bool("KARNI_SITE_QUEUE_RENDITIONS", default=True),
    # The function that makes an image's copies: (name, storage) -> manifest. A dotted path.
    "KARNI_SITE_RENDITIONER": "karni_site.renditions.generate",
    # The CSS {% karni_seo %} puts in the head so an image Karni sized keeps its shape when the
    # design's CSS sets only its width or only its height. "" leaves it out.
    "KARNI_SITE_IMAGE_STYLE": (
        ":where(img[data-karni-image]){height:auto}"
        ":where(img[data-karni-image=natural]){width:auto}"
    ),
    # karni check --seo: at most this many pages are requested.
    "KARNI_SITE_SEO_MAX_PAGES": 500,
    # karni check --seo: an image without smaller copies is oversized above this many bytes.
    "KARNI_SITE_SEO_IMAGE_BYTES": 500_000,
    # karni check --seo: an image is oversized when wider than this many times its width.
    "KARNI_SITE_SEO_PIXEL_RATIO": 2,
    # karni check --seo: regular expressions of paths it never requests.
    "KARNI_SITE_SEO_IGNORE": [],
    # karni check --seo: the loggers held back while it requests the pages (one or more
    # lines per request). Their errors are counted, and the first is shown. [] keeps them.
    "KARNI_SITE_SEO_QUIET": [
        "django_structlog",
        "django.request",
        "django.server",
        "karni.queries",
    ],
}


# Launch: manage.py karni_site_launch, which `karni launch --domain` runs before it opens the
# site to search engines.
DEFAULTS |= {
    # Text no launched page may show: a name for each regular expression, matched against the
    # words of every page the site serves: its text, the alt, title and aria-label texts and
    # the mailto addresses, never a field's placeholder hint. Write (?i) at the start of one
    # that ignores case.
    # A project's own dict replaces this one: start from karni_site.launch.PLACEHOLDERS to keep
    # these and add or remove entries.
    "KARNI_SITE_LAUNCH_PLACEHOLDERS": {
        "sample text": r"(?i)\blorem ipsum\b",
        "a note to finish it": r"\b(?:TODO|TBD|FIXME)\b",
        "a run of X": r"\bXXX+\b",
        "a bracketed blank": r"(?i)\[(?:your|insert|add|enter)\b[^\]]{0,40}\]",
        "an unfilled template variable": r"\{\{[^}]{0,60}\}\}",
        "an example address": r"(?i)\b[\w.+-]+@example\.(?:com|org|net)\b",
        "details given on request": (
            r"(?i)\b(?:email|e-mail|write to|contact|call|ask)\b(?:[^.?!]|[.](?=\w)){0,80}?"
            r"\bfor (?:our|the|its) [\w -]{0,40}?details\b"
        ),
    },
    # Settings that must hold a value before launch, the project's own included: the payment
    # details a donate page shows, a phone number, a form's recipients. ["PAYMENT_ACCOUNT_ID"].
    # The recipients setting of every notify_recipients() call is checked without being listed.
    "KARNI_SITE_LAUNCH_SETTINGS": [],
}
