"""karni-site under ``KARNI_WHITE_LABEL`` (:mod:`karni.whitelabel`): the site names only itself.

With the setting on:

* ``{% karni_form %}`` writes neutral class names (:data:`CLASSES`), the id
  ``<form>-form``, the hidden field ``form-next`` and the data attributes
  under :func:`prefix` (``data-form-*``), and loads its script from the
  site's own static folder (:func:`static_path`);
* ``{% karni_seo %}`` writes no generator tag and loads ``nav.js`` from that
  folder too, which :meth:`karni_site.apps.KarniSiteConfig.static_aliases`
  serves under that name;
* :class:`karni_site.middleware.RedirectMiddleware` renames the
  ``data-karni-*`` attributes left in a page (a design import writes
  ``data-karni-image`` and ``data-karni-children-from``) with :func:`rewrite`.

Override / escape hatch: ``KARNI_SITE_DATA_PREFIX`` names the prefix (also
without the white label), ``KARNI_SITE_STATIC_DIR`` the folder, and
``KARNI_SITE_FORM_CLASSES`` the class names.
"""

from __future__ import annotations

import re
from typing import Final

from karni_site import conf

#: The prefix of the data attributes while the white label is off.
TOOL_PREFIX: Final = "karni"
#: Its default under the white label.
NEUTRAL_PREFIX: Final = "form"
#: The form's class names under the white label, before KARNI_SITE_FORM_CLASSES.
CLASSES: Final[dict[str, str]] = {
    "form": "site-form",
    "row": "form-row",
    "field": "form-field",
    "check": "form-check",
    "error": "field-error",
    "help": "field-help",
    "message": "form-message",
    "required": "required-mark",
}
#: The class of the honeypot's wrapper, off and on.
TRAP_CLASS: Final = {False: "karni-hp", True: "form-trap"}
#: The hidden field with the page to go back to, off and on.
NEXT_FIELD: Final = {False: "karni-next", True: "form-next"}
#: The module's scripts, served under the site's own folder while the white label is on.
SCRIPTS: Final = ("forms.js", "gift.js", "nav.js")
_ATTRIBUTE = re.compile(r"(?<=[\s\[])data-karni-")


def enabled() -> bool:
    """Whether ``KARNI_WHITE_LABEL`` is on."""
    from karni.whitelabel import enabled as on

    return on()


def prefix() -> str:
    """The data attributes' prefix: ``KARNI_SITE_DATA_PREFIX``, else ``form`` or ``karni``."""
    chosen = str(conf.get("KARNI_SITE_DATA_PREFIX") or "").strip().lower()
    if re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", chosen):
        return chosen
    return NEUTRAL_PREFIX if enabled() else TOOL_PREFIX


def static_dir() -> str:
    """The static folder the scripts are served from under the white label."""
    return str(conf.get("KARNI_SITE_STATIC_DIR") or "site").strip("/") or "site"


def static_path(name: str) -> str:
    """The static path of one of the module's scripts: ``karni_site/<name>`` or ``<dir>/<name>``."""
    return f"{static_dir()}/{name}" if enabled() else f"karni_site/{name}"


def aliases() -> dict[str, str]:
    """The scripts under the site's own folder, while the white label is on."""
    if not enabled():
        return {}
    return {f"{static_dir()}/{name}": f"karni_site/{name}" for name in SCRIPTS}


def rewrite(html: str) -> str:
    """``html`` with each ``data-karni-`` attribute (and CSS selector) under :func:`prefix`."""
    chosen = prefix()
    if chosen == TOOL_PREFIX:
        return html
    return _ATTRIBUTE.sub(f"data-{chosen}-", html)
