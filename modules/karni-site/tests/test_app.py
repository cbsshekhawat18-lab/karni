"""The module contract: app, settings fragment, agent guidance, error codes, checks."""

from __future__ import annotations

from importlib import resources
from importlib.metadata import entry_points
from typing import Any

from django.apps import apps
from karni.errorcodes import registry

from karni_site import conf


def test_app_is_installed() -> None:
    assert apps.get_app_config("karni_site").name == "karni_site"


#: The SEO and image settings (karni_seo, the sitemap, robots.txt, renditions, check --seo).
SEO_SETTINGS = {
    "KARNI_SITE_URL",
    "KARNI_SITE_ALLOW_INDEXING",
    "KARNI_SITE_ROBOTS_DISALLOW",
    "KARNI_SITE_ROBOTS_TAG",
    "KARNI_SITE_SITEMAP_EXCLUDE",
    "KARNI_SITE_SITEMAPS",
    "KARNI_SITE_TECHNICAL_ROUTES",
    "KARNI_SITE_PUBLISHED_FIELDS",
    "KARNI_SITE_SCHEMA_TYPE",
    "KARNI_SITE_JSONLD",
    "KARNI_SITE_SEO_OBJECT",
    "KARNI_SITE_TITLE_FORMAT",
    "KARNI_SITE_DESCRIPTION_LENGTH",
    "KARNI_SITE_IMAGE_WIDTHS",
    "KARNI_SITE_IMAGE_QUALITY",
    "KARNI_SITE_IMAGE_MAX_SIZE",
    "KARNI_SITE_QUEUE_RENDITIONS",
    "KARNI_SITE_RENDITIONER",
    "KARNI_SITE_IMAGE_STYLE",
    "KARNI_SITE_SEO_MAX_PAGES",
    "KARNI_SITE_SEO_IMAGE_BYTES",
    "KARNI_SITE_SEO_PIXEL_RATIO",
    "KARNI_SITE_SEO_IGNORE",
    "KARNI_SITE_SEO_QUIET",
}


def test_settings_fragment_is_import_light_and_read_through_get() -> None:
    assert SEO_SETTINGS <= set(conf.DEFAULTS)
    assert set(conf.DEFAULTS) - SEO_SETTINGS == {
        "KARNI_SITE_ADMIN_MENU",
        "KARNI_SITE_ADMIN_SIMPLE",
        "KARNI_SITE_IS_ACTIVE",
        "KARNI_SITE_LAUNCH_PLACEHOLDERS",
        "KARNI_SITE_LAUNCH_SETTINGS",
        "KARNI_SITE_SERVER_ERROR_TEMPLATES",
        "KARNI_SITE_NOT_FOUND_TEMPLATES",
        "KARNI_SITE_SETTINGS_MODEL",
        "KARNI_SITE_HIGHLIGHT",
        "KARNI_SITE_INLINE_TAGS",
        "KARNI_SITE_LINK_SCHEMES",
        "KARNI_SITE_SANITIZER",
        "KARNI_SITE_IMAGE_TYPES",
        "KARNI_SITE_CACHE",
        "KARNI_SITE_CACHE_TIMEOUT",
        "KARNI_SITE_SEED_ON_RENDER",
        "KARNI_SITE_CODE_BLOCKS",
        "KARNI_SITE_MENU_ROWS",
        "KARNI_SITE_MENU_ROWS_LIMIT",
        "KARNI_SITE_MENU_SECTIONS",
        "KARNI_SITE_MENU_FOLLOW_SEED",
        "KARNI_SITE_REDIRECTS_BEFORE_VIEWS",
        "KARNI_SITE_EDITOR_ROLE",
        "KARNI_SITE_EDITOR_GRANTS",
        "KARNI_SITE_OWNER_ROLE",
        "KARNI_SITE_VIEWER_ROLE",
        "KARNI_SITE_OWNER_CONFIRM",
        # public forms
        "KARNI_SITE_FORMS",
        "KARNI_SITE_FORM_CLASS",
        "KARNI_SITE_GIFT_CLASS",
        "KARNI_SITE_FORM_TEMPLATE",
        "KARNI_SITE_FORM_CLASSES",
        "KARNI_SITE_FORM_PRESETS",
        "KARNI_SITE_FORM_MESSAGES",
        "KARNI_SITE_FORM_REQUIRED_MARK",
        "KARNI_SITE_FORM_SCRIPT",
        "KARNI_SITE_INSTANT_NAV",
        "KARNI_SITE_INSTANT_NAV_SKIP",
        "KARNI_SITE_DATA_PREFIX",
        "KARNI_SITE_STATIC_DIR",
        "KARNI_SITE_FORM_SENT_PARAM",
        "KARNI_SITE_FORM_PAGE_TEMPLATE",
        "KARNI_SITE_NOTIFY_FROM",
        "KARNI_SITE_FORM_PRIVACY",
        "KARNI_SITE_PRIVACY_URL",
        "KARNI_SITE_CAPTCHA",
        "KARNI_SITE_CAPTCHA_SITE_KEY",
        "KARNI_SITE_CAPTCHA_SECRET",
        "KARNI_SITE_CAPTCHA_TIMEOUT",
    }
    assert conf.get("KARNI_SITE_SERVER_ERROR_TEMPLATES")[-1] == "karni_site/500.html"


def test_agents_fragment_ships_with_the_package() -> None:
    text = resources.files("karni_site").joinpath("AGENTS.fragment.md").read_text("utf-8")
    assert len(text.strip().splitlines()) <= 15
    assert "karni import design" in text and "{% ifactive" in text and "{% csp_hash %}" in text
    assert "{% editable" in text and "{% get_menu" in text and "site." in text


def test_entry_points_register_codes_and_checks() -> None:
    groups = {
        group: {ep.name for ep in entry_points(group=group)}
        for group in (
            "karni.settings",
            "karni.errorcodes",
            "karni.checks",
            "karni.checks.seo",
            "karni.roles",
        )
    }
    assert all("site" in names for names in groups.values()), groups
    codes = {code for code in registry() if code.startswith("SITE")}
    assert codes == (
        {f"SITE00{n}" for n in range(1, 10)}
        | {f"SITE01{n}" for n in range(10)}
        | {f"SITE02{n}" for n in range(8)}
        | {"SITE031"}
        | {f"SITE04{n}" for n in range(7)}
        | {f"SITE05{n}" for n in range(9)}
        | {f"SITE06{n}" for n in range(5)}
        | {"SITE070"}  # {% karni_gift %}
        | {"SITE080"}
    )


#: The settings a deployment sets in its .env: read from the environment, as Karni's own.
FROM_ENVIRONMENT = {
    "KARNI_SITE_URL": ("https://www.example.com", "https://www.example.com"),
    "KARNI_SITE_ALLOW_INDEXING": ("False", False),
    "KARNI_SITE_QUEUE_RENDITIONS": ("false", False),
    "KARNI_SITE_SEED_ON_RENDER": ("0", False),
    "KARNI_SITE_ROBOTS_TAG": ("noindex", "noindex"),
    "KARNI_SITE_NOTIFY_FROM": ("forms@example.com", "forms@example.com"),
    "KARNI_SITE_FORM_PRIVACY": ("False", False),
    "KARNI_SITE_PRIVACY_URL": ("/privacy/", "/privacy/"),
    "KARNI_SITE_CAPTCHA": ("turnstile", "turnstile"),
    "KARNI_SITE_CAPTCHA_SITE_KEY": ("site-key", "site-key"),
    "KARNI_SITE_CAPTCHA_SECRET": ("secret", "secret"),
}


def test_deployment_settings_come_from_the_environment(monkeypatch: Any) -> None:
    import importlib

    defaults = {name: conf.DEFAULTS[name] for name in FROM_ENVIRONMENT}
    assert defaults == {
        "KARNI_SITE_URL": None,
        "KARNI_SITE_ALLOW_INDEXING": None,
        "KARNI_SITE_QUEUE_RENDITIONS": True,
        "KARNI_SITE_SEED_ON_RENDER": True,
        "KARNI_SITE_ROBOTS_TAG": "noindex, nofollow",
        "KARNI_SITE_NOTIFY_FROM": "",
        "KARNI_SITE_FORM_PRIVACY": True,
        "KARNI_SITE_PRIVACY_URL": None,
        "KARNI_SITE_CAPTCHA": "",
        "KARNI_SITE_CAPTCHA_SITE_KEY": "",
        "KARNI_SITE_CAPTCHA_SECRET": "",
    }, "unset, each keeps its default"
    for name, (text, _value) in FROM_ENVIRONMENT.items():
        monkeypatch.setenv(name, text)
    try:
        importlib.reload(conf)
        assert {name: conf.DEFAULTS[name] for name in FROM_ENVIRONMENT} == {
            name: value for name, (_text, value) in FROM_ENVIRONMENT.items()
        }
    finally:
        for name in FROM_ENVIRONMENT:
            monkeypatch.delenv(name)
        importlib.reload(conf)
    assert {name: conf.DEFAULTS[name] for name in FROM_ENVIRONMENT} == defaults


def test_the_settings_reference_names_their_variables() -> None:
    from karni.conf.reference import module_conf_files, module_settings

    path = dict(module_conf_files())["karni-site"]
    found = {setting.name: setting.env for setting in module_settings(path, "karni-site")}
    assert {name: found[name] for name in FROM_ENVIRONMENT} == {
        name: name for name in FROM_ENVIRONMENT
    }
    assert found["KARNI_SITE_HIGHLIGHT"] is None, "a setting of the code, not the deployment"
