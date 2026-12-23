"""The site's content in the admin (explicit registrations, documented in the README).

* **Site settings** opens straight on the one row: name, tagline, logo,
  favicon, share image, contact details, with the opening hours and social
  links as rows below.
* **Page content** lists every block by page, in the order the page shows
  them. A text block is edited as plain text with new lines and the
  highlight marker (:func:`karni_site.sanitize.to_editing`), and saved
  cleaned. An image block takes an upload and its alternative text. The
  History tab has every change. *Reset to the template's text* hands a
  block back to the template. *in a template* marks a block no template
  names any more, which no page shows (:mod:`karni_site.orphans`). *The
  design has newer text* marks an edited block whose template text changed
  after the edit: *Compare with the design* shows both texts and the words
  that differ, and takes the design's text or keeps the edit.
* **Menus** edit their items as rows: where each goes (one of the site's
  pages, a row's page, or an address), under which item, in which order.
* **Redirects** and **Page titles and descriptions**.

While Karni's simple admin is on (``KARNI_ADMIN_SIMPLE``), the
blocks list leads with what each block shows and the page it is on, by the
page's name (``KARNI_ADMIN_SIMPLE["pages"]``, else the key in words), filters
by page name and by words or pictures, and keeps the key out of sight
(:func:`page_name`, :class:`PageNameFilter`).

These pages open for whoever the roles' grants admit (``karni.accounts``
roles, the permission matrix), as every Karni admin page does: the
``editor`` role this module declares needs no Django permission ticked, only
staff status. Rows still follow the grants' scope.

Override / escape hatch: unregister any of these and register your own
subclass (``admin.site.unregister(Block)``).
"""

from __future__ import annotations

import copy
from typing import Any, ClassVar

from django import forms
from django.contrib import admin, messages
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.db import models
from django.db.models import QuerySet
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.html import escape, format_html
from django.utils.text import Truncator
from django.utils.translation import gettext_lazy as _
from karni.admin import KarniInlineMixin, KarniModelAdmin
from unfold.admin import TabularInline
from unfold.decorators import action

from karni_site import routes
from karni_site.models import Block, Menu, MenuItem, OpeningHours, PageSeo, Redirect, SocialLink
from karni_site.sanitize import from_editing, to_editing
from karni_site.sitesettings import settings_model

__all__ = [
    "BlockAdmin",
    "DesignNewerFilter",
    "InTemplateFilter",
    "KindNameFilter",
    "PageNameFilter",
    "MenuAdmin",
    "PageSeoAdmin",
    "RedirectAdmin",
    "SiteSettingsAdmin",
    "page_name",
]


#: An address typed without a scheme is https.
URL_FIELDS: dict[type[models.Field[Any, Any]], dict[str, Any]] = {
    models.URLField: {"assume_scheme": "https"}
}


class SiteAdmin(KarniModelAdmin):
    """The base of this module's admins: no import or export, deletes go row by row."""

    karni_transfer = False
    formfield_overrides = URL_FIELDS

    def delete_queryset(self, request: HttpRequest, queryset: QuerySet[Any]) -> None:
        # Row by row: each soft delete is a save, which clears the cache and is history.
        for obj in queryset:
            self.delete_model(request, obj)


def _image_preview(url: str) -> str:
    if not url:
        return "-"
    return format_html(
        '<img src="{}" alt="" style="max-height: 6rem; max-width: 16rem; border-radius: 4px">',
        url,
    )


def _file_url(value: Any) -> str:
    try:
        return str(value.url) if value else ""
    except ValueError:
        return ""


# site settings


class OpeningHoursInline(KarniInlineMixin, TabularInline):
    model = OpeningHours
    fields = ("days", "times", "order")
    extra = 0


class SocialLinkInline(KarniInlineMixin, TabularInline):
    model = SocialLink
    formfield_overrides = URL_FIELDS
    fields = ("name", "url", "order")
    extra = 0


class SiteSettingsAdmin(SiteAdmin):
    """The one row of the site's details: the list opens it directly."""

    inlines: ClassVar[list[Any]] = [OpeningHoursInline, SocialLinkInline]
    readonly_fields = ("logo_preview", "favicon_preview", "share_image_preview")

    def get_fieldsets(self, request: HttpRequest, obj: Any = None) -> Any:
        own = {f.name for f in self.model._meta.concrete_fields if f.editable}
        known = {
            "name",
            "tagline",
            "logo",
            "favicon",
            "share_image",
            "address",
            "phone",
            "phone_link",
            "email",
            "map_url",
        }
        base = {"id", "created_at", "updated_at", "deleted_at", "created_by", "updated_by"}
        extra = sorted(own - known - base - {"singleton", "seeded"})
        fieldsets: list[tuple[Any, dict[str, Any]]] = [
            (None, {"fields": ("name", "tagline")}),
            (
                _("Images"),
                {
                    "fields": (
                        "logo",
                        "logo_preview",
                        "favicon",
                        "favicon_preview",
                        "share_image",
                        "share_image_preview",
                    )
                },
            ),
            (_("Contact"), {"fields": ("address", "phone", "phone_link", "email", "map_url")}),
        ]
        if extra:
            fieldsets.append((_("More"), {"fields": tuple(extra)}))
        return fieldsets

    def _preview(self, obj: Any, field: str) -> str:
        from karni_site.sitesettings import image_url

        url = _file_url(getattr(obj, field, None))
        if not url and obj is not None:
            url = image_url(obj, field)
        return _image_preview(url)

    @admin.display(description=_("logo shown"))
    def logo_preview(self, obj: Any) -> str:
        return self._preview(obj, "logo")

    @admin.display(description=_("favicon shown"))
    def favicon_preview(self, obj: Any) -> str:
        return self._preview(obj, "favicon")

    @admin.display(description=_("share image shown"))
    def share_image_preview(self, obj: Any) -> str:
        return self._preview(obj, "share_image")

    def has_add_permission(self, request: HttpRequest, *args: Any) -> bool:
        return not self.model._default_manager.exists() and super().has_add_permission(
            request, *args
        )

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def changelist_view(self, request: HttpRequest, extra_context: Any = None) -> HttpResponse:
        """The list of one row is that row: open it (or the empty form)."""
        if not self.has_view_or_change_permission(request):
            return super().changelist_view(request, extra_context)
        row = self.model._default_manager.first()
        opts = self.model._meta
        name = self.admin_site.name
        if row is not None:
            url = reverse(f"{name}:{opts.app_label}_{opts.model_name}_change", args=[row.pk])
        elif self.has_add_permission(request):
            url = reverse(f"{name}:{opts.app_label}_{opts.model_name}_add")
        else:
            return super().changelist_view(request, extra_context)
        return HttpResponseRedirect(url)


# page content


class BlockForm(forms.ModelForm):
    """A text block as the text a client reads, an image block as an upload and its alt."""

    text = forms.CharField(
        label=_("text"), required=False, widget=forms.Textarea(attrs={"rows": 4})
    )

    class Meta:
        model = Block
        fields = ("image", "alt")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["text"].initial = to_editing(self.instance.html or "")
        self.fields["text"].help_text = self.text_help()

    def text_help(self) -> str:
        """The text field's help: line breaks, the highlight marker and the tags a client types.

        The admin prints a field's help as HTML, so the tag names are escaped and show as
        a client types them (left as markup, an open ``<b>`` made the rest of the form
        bold). Override it to say something else, and escape what is not markup.
        """
        from karni_site.sanitize import highlight

        mark = highlight()
        if mark.marker and mark.tag:
            text = _(
                "A new line is a line break. Put %(marker)s around words to highlight them: "
                "%(marker)swords%(marker)s. Bold <b>, italic <em> and links <a href> are kept."
            ) % {"marker": mark.marker}
        else:
            text = str(
                _("A new line is a line break. Bold <b>, italic <em> and links <a href> are kept.")
            )
        return escape(text)

    def save(self, commit: bool = True) -> Any:
        block = self.instance
        if block.kind == Block.Kind.TEXT and "text" in self.cleaned_data:
            submitted = str(self.cleaned_data.get("text") or "")
            if submitted.strip() == to_editing(block.default_html).strip():
                block.html = block.default_html  # unchanged: it keeps following the template
            elif submitted.strip() != to_editing(block.html).strip():
                block.html = from_editing(submitted)
        return super().save(commit)


#: The query value of each status of :func:`karni_site.orphans.classify`.
_IN_TEMPLATE = {"yes": True, "no": False, "unseen": None}


class InTemplateFilter(admin.SimpleListFilter):
    """Blocks by whether a template still names them (:mod:`karni_site.orphans`)."""

    title = _("in a template")
    parameter_name = "in_template"

    def lookups(self, request: HttpRequest, model_admin: Any) -> list[tuple[str, Any]]:
        return [
            ("yes", _("Yes")),
            ("no", _("No: no page shows it")),
            ("unseen", _("Not seen: a key built at run time may be it")),
        ]

    def queryset(self, request: HttpRequest | None, queryset: QuerySet[Any]) -> QuerySet[Any]:
        value = self.value()
        if value not in _IN_TEMPLATE:
            return queryset
        if _IN_TEMPLATE[value] is None:
            return queryset.filter(in_template__isnull=True)
        return queryset.filter(in_template=_IN_TEMPLATE[value])


def _simple() -> bool:
    from karni.admin.simple import enabled

    return enabled()


def page_name(page: str) -> str:
    """A page's name for people: ``KARNI_ADMIN_SIMPLE["pages"]``, else its key in words.

    ``"get_involved"`` is *Get involved* unless the setting names it otherwise.
    """
    from karni.admin.simple import config

    names = (config() or {}).get("pages") or {}
    return str(names.get(page) or page.replace("_", " ").replace(".", " ").strip().capitalize())


class PageNameFilter(admin.SimpleListFilter):
    """Blocks by page, each page by its name (:func:`page_name`). The simple admin's filter."""

    title = _("page")
    parameter_name = "page__exact"

    def lookups(self, request: HttpRequest, model_admin: Any) -> list[tuple[str, str]]:
        pages = Block.objects.order_by("page").values_list("page", flat=True).distinct()
        return [(page, page_name(page)) for page in pages]

    def queryset(self, request: HttpRequest | None, queryset: QuerySet[Any]) -> QuerySet[Any]:
        return queryset.filter(page=self.value()) if self.value() else queryset


class KindNameFilter(admin.SimpleListFilter):
    """Blocks by kind, in plain words: words or pictures. The simple admin's filter."""

    title = _("type")
    parameter_name = "kind__exact"

    def lookups(self, request: HttpRequest, model_admin: Any) -> list[tuple[str, Any]]:
        return [(str(Block.Kind.TEXT), _("Words")), (str(Block.Kind.IMAGE), _("Pictures"))]

    def queryset(self, request: HttpRequest | None, queryset: QuerySet[Any]) -> QuerySet[Any]:
        return queryset.filter(kind=self.value()) if self.value() else queryset


class DesignNewerFilter(admin.SimpleListFilter):
    """Edited blocks whose template text changed after the edit (``Block.newer_html``)."""

    title = _("the design has newer text")
    parameter_name = "design_newer"

    def lookups(self, request: HttpRequest, model_admin: Any) -> list[tuple[str, Any]]:
        return [("yes", _("Yes"))]

    def queryset(self, request: HttpRequest | None, queryset: QuerySet[Any]) -> QuerySet[Any]:
        if self.value() == "yes":
            return queryset.filter(kind=Block.Kind.TEXT).exclude(newer_html="")
        return queryset


def diff_html(before: str, after: str) -> str:
    """The words of ``after`` with what changed from ``before`` as ``<del>`` and ``<ins>``."""
    from karni_site.review.content import diff_parts

    tags = {"same": ("", ""), "old": ("<del>", "</del>"), "new": ("<ins>", "</ins>")}
    return "".join(
        tags[kind][0] + escape(text) + tags[kind][1] for kind, text in diff_parts(before, after)
    )


class BlockAdmin(SiteAdmin):
    """Every editable piece of the site's pages, grouped by page.

    *in a template* marks a block whose key no template names any more (an
    orphan: no page shows it) and one the template scan cannot judge (not
    seen), and filters on it (:mod:`karni_site.orphans`). The form of an
    orphan says that an edit changes nothing on the site.

    *only for* names the role a template keeps a block for (``role=``): to
    everyone else its form is read-only and *Reset* leaves it alone, and a
    holder's change opens the confirmation page (:mod:`karni_site.guard`).
    """

    form = BlockForm
    change_form_template = "karni_site/admin/block_change_form.html"
    list_display = (
        "key",
        "kind",
        "in_template",
        "kept_for",
        "shows",
        "changed",
        "design",
        "updated_at",
    )
    list_display_links = ("key",)
    list_filter = ("page", "kind", InTemplateFilter, DesignNewerFilter)
    search_fields = ("key", "html", "alt")
    ordering = ("page", "position", "key")
    readonly_fields = ("key", "page", "shows", "template_default")
    actions = ("reset_to_template", "take_design_text")
    actions_detail = ("compare_design",)

    def get_queryset(self, request: HttpRequest) -> QuerySet[Any]:
        """The blocks, each with ``in_template``: ``True``, ``False`` (an orphan) or ``None``."""
        from django.db.models import BooleanField, Case, Value, When

        from karni_site.orphans import classify

        queryset = super().get_queryset(request)
        statuses = classify(queryset.values_list("key", flat=True))
        orphans = [key for key, status in statuses.items() if status is False]
        unseen = [key for key, status in statuses.items() if status is None]
        return queryset.annotate(
            in_template=Case(
                When(key__in=orphans, then=Value(False)),
                When(key__in=unseen, then=Value(None)),
                default=Value(True),
                output_field=BooleanField(null=True),
            )
        )

    @admin.display(description=_("in a template"), boolean=True, ordering="in_template")
    def in_template(self, obj: Block) -> bool | None:
        found: bool | None = getattr(obj, "in_template", None)
        return found

    @admin.display(description=_("only for"))
    def kept_for(self, obj: Block) -> str:
        from karni_site.guard import kept_for

        return kept_for(obj) or "-"

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """A block a template keeps for a role changes only for its holders (SITE060)."""
        if not super().has_change_permission(request, obj):
            return False
        if obj is None:
            return True
        from karni_site.guard import may_change

        return may_change(request.user, obj)

    def _render_block_form(
        self,
        request: HttpRequest,
        context: dict[str, Any],
        add: bool = False,
        change: bool = False,
        form_url: str = "",
        obj: Any = None,
    ) -> Any:
        if obj is not None and obj.design_has_newer_text:
            url = reverse(f"{self.admin_site.name}:karni_site_block_compare_design", args=[obj.pk])
            self.message_user(
                request,
                format_html(
                    '{} <a href="{}">{}</a>',
                    _("The design has newer text for this block than the text shown."),
                    url,
                    _("Compare with the design"),
                ),
                messages.WARNING,
            )
        from karni_site.guard import kept_for, may_change

        role = kept_for(obj) if obj is not None else ""
        if role and not may_change(request.user, obj):
            self.message_user(
                request,
                _(
                    "Only the %(role)s role changes this block: the site keeps it for them. "
                    "Ask one of them."
                )
                % {"role": role},
                messages.INFO,
            )
        elif role:
            self.message_user(
                request,
                _(
                    "Only the %(role)s role changes this block. After you save, you confirm "
                    "the change, and everyone with the role is emailed about it."
                )
                % {"role": role},
                messages.INFO,
            )
        if obj is not None and getattr(obj, "in_template", True) is False:
            self.message_user(
                request,
                _(
                    "No page shows this block: no template names its key any more, so a change "
                    "here changes nothing visitors see."
                ),
                messages.WARNING,
            )
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_list_display(self, request: HttpRequest) -> Any:
        shown = super().get_list_display(request)
        if not _simple():
            return shown
        # What it shows and where; the row actions column (not a name) stays last.
        return ["shows", "on_page", "changed", *(c for c in shown if not isinstance(c, str))]

    def get_list_display_links(self, request: HttpRequest, list_display: Any) -> Any:
        if _simple():
            return ("shows",)
        return super().get_list_display_links(request, list_display)

    def get_list_filter(self, request: HttpRequest) -> Any:
        if _simple():
            return [PageNameFilter, KindNameFilter]
        return super().get_list_filter(request)

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        fields = tuple(super().get_readonly_fields(request, obj))
        return (*fields, "on_page") if _simple() and "on_page" not in fields else fields

    def get_form(
        self, request: HttpRequest, obj: Any = None, change: bool = False, **kwargs: Any
    ) -> Any:
        form = super().get_form(request, obj, change, **kwargs)
        if _simple():
            labels = {"text": _("Words"), "alt": _("Picture description")}
            for name, label in labels.items():
                if name in form.base_fields:
                    # A copy: a declared field is shared with the form class itself.
                    field = copy.deepcopy(form.base_fields[name])
                    field.label = label
                    form.base_fields[name] = field
        return form

    @admin.display(description=_("page"), ordering="page")
    def on_page(self, obj: Block) -> str:
        return page_name(obj.page)

    def get_urls(self) -> Any:
        """The block URLs, plus *Preview* (:mod:`karni_site.preview`)."""
        from django.urls import path

        preview = path(
            "<path:object_id>/preview/",
            self.admin_site.admin_view(self.preview_view),
            name="karni_site_block_preview",
        )
        return [preview, *super().get_urls()]

    def preview_view(self, request: HttpRequest, object_id: str) -> HttpResponse:
        """POST the block's form: the page that shows the block, with the unsaved text.

        Nothing is saved. Only for a text block the user may change.
        """
        from django.core.exceptions import PermissionDenied
        from django.http import Http404, HttpResponseNotAllowed

        from karni_site import preview
        from karni_site.sanitize import clean, from_editing

        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        block = self.get_object(request, object_id)
        if block is None or block.kind != Block.Kind.TEXT:
            raise Http404
        if not self.has_change_permission(request, block):
            raise PermissionDenied
        submitted = str(request.POST.get("text") or "")
        if submitted.strip() == to_editing(block.default_html).strip():
            html = block.default_html
        else:
            html = clean(from_editing(submitted))
        path = str(request.POST.get("preview_path") or "") or None
        return preview.render(request, block.key, html, path)

    def render_change_form(
        self,
        request: HttpRequest,
        context: dict[str, Any],
        add: bool = False,
        change: bool = False,
        form_url: str = "",
        obj: Any = None,
    ) -> Any:
        """The form, with *Preview* for a text block the user may change."""
        from django.urls import reverse

        if (
            obj is not None
            and obj.kind == Block.Kind.TEXT
            and self.has_change_permission(request, obj)
        ):
            context["karni_site_preview_url"] = reverse(
                f"{self.admin_site.name}:karni_site_block_preview", args=[obj.pk]
            )
        return self._render_block_form(request, context, add, change, form_url, obj)

    def get_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        from karni_site.guard import may_change

        first = "on_page" if _simple() else "key"
        if obj is not None and obj.kind == Block.Kind.IMAGE:
            return (first, "shows", "image", "alt", "template_default")
        if obj is not None and not may_change(request.user, obj):
            return (first, "shows", "template_default")  # read-only: what it shows is the text
        return (first, "text", "shows", "template_default")

    def get_fieldsets(self, request: HttpRequest, obj: Any = None) -> Any:
        return [(None, {"fields": self.get_fields(request, obj)})]

    def has_add_permission(self, request: HttpRequest, *args: Any) -> bool:
        return False  # a block comes from a template's {% editable %}

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        if _simple():
            return False  # the simple admin: a page makes its blocks again
        return super().has_delete_permission(request, obj)

    @admin.display(description=_("shows"))
    def shows(self, obj: Block) -> str:
        if obj.kind == Block.Kind.IMAGE:
            return _image_preview(_file_url(obj.image) or obj.default_src)
        from html import unescape

        from django.utils.html import strip_tags

        return Truncator(unescape(strip_tags(obj.html))).chars(90)

    @admin.display(description=_("the template's version"))
    def template_default(self, obj: Block) -> str:
        if obj.kind == Block.Kind.IMAGE:
            return format_html("{}<br>{}", _image_preview(obj.default_src), obj.default_alt)
        return to_editing(obj.default_html)

    @admin.display(description=_("changed"), boolean=True)
    def changed(self, obj: Block) -> bool:
        return obj.edited

    @admin.display(description=_("the design"))
    def design(self, obj: Block) -> str:
        if not obj.design_has_newer_text:
            return ""
        url = reverse(f"{self.admin_site.name}:karni_site_block_compare_design", args=[obj.pk])
        return format_html('<a href="{}">{}</a>', url, _("has newer text"))

    def has_design_text_permission(self, request: HttpRequest, object_id: Any = None) -> bool:
        """The compare button: on an edited block whose design text is newer, for an editor."""
        if object_id is None:
            return bool(self.has_change_permission(request))
        block = Block.objects.filter(pk=object_id).first()
        return bool(
            block is not None
            and block.design_has_newer_text
            and self.has_change_permission(request, block)
        )

    @action(
        description=_("Compare with the design"),
        url_path="design-text",
        permissions=["design_text"],
        icon="compare",
    )
    def compare_design(self, request: HttpRequest, object_id: str) -> HttpResponse:
        """Both texts and the words that differ, then: take the design's text or keep the edit."""
        block = self.get_object(request, object_id)
        if block is None:
            raise Http404
        if not self.has_change_permission(request, block):
            raise PermissionDenied
        opts = self.model._meta
        change_url = reverse(
            f"{self.admin_site.name}:{opts.app_label}_{opts.model_name}_change", args=[block.pk]
        )
        if request.method == "POST":
            from karni.exceptions import KarniWriteDeferred

            choice = request.POST.get("choice")
            try:
                if choice == "take":
                    block.take_newer_text()
                    self.message_user(
                        request, _("The block shows the design's text."), messages.SUCCESS
                    )
                elif choice == "keep":
                    block.keep_edit()
                    self.message_user(
                        request, _("The block keeps its text. The mark is gone."), messages.SUCCESS
                    )
            except KarniWriteDeferred as exc:  # kept for a role: it waits for a confirmation
                self._defer(request, exc)
                return self._deferred_redirect(request) or HttpResponseRedirect(change_url)
            return HttpResponseRedirect(change_url)
        shown, newer = to_editing(block.html), to_editing(block.newer_html)
        context = {
            **self.admin_site.each_context(request),
            "opts": opts,
            "title": _("Compare with the design: %(key)s") % {"key": block.key},
            "block": block,
            "shown": shown,
            "newer": newer,
            "edited_from": to_editing(block.default_html),
            "difference": diff_html(shown, newer),
            "pending": bool(block.design_has_newer_text),
            "change_url": change_url,
        }
        return TemplateResponse(request, "karni_site/admin/design_text.html", context)

    @admin.action(description=_("Take the design's newer text"), permissions=["change"])
    def take_design_text(self, request: HttpRequest, queryset: QuerySet[Any]) -> None:
        from karni.exceptions import KarniWriteDeferred

        from karni_site.guard import may_change

        count, kept, held = 0, [], 0
        for block in queryset:
            if not block.design_has_newer_text:
                continue
            if not may_change(request.user, block):
                kept.append(block.key)
                continue
            try:
                block.take_newer_text()
            except KarniWriteDeferred:
                held += 1  # kept for a role: it waits for a confirmation
                continue
            count += 1
        self.message_user(
            request,
            _("%(count)d block(s) show the design's text.") % {"count": count},
            messages.SUCCESS,
        )
        if held:
            self.message_user(
                request,
                _(
                    "%(count)d block(s) only a role changes wait for a confirmation: see "
                    "Pending changes."
                )
                % {"count": held},
                messages.INFO,
            )
        if kept:
            self.message_user(
                request,
                _("Left as they are, kept for a role you do not hold: %(keys)s.")
                % {"keys": ", ".join(kept)},
                messages.WARNING,
            )

    @admin.action(description=_("Reset to the template's text or image"), permissions=["change"])
    def reset_to_template(self, request: HttpRequest, queryset: QuerySet[Any]) -> None:
        from karni.exceptions import KarniWriteDeferred

        from karni_site.guard import may_change

        count, kept, held = 0, [], 0
        for block in queryset:
            if not block.edited:
                continue
            if not may_change(request.user, block):
                kept.append(block.key)
                continue
            block.html, block.alt = block.default_html, block.default_alt
            block.image = ""
            try:
                block.save()
            except KarniWriteDeferred:
                held += 1  # kept for a role: it waits for a confirmation
                continue
            count += 1
        self.message_user(
            request,
            _("%(count)d block(s) follow the template again.") % {"count": count},
            messages.SUCCESS,
        )
        if held:
            self.message_user(
                request,
                _(
                    "%(count)d block(s) only a role changes wait for a confirmation: see "
                    "Pending changes."
                )
                % {"count": held},
                messages.INFO,
            )
        if kept:
            self.message_user(
                request,
                _("Left as they are, kept for a role you do not hold: %(keys)s.")
                % {"keys": ", ".join(kept)},
                messages.WARNING,
            )


# menus


def _target_choices() -> list[Any]:
    pages = [(f"route:{name}", f"{path}  ({name})") for name, path in routes.site_pages()]
    choices: list[Any] = [("", "---------"), (str(_("Pages")), pages)]
    for model in routes.linkable_models():
        content_type = ContentType.objects.get_for_model(model)
        rows = [
            (f"object:{content_type.pk}:{row.pk}", str(row))
            for row in model._default_manager.all()[:200]
        ]
        if rows:
            choices.append((str(model._meta.verbose_name_plural).capitalize(), rows))
    choices.append(("url", _("The address below")))
    return choices


def _model_choices() -> list[tuple[str, str]]:
    return [("", "---------")] + [
        (
            str(ContentType.objects.get_for_model(model).pk),
            str(model._meta.verbose_name_plural).capitalize(),
        )
        for model in routes.linkable_models()
    ]


class MenuItemForm(forms.ModelForm):
    """One menu row: a single "goes to" choice instead of four fields."""

    goes_to = forms.ChoiceField(label=_("goes to"), required=False)
    children = forms.ChoiceField(
        label=_("children from"),
        required=False,
        help_text=_(
            "Adds one item per row, kept in step with the rows. With no title and no address, "
            "the rows take this item's place."
        ),
    )

    class Meta:
        model = MenuItem
        fields = ("title", "parent", "url", "suffix", "new_tab", "enabled", "order")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        choices = list(getattr(self, "target_choices", None) or _target_choices())
        item = self.instance
        current = ""
        if item.route:
            current = f"route:{item.route}"
            known = {value for group in choices[1:2] for value, _label in group[1]}
            if current not in known:
                choices.insert(1, (current, item.route))
        elif item.content_type_id and item.object_id:
            current = f"object:{item.content_type_id}:{item.object_id}"
        elif item.url:
            current = "url"
        self.fields["goes_to"].choices = choices
        self.fields["goes_to"].initial = current
        self.fields["children"].choices = list(
            getattr(self, "model_choices", None) or _model_choices()
        )
        self.fields["children"].initial = (
            str(item.children_from_id) if item.children_from_id else ""
        )

    def clean(self) -> dict[str, Any]:
        data = super().clean()
        item = self.instance
        goes_to = str(data.get("goes_to") or "")
        item.route, item.route_kwargs = "", {}
        item.content_type, item.object_id = None, ""
        if goes_to.startswith("route:"):
            item.route = goes_to.removeprefix("route:")
            data["url"] = ""
        elif goes_to.startswith("object:"):
            _kind, content_type, object_id = goes_to.split(":", 2)
            item.content_type = ContentType.objects.get_for_id(int(content_type))
            item.object_id = object_id
            data["url"] = ""
        children = str(data.get("children") or "")
        item.children_from = ContentType.objects.get_for_id(int(children)) if children else None
        return data


class MenuItemInline(KarniInlineMixin, TabularInline):
    model = MenuItem
    form = MenuItemForm
    fields = (
        "title",
        "goes_to",
        "url",
        "suffix",
        "parent",
        "children",
        "order",
        "new_tab",
        "enabled",
    )
    extra = 0
    fk_name = "menu"

    def get_formset(self, request: HttpRequest, obj: Any = None, **kwargs: Any) -> Any:
        self._menu = obj
        formset = super().get_formset(request, obj, **kwargs)
        # The choices once per page, not once per row.
        formset.form = type(
            "MenuItemRowForm",
            (formset.form,),
            {"target_choices": _target_choices(), "model_choices": _model_choices()},
        )
        return formset

    def formfield_for_foreignkey(
        self, db_field: models.ForeignKey, request: HttpRequest, **kwargs: Any
    ) -> Any:
        if db_field.name == "parent":
            menu = getattr(self, "_menu", None)
            kwargs["queryset"] = (
                MenuItem.objects.filter(menu=menu) if menu is not None else MenuItem.objects.none()
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class MenuAdmin(SiteAdmin):
    """A menu and its items, edited together."""

    list_display = ("name", "title", "item_count", "updated_at")
    search_fields = ("name", "title")
    fields = ("name", "title")
    inlines: ClassVar[list[Any]] = [MenuItemInline]

    @admin.display(description=_("items"))
    def item_count(self, obj: Menu) -> int:
        return obj.items.count()


# redirects and page SEO


class RedirectAdmin(SiteAdmin):
    list_display = ("old_path", "new_url", "status", "updated_at")
    list_filter = ("status",)
    search_fields = ("old_path", "new_url")
    fields = ("old_path", "new_url", "status")


class PageSeoForm(forms.ModelForm):
    route = forms.ChoiceField(label=_("page"), required=False)

    class Meta:
        model = PageSeo
        fields = ("route", "path", "title", "description", "share_image", "noindex")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        choices: list[tuple[str, str]] = [("", "---------")] + [
            (name, f"{path}  ({name})") for name, path in routes.site_pages()
        ]
        current = self.instance.route
        if current and current not in {value for value, _label in choices}:
            choices.append((current, current))
        self.fields["route"].choices = choices
        self.fields["path"].help_text = _("Or one address, from the first slash: /services/web/.")


class PageSeoAdmin(SiteAdmin):
    form = PageSeoForm
    list_display = ("__str__", "title", "noindex", "updated_at")
    list_filter = ("noindex",)
    search_fields = ("route", "path", "title", "description")
    fields = ("route", "path", "title", "description", "share_image", "noindex")


admin.site.register(settings_model(), SiteSettingsAdmin)
admin.site.register(Block, BlockAdmin)
admin.site.register(Menu, MenuAdmin)
admin.site.register(Redirect, RedirectAdmin)
admin.site.register(PageSeo, PageSeoAdmin)
