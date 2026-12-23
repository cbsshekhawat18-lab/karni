"""Django settings for {{ cookiecutter.project_name }}.

karni_settings() fills this module with Karni's defaults: INSTALLED_APPS,
middleware, DRF, Celery, Redis cache, storage, logging, security headers,
CORS and Sentry, all read from environment variables (see .env.example).

Overriding: anything assigned *after* the call wins, and any name defined
*before* the call is never overwritten by Karni. The call also leaves `env`
here: the django-environ reader Karni reads its defaults with, so a setting
added below can come from .env the same way.

The exception: the call reads KARNI_AUTH_MODE, KARNI_2FA, KARNI_SOCIAL_AUTH,
KARNI_SOCIAL_PROVIDERS, KARNI_FRONTEND_URL, KARNI_AUTH_THROTTLE_RATES,
KARNI_JSON_LOGS, KARNI_CACHE, KARNI_STORAGE, KARNI_STATIC_STORAGE and
KARNI_SINGLE_PROCESS to compute other settings.
Set those in .env, above the call, or as karni_settings(globals(), NAME=...).
Assigned below the call they change nothing, and startup fails with
karni.E508. See docs/settings.md.
"""
{%- if cookiecutter.kind == "site" %}

import os
{%- else %}
{% endif %}
from pathlib import Path

from karni.conf import karni_settings

# The project folder. Karni reads relative paths from it (MEDIA_ROOT in
# development, content/site.json in tests), whatever folder a command runs in.
BASE_DIR = Path(__file__).resolve().parent.parent
{%- if cookiecutter.kind == "site" %}

# One sign-in: the staff app at /app/ signs in with the admin's session (cookies on
# the site's own origin), so signing in to one signs in to both, and signing out of
# one signs out of both. KARNI_AUTH_MODE=jwt in .env gives the staff app tokens of
# its own instead. Set here, before the call, because the call computes from it.
KARNI_AUTH_MODE = os.environ.get("KARNI_AUTH_MODE", "session")
{%- endif %}

karni_settings(globals())

# --- Project apps ------------------------------------------------------------
INSTALLED_APPS += [  # noqa: F821
    # "myapp",
]  # karni:apps

# --- Project middleware (runs after Karni's stack) ----------------------------
MIDDLEWARE += [  # noqa: F821
    # "myapp.middleware.MyMiddleware",
]  # karni:middleware

# A new project never read the deprecated X-Karni-Cache header, so it is not sent.
# Existing projects keep sending it, with a deprecation warning, until 1.0.
KARNI_API_CACHE_LEGACY_HEADER = env.bool("KARNI_API_CACHE_LEGACY_HEADER", default=False)  # noqa: F821

# --- Project overrides -------------------------------------------------------
# Any Django/Karni setting assigned here beats the Karni default, e.g.:
# REST_FRAMEWORK["PAGE_SIZE"] = 25
# CELERY_TASK_TIME_LIMIT = 600
# FEATURE_X = env.bool("FEATURE_X", default=False)
# SILENCED_SYSTEM_CHECKS starts empty. Extend it to silence a check on purpose:
# SILENCED_SYSTEM_CHECKS += ["karni.W967"]
{%- if cookiecutter.kind == "site" %}

# --- A public website (kind "site" in pyproject.toml) -------------------------
# Nobody opens an account: staff create them in the admin, and the editor role
# (karni-site's) is for people who only change the site's content.
# KARNI_ACCOUNTS_REGISTRATION=True in .env opens registration.
KARNI_ACCOUNTS_REGISTRATION = env.bool(  # noqa: F821
    "KARNI_ACCOUNTS_REGISTRATION", default=False
)
# Staff, the editor role karni-site declares and karni.yaml's own roles. The
# roles Karni gives the people who sign up to an app (user, customer) are left out.
KARNI_ROLES = {
    slug: role
    for slug, role in KARNI_ROLES.items()  # noqa: F821
    if slug not in ("user", "customer")
}
# The admin's side menu: this project's apps, the site's pages, then people.
# Superusers also see the rest (task results, schedules, tokens) in a last
# group. Write groups of your own (docs/admin.md, "The side menu"), or set
# None for the list of every app.
KARNI_ADMIN_MENU = KARNI_SITE_ADMIN_MENU  # noqa: F821
# Owners (karni-site's role for giving and bank details) sign in with a code
# from an authenticator app once KARNI_2FA=True is in .env, which production
# needs: with DEBUG off and KARNI_2FA off, karni.W237 says so at every start.
KARNI_2FA_REQUIRED_ROLES = env.list(  # noqa: F821
    "KARNI_2FA_REQUIRED_ROLES", default=["owner"]
)
{%- endif %}
{%- if cookiecutter.staff_app == "no" %}

# No staff app (frontend/): the admin wears the design's colours and fonts from
# this file, which `karni import design` and `karni ui detect --css` write.
KARNI_THEME_CSS = "karni-theme.css"
{%- endif %}
