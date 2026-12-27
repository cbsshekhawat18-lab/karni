"""Template helpers of Karni's admin pages."""

from __future__ import annotations

from typing import Any

from django import template
from django.contrib.admin.templatetags.admin_modify import submit_row

register = template.Library()


@register.simple_tag(takes_context=True)
def karni_submit(context: template.Context) -> dict[str, Any]:
    """Django's ``submit_row`` flags (which Save buttons, Delete, Close) for the page's own bar.

    ``{% karni_submit as submit %}`` gives ``submit.show_save``,
    ``submit.show_save_and_continue``, ``submit.show_save_and_add_another``,
    ``submit.show_delete_link`` and the rest, computed from the user's
    permissions the way the stock bar does.
    """
    return dict(submit_row(context).flatten())


@register.simple_tag
def karni_add_label(opts: Any) -> str:
    """The simple admin's words for the "Add" button (``"Add new news story"``), else ``""``.

    ``{% karni_add_label opts as label %}``: empty while ``KARNI_ADMIN_SIMPLE``
    is off, so the button keeps its own translated words.
    """
    from karni.admin.simple import add_label

    return add_label(str(opts.verbose_name)) or ""
