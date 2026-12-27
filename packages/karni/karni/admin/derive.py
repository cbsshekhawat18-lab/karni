"""Pure derivation rules that turn a model into Django admin options.

Every function here is a module-level pure function so a project can import
and reuse any single rule. :class:`karni.admin.base.KarniAdminMixin` exposes a
matching classmethod hook for each one (``derive_list_display`` and friends)
that simply delegates here — subclass :data:`karni.admin.KarniModelAdmin` and
override the hook to change one rule per project without touching the rest.

Caps are read from settings on every call (``KARNI_ADMIN_LIST_DISPLAY_MAX``,
``KARNI_ADMIN_LIST_FILTER_MAX``, ``KARNI_ADMIN_SEARCH_MAX``), so
``override_settings`` works in tests and projects can tune them in
``settings.py``.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.conf import settings
from django.contrib import admin
from django.core.exceptions import FieldDoesNotExist
from django.db import models

from karni.admin.soft_delete import SoftDeleteListFilter
from karni.models import SoftDeleteModel

AUDIT_FIELDS = frozenset(
    {"id", "created_at", "updated_at", "deleted_at", "created_by", "updated_by"}
)
"""Field names treated as audit metadata: hidden from displays, kept read-only.

Override / escape hatch: per model, set explicit values on ``class AdminMeta``
(``list_display``, ``read_only``, …) — those always win over derivation.
"""

DEFAULT_LIST_DISPLAY_MAX = 6
DEFAULT_LIST_FILTER_MAX = 6
DEFAULT_SEARCH_MAX = 5

#: A single ``list_filter`` entry as Django admin accepts it.
FilterSpec = str | tuple[str, type[admin.FieldListFilter]] | type[admin.SimpleListFilter]

_DISPLAY_EXCLUDED_TYPES = (
    models.TextField,
    models.JSONField,
    models.FileField,  # covers ImageField
    models.BinaryField,
)
_DISPLAY_INCLUDED_TYPES = (
    models.CharField,  # covers Slug/Email/URL
    models.IntegerField,  # covers Small/Big/Positive*/Auto*
    models.DecimalField,
    models.FloatField,
    models.BooleanField,
    models.DateField,  # covers DateTimeField
    models.ForeignKey,  # covers OneToOneField
)


def _int_setting(name: str, default: int) -> int:
    """Read a positive-int cap from settings, falling back to ``default``."""
    return int(getattr(settings, name, default))


def admin_meta(model: type[models.Model]) -> type | None:
    """Return the model's inner ``class AdminMeta``, or ``None``.

    ``AdminMeta`` is the per-model override convention (mirroring ``APIMeta``):
    any attribute it defines beats the derived default for that model only.
    """
    meta = getattr(model, "AdminMeta", None)
    return meta if isinstance(meta, type) else None


#: ``AdminMeta`` options that become the ``ModelAdmin`` attribute of the same name.
ADMIN_META_PASSTHROUGH = (
    "list_display",
    "list_filter",
    "search_fields",
    "date_hierarchy",
    "ordering",
)


def simple_options() -> dict[str, Any]:
    """Experimental. What ``AdminMeta.simple = True`` sets, under the options the model sets.

    No date drill-down, no import or export, and rows sorted by dragging
    ``position`` (hidden). Escape hatch: set any of them in ``AdminMeta`` or
    its ``extra``, which win.
    """
    return {
        "date_hierarchy": None,
        "karni_transfer": False,
        "ordering_field": "position",
        "hide_ordering_field": True,
    }


def admin_meta_options(model: type[models.Model]) -> dict[str, Any]:
    """The ``ModelAdmin`` attributes the model's ``AdminMeta`` sets, by name.

    ``list_display``, ``list_filter``, ``search_fields``, ``date_hierarchy`` and
    ``ordering`` as they are, ``read_only`` as ``karni_read_only`` (it extends
    the derived ``readonly_fields``), ``per_page`` as ``list_per_page``,
    ``per_page_choices`` as ``karni_per_page_choices``, ``can_add`` and
    ``can_delete`` as ``karni_can_add`` and ``karni_can_delete``, ``simple`` as
    :func:`simple_options` (under the others), then every
    entry of ``extra``, which wins over the others. ``exclude``, ``register``,
    ``inline_on`` and ``mixins`` are not admin attributes and are not here.

    Every Karni admin applies this when it is built, the derived one and a
    subclass registered by hand alike
    (:meth:`karni.admin.base.KarniAdminMixin.admin_meta_options`).
    """
    meta = admin_meta(model)
    if meta is None:
        return {}
    options: dict[str, Any] = simple_options() if getattr(meta, "simple", False) else {}
    options.update(
        {name: getattr(meta, name) for name in ADMIN_META_PASSTHROUGH if hasattr(meta, name)}
    )
    if hasattr(meta, "read_only"):
        options["karni_read_only"] = tuple(meta.read_only or ())
    per_page = getattr(meta, "per_page", None)
    if per_page is not None:
        options["list_per_page"] = int(per_page)
    choices = getattr(meta, "per_page_choices", None)
    if choices:
        options["karni_per_page_choices"] = tuple(int(n) for n in choices)
    for action in ("add", "delete"):
        if hasattr(meta, f"can_{action}"):
            options[f"karni_can_{action}"] = bool(getattr(meta, f"can_{action}"))
    options.update(dict(getattr(meta, "extra", None) or {}))
    return options


def admin_meta_allows(model: type[models.Model], action: str) -> bool:
    """``False`` when the model's ``AdminMeta`` sets ``can_add`` or ``can_delete`` to ``False``.

    ``action`` is ``"add"`` or ``"delete"``. The inlines of the model read it
    (:class:`karni.admin.inlines.KarniInlineMixin`), as its own admin reads
    ``karni_can_add`` and ``karni_can_delete``.
    """
    return bool(getattr(admin_meta(model), f"can_{action}", True))


def admin_meta_mixins(model: type[models.Model]) -> tuple[type, ...]:
    """The classes ``AdminMeta.mixins`` names, in order: dotted paths imported, classes kept.

    The derived admin puts them in front of its own class
    (:func:`karni.admin.base.build_model_admin`). A path that cannot be
    imported, a value that is not a class, or ``mixins`` that is not a list
    raises ``E306`` with the model and the entry.
    """
    from django.utils.module_loading import import_string

    from karni.exceptions import KarniImproperlyConfigured

    meta = admin_meta(model)
    declared = getattr(meta, "mixins", None) if meta is not None else None
    if not declared:
        return ()
    label = model._meta.label
    if isinstance(declared, str) or not isinstance(declared, list | tuple):
        raise KarniImproperlyConfigured(
            f"{label}.AdminMeta.mixins is {declared!r}, and it must be a list of classes or "
            f"dotted paths: mixins = [{declared!r}].",
            code="E306",
        )
    found: list[type] = []
    for entry in declared:
        value = entry
        if isinstance(entry, str):
            try:
                value = import_string(entry)
            except ImportError as exc:
                raise KarniImproperlyConfigured(
                    f"{label}.AdminMeta.mixins names {entry!r}, which cannot be imported: {exc}",
                    code="E306",
                ) from exc
        if not isinstance(value, type):
            raise KarniImproperlyConfigured(
                f"{label}.AdminMeta.mixins names {entry!r}, which is not a class "
                f"(it is a {type(value).__name__}).",
                code="E306",
            )
        found.append(value)
    return tuple(found)


def is_password_field(field: models.Field) -> bool:
    """True for password-ish fields, which are never displayed or searched.

    Override / escape hatch: expose one deliberately via
    ``AdminMeta.list_display`` / ``AdminMeta.extra`` on the model.
    """
    return "password" in field.name


def password_field_names(model: type[models.Model]) -> tuple[str, ...]:
    """Names of password-ish concrete fields, excluded from derived admin forms."""
    return tuple(f.name for f in model._meta.fields if is_password_field(f))


def _skip_always(field: models.Field) -> bool:
    return field.name in AUDIT_FIELDS or is_password_field(field)


#: Names that say what a row is, shown first by :func:`derive_list_display`.
NAME_FIELDS = ("name", "title", "label", "display_name", "full_name", "subject")


def derive_list_display(model: type[models.Model]) -> list[str]:
    """Derive ``list_display``: the name first, the key fields, then the updated time.

    Candidates are the scalar-ish concrete fields in declaration order:
    Char/Slug/Email/URL, integer family, Decimal, Float, Boolean, Date/DateTime
    and FK fields (choices are fine), never Text, JSON, File, Image, M2M,
    binary or UUID fields, audit fields, or password-ish fields. A field named
    ``name``, ``title``, ``label``, ``display_name``, ``full_name`` or
    ``subject`` goes first. A model with ``updated_at`` ends with it. The list
    is capped at ``KARNI_ADMIN_LIST_DISPLAY_MAX`` (default 6, the updated time
    included) and falls back to ``["__str__"]`` when nothing qualifies.
    """
    max_items = _int_setting("KARNI_ADMIN_LIST_DISPLAY_MAX", DEFAULT_LIST_DISPLAY_MAX)
    names: list[str] = []
    has_updated = False
    for field in model._meta.fields:
        if field.name == "updated_at":
            has_updated = True
        if _skip_always(field):
            continue
        if field.primary_key and isinstance(field, models.UUIDField):
            continue
        if isinstance(field, _DISPLAY_EXCLUDED_TYPES):
            continue
        if isinstance(field, _DISPLAY_INCLUDED_TYPES):
            names.append(field.name)
    first = next((n for n in NAME_FIELDS if n in names), None)
    if first is not None:
        names.remove(first)
        names.insert(0, first)
    room = max_items - (1 if has_updated and max_items > 1 else 0)
    names = names[:room]
    if has_updated and max_items > 1 and names:
        names.append("updated_at")
    return names or ["__str__"]


def derive_help(model: type[models.Model]) -> str:
    """The line that says what ``model`` is for: ``class Karni: help``, nothing else.

    The docstring is for developers and never shown to the people who run the
    app (Django's generated ``Name(id, name)`` least of all). Returns ``""``
    without a ``help`` option.
    """
    from karni.meta import karni_option

    declared = karni_option(model, "help", None)
    if declared:
        return str(declared).strip().replace("``", "")
    return ""


def technical_fields(model: type[models.Model], names: Iterable[str]) -> list[str]:
    """The names among ``names`` that are technical (ids, timestamps, internal keys).

    The audit fields (:data:`AUDIT_FIELDS`), any other field the form cannot
    edit (``editable=False``: a generated token, a counter) and the primary
    key. The admin shows them read-only in a collapsed *Details* section.
    """
    technical: list[str] = []
    for name in names:
        try:
            field = model._meta.get_field(name)
        except FieldDoesNotExist:
            continue
        if name in AUDIT_FIELDS or not getattr(field, "editable", True) or field.primary_key:
            technical.append(name)
    return technical


def derive_list_filter(model: type[models.Model]) -> list[FilterSpec]:
    """Derive ``list_filter``: booleans, choice fields, FKs, then date fields.

    FKs become ``(name, admin.RelatedOnlyFieldListFilter)`` tuples. Capped at
    ``KARNI_ADMIN_LIST_FILTER_MAX`` (default 6). Soft-delete models get
    :class:`karni.admin.soft_delete.SoftDeleteListFilter` prepended, not
    counted against the cap.
    """
    max_items = _int_setting("KARNI_ADMIN_LIST_FILTER_MAX", DEFAULT_LIST_FILTER_MAX)
    booleans: list[FilterSpec] = []
    with_choices: list[FilterSpec] = []
    foreign_keys: list[FilterSpec] = []
    dates: list[FilterSpec] = []
    for field in model._meta.fields:
        if _skip_always(field):
            continue
        if isinstance(field, models.BooleanField):
            booleans.append(field.name)
        elif field.choices:
            with_choices.append(field.name)
        elif isinstance(field, models.ForeignKey):
            foreign_keys.append((field.name, admin.RelatedOnlyFieldListFilter))
        elif isinstance(field, models.DateField):
            dates.append(field.name)
    entries: list[FilterSpec] = [*booleans, *with_choices, *foreign_keys, *dates][:max_items]
    if issubclass(model, SoftDeleteModel):
        entries.insert(0, SoftDeleteListFilter)
    return entries


def derive_search_fields(model: type[models.Model]) -> list[str]:
    """Derive ``search_fields``: char-ish and text fields without choices.

    Skips password-ish and audit fields; capped at ``KARNI_ADMIN_SEARCH_MAX``
    (default 5). Non-empty search fields also make the model an autocomplete
    target (see :func:`derive_autocomplete_fields`).
    """
    max_items = _int_setting("KARNI_ADMIN_SEARCH_MAX", DEFAULT_SEARCH_MAX)
    names = [
        field.name
        for field in model._meta.fields
        if isinstance(field, models.CharField | models.TextField)
        and not field.choices
        and not _skip_always(field)
    ]
    return names[:max_items]


def derive_date_hierarchy(model: type[models.Model]) -> str | None:
    """Derive ``date_hierarchy``: first declared non-audit date field.

    Falls back to ``created_at`` when the model has it, else ``None``.
    """
    field_names: list[str] = []
    for field in model._meta.fields:
        field_names.append(field.name)
        if isinstance(field, models.DateField) and field.name not in AUDIT_FIELDS:
            return field.name
    return "created_at" if "created_at" in field_names else None


def derive_readonly_fields(model: type[models.Model]) -> tuple[str, ...]:
    """Derive ``readonly_fields``: the model's audit fields, declaration order.

    ``AdminMeta.read_only`` entries are appended on top at
    :meth:`karni.admin.base.KarniAdminMixin.__init__` time (via the generated
    class's ``karni_read_only`` attribute).
    """
    return tuple(f.name for f in model._meta.fields if f.name in AUDIT_FIELDS)


def derive_list_select_related(
    model: type[models.Model],
    list_display: list[str] | None = None,
) -> tuple[str, ...]:
    """Derive ``list_select_related``: FK names present in ``list_display``.

    Prevents the classic changelist N+1. Pass the effective ``list_display``
    (e.g. from ``AdminMeta``); when omitted it is derived first.
    """
    effective = list_display if list_display is not None else derive_list_display(model)
    fk_names = {f.name for f in model._meta.fields if isinstance(f, models.ForeignKey)}
    return tuple(name for name in effective if isinstance(name, str) and name in fk_names)


def derive_autocomplete_fields(model: type[models.Model], site: admin.AdminSite) -> list[str]:
    """Derive ``autocomplete_fields``: relations whose target can be searched.

    A FK/M2M field qualifies only when its target model is registered on the
    same ``site`` with non-empty ``search_fields`` at the time this runs —
    otherwise the field keeps Django's default widget (avoids ``admin.E039``/
    ``admin.E040``). ``autodiscover()`` applies this in a second pass, after
    every registration, so targets are known; the pass only touches
    karni-created admin classes.
    """
    names: list[str] = []
    relations: list[models.Field] = [*model._meta.fields, *model._meta.many_to_many]
    for field in relations:
        if not isinstance(field, models.ForeignKey | models.ManyToManyField):
            continue
        if _skip_always(field):
            continue
        target = field.remote_field.model
        target_admin: Any = site._registry.get(target)
        if target_admin is not None and target_admin.search_fields:
            names.append(field.name)
    return names
