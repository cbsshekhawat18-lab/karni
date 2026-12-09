"""``class Karni`` — a model's Karni metadata, read in one place.

A model declares what Karni's data-driven layers need to know about it in a
nested class, next to ``Meta``, ``APIMeta`` and ``AdminMeta``::

    class Order(BaseModel):
        class Karni:
            owner_field = "created_by"          # the `own` scope (default: created_by)
            scope_paths = {"branch": "branch", "region": "branch__region"}
            actions = ["approve", "export"]     # besides view/add/change/delete
            explicit_actions = ["approve"]      # a wildcard grant never reaches these
            field_roles = {                     # who sees / changes a field (P3)
                "phone": {"read": ["staff", "support"], "write": ["staff"]},
                "internal_note": ["staff"],     # shorthand: read and write
            }
            audit = True                        # change history (P4)
            natural_key = "number"              # how imports and exports name a row (P6)
            import_key = "number"               # the column an import matches rows on
            import_lookup = {"customer": "email"}       # FK column → target field
            import_transform = "shop.imports.clean_order_row"
            after_import = "shop.imports.reindex"
            no_overlap = ("room", "during")     # one live row per room and slot (PostgreSQL)
            field_groups = {"Order": ["number", "customer"], "Notes": ["note"]}  # karni.layout
            # external = True, writable = True, database = "warehouse": karni.db
            # search = {"fields": ["number"]}: karni.global_search

Every option has a default, so a model with no ``Karni`` class behaves
sensibly: owned by whoever created it, no extra scope paths, the four
standard actions, every field visible to whoever may read the row, no
history, keyed by its first unique text field, else its one unique field
(else the primary key).
Readers go through :func:`karni_option` so a project can also set an option
on an abstract base and inherit it.

Override / escape hatch: subclass a model's ``Karni`` class in a subclass
model (``class Karni(Parent.Karni): ...``) to change one option.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from django.core.exceptions import FieldDoesNotExist
from django.db import models

from karni.exceptions import KarniImproperlyConfigured

__all__ = [
    "OPTIONS",
    "STANDARD_ACTIONS",
    "FieldRule",
    "ImportOptions",
    "Option",
    "explicit_actions",
    "field_roles",
    "import_options",
    "karni_option",
    "key_field_problem",
    "label_field",
    "model_actions",
    "natural_key",
    "owner_field",
    "permission_key",
    "scope_paths",
    "unique_fields",
]


@dataclass(frozen=True)
class FieldRule:
    """Who may read and who may write one field: role slugs, any of which suffices."""

    read: tuple[str, ...]
    write: tuple[str, ...]


@dataclass(frozen=True)
class Option:
    """One key ``class Karni`` accepts: its default, what it controls, an example line.

    The reference (``docs/REFERENCE.md``) is generated from :data:`OPTIONS`
    and the modules' ``KARNI_OPTIONS``; ``scripts/gen_reference.py`` fails
    when code reads a key through :func:`karni_option` that no list declares.
    """

    name: str
    default: str
    summary: str
    example: str


#: Every key Karni's own layers read from ``class Karni``.
OPTIONS: Final[tuple[Option, ...]] = (
    Option(
        "owner_field",
        "`created_by`",
        "The field or path (through foreign keys and many-to-manys) that leads to the user "
        "who owns a row. The `own` scope filters on it.",
        'owner_field = "workspace__members"',
    ),
    Option(
        "scope_paths",
        "`{}`",
        "Named paths a role's `related:<key>` scope compares with the same key on the user.",
        'scope_paths = {"branch": "branch", "region": "branch__region"}',
    ),
    Option(
        "actions",
        "`()`",
        "Permission actions besides view, add, change and delete. Roles grant them like any other.",
        'actions = ["approve", "export"]',
    ),
    Option(
        "explicit_actions",
        "`()`",
        "Actions only a grant that names them reaches. A wildcard (`*`, `app.model:*`) skips "
        'them, so a broad role such as `"*": "own"` never holds them. Each one is an '
        "action of the model, standard or from `actions` (`karni.E290`).",
        'explicit_actions = ["refund"]',
    ),
    Option(
        "field_roles",
        "`{}`",
        "Which roles see and change a field. The API, the admin and exports hide it from the rest.",
        'field_roles = {"salary": {"read": ["hr", "manager"], "write": ["hr"]}}',
    ),
    Option(
        "audit",
        "`False`",
        "Record field-level change history (who, when, old and new value): `True` for every "
        "field, or a list of field names.",
        "audit = True",
    ),
    Option(
        "sensitive",
        "`()`",
        "Fields the change history records as changed but never with their values, on top "
        "of names matching `KARNI_AUDIT_REDACT`.",
        'sensitive = ["iban"]',
    ),
    Option(
        "natural_key",
        "first unique slug, char or email field, else the one unique field of the model, "
        "else the primary key",
        "The field that names a row to people: imports refer to related rows by it and "
        "exports write relations with it. One field name, a string (`karni.E291`).",
        'natural_key = "sku"',
    ),
    Option(
        "label_field",
        "the first text field named `name`, `title` or `label`, else `natural_key`",
        "The field that shows a row to people where only its key would show "
        "otherwise: the groups of an aggregate on a relation (chart legends and axes, "
        "comparison headers).",
        'label_field = "display_name"',
    ),
    Option(
        "help",
        "none",
        "One line that says what the model is for. The admin shows it at the top of the "
        "model's list and form. Without it the admin shows no line: the docstring is for "
        "developers and is never shown.",
        'help = "Products you sell. Prices are per unit."',
    ),
    Option(
        "import_key",
        "`natural_key`",
        "The column an import matches existing rows on, so a row with a known key is "
        "updated instead of created.",
        'import_key = "number"',
    ),
    Option(
        "import_lookup",
        "`{}`",
        "For a relation field, the field of the related model that its import column carries.",
        'import_lookup = {"customer": "email"}',
    ),
    Option(
        "import_transform",
        "`None`",
        "A callable, or its dotted path, that rewrites each imported row before validation.",
        'import_transform = "shop.imports.clean_order_row"',
    ),
    Option(
        "after_import",
        "`None`",
        "A callable, or its dotted path, run once an import commits, with the result.",
        'after_import = "shop.imports.reindex"',
    ),
    Option(
        "label",
        "`None`",
        "The field that names a row for people, where another model's "
        "relation shows it: a table cell, a detail page, a select. Published as `label` in "
        "`x-karni-relation`. Unset, @karni/ui takes the first of name, title, label and "
        "email.",
        'label = "number"',
    ),
    Option(
        "dashboard",
        "`None`",
        "Put the model on the staff app's dashboard: counts (all rows, new ones, one per "
        "state) and the newest rows. `True` for the defaults, or a dict "
        "([API: dashboard](api.md#the-staff-dashboard)).",
        'dashboard = {"by": "status", "counts": {"Due today": {"due_on": "today"}}}',
    ),
    Option(
        "aggregate",
        "`None`",
        "What `GET <resource>/aggregate/` may group by and sum: the fields, "
        "relation paths and expressions in `group_by` (a date takes `:year`, `:quarter` or "
        "`:month`), the `values` a metric reads, the `metrics` allowed and named `expressions` "
        "([aggregations](aggregations.md)).",
        'aggregate = {"group_by": ["region", "launched_on"], "values": ["price"]}',
    ),
    # cross-model search (karni.global_search)
    Option(
        "search",
        "`None`",
        "Put the model in cross-model search (`GET /api/search/`): the text "
        "`fields` to match, the `title` and `subtitle` a hit shows, a `weight` across models. "
        "Each field gets a GIN trigram index "
        "([search across models](global-search.md)).",
        'search = {"fields": ["name", "sku"], "title": "name", "subtitle": "sku"}',
    ),
    # wide models: field groups and column sets (karni.layout)
    Option(
        "field_groups",
        "`{}`",
        "Titled groups of fields: sections (or tabs) in ResourceForm and "
        "ResourceDetail, fieldsets in the admin. The fields in no group go into a last group, "
        "Other ([UI: field groups](ui.md#field-groups-and-column-sets)).",
        'field_groups = {"Overview": ["name", "summary"], "Financials": ["price", "cost"]}',
    ),
    Option(
        "field_group_layout",
        '`"sections"`',
        'How ResourceForm and ResourceDetail show `field_groups`: `"sections"` or `"tabs"`.',
        'field_group_layout = "tabs"',
    ),
    Option(
        "column_sets",
        "`{}`",
        "Named column presets of ResourceTable, with a selector that remembers "
        "each user's choice. The set named `default` is shown first, else the first set.",
        'column_sets = {"default": ["name", "price"], "financial": ["name", "price", "cost"]}',
    ),
    # typed field layer (karni.fields)
    Option(
        "append_only",
        "`False`",
        "The table only grows: a BRIN index replaces the B-tree on its `auto_now_add` "
        "timestamps (`True`) or on the listed columns.",
        "append_only = True",
    ),
    Option(
        "cascade",
        "`{}`",
        "Foreign keys whose `on_delete=CASCADE` is deliberate on a financial or audited "
        "model, each with the reason (silences `karni.W965` for that field).",
        'cascade = {"order": "a line item cannot outlive its order"}',
    ),
    Option(
        "financial",
        "inferred",
        "Whether the model holds money for the CASCADE check. It is inferred from money "
        "fields and payments-like model names.",
        "financial = True",
    ),
    Option(
        "not_money",
        "`{}`",
        "FloatFields whose money-like name is not money, each with what it is (silences "
        "`karni.E960` for that field).",
        'not_money = {"total_score": "a game score"}',
    ),
    # lifecycle and limited resources (karni.constraints)
    Option(
        "no_overlap",
        "`None`",
        "Rows that may not overlap in time per resource: a `NoOverlap(...)`, a tuple of the "
        "resource field(s) then the range, or a list of them. PostgreSQL enforces it with an "
        "`EXCLUDE` constraint the model's migration creates. Soft-deleted rows never block.",
        'no_overlap = NoOverlap("room", "during", ignore={"status": ["cancelled"]})',
    ),
    # rules every write keeps (karni.rules)
    Option(
        "bounds",
        "`{}`",
        "The lowest and highest value of a number, date or datetime field, "
        "checked when the value is written new or changed: `{field: {min, max}}`, with `$now` "
        "and `$today` for dates (`E990`). The API schema publishes a number's limits.",
        'bounds = {"quantity": {"min": 1}, "expected_close": {"min": "$today"}}',
    ),
    Option(
        "unique",
        "`None`",
        "Fields whose values are unique among the live rows: a list of field "
        "lists, or `{fields, where}` with a row filter of fixed values. Each one is a partial "
        "unique index PostgreSQL and SQLite enforce (`E991`).",
        'unique = [["slot", "member"], {"fields": ["user"], "where": {"active": True}}]',
    ),
    Option(
        "targets",
        "`{}`",
        "The rows a foreign key may point at: `{field: <row filter>}`, with "
        "`$me`, `$now`, `$today` and `$<field of the row>` as values (`E993`).",
        'targets = {"listing": {"active": True, "seller__user": {"not": "$me"}}}',
    ),
    Option(
        "frozen",
        "`{}`",
        "Fields that never change after create (`True`), or not while the stored "
        "row matches a row filter (`E994`).",
        'frozen = {"slot": True, "value": {"stage": "won"}}',
    ),
    Option(
        "delete",
        "`None`",
        "When a row may be deleted: `when` (a row filter it must match) and "
        "`blocked_by` (related entities whose live rows keep it). A refusal is `E995` (409).",
        'delete = {"when": {"status": "pending"}, "blocked_by": ["Deal"]}',
    ),
    Option(
        "moves",
        "`{}`",
        "What a move into a state (or a boolean becoming true) requires, needs, "
        "stamps and who is emailed: `{state: {requires: [fields], needs: [entities], stamps: "
        "[fields], notify: <path to a user>}}` (`E996`).",
        'moves = {"lost": {"requires": ["lost_reason"], "stamps": ["closed_at"]}}',
    ),
    # external tables, SQL views and a second database (karni.db)
    Option(
        "external",
        "`False`",
        "Another system owns the table or view: with `Meta.managed = False`, "
        "the model may inherit plain `models.Model`, Karni runs no DDL for it, the API answers "
        "its writes with 405 and the admin shows it read-only "
        "([models: external tables](models.md#external-tables-views-and-a-second-database)).",
        "external = True",
    ),
    Option(
        "writable",
        "`False`",
        "Let the API and the admin write an external model's table.",
        "writable = True",
    ),
    Option(
        "database",
        "`None` (the default database)",
        "The `DATABASES` alias the model's reads, writes and migrations go to "
        "(`karni.db.DatabaseRouter`).",
        'database = "warehouse"',
    ),
    # taxonomy tagging (karni.taxonomy)
    Option(
        "taxonomies",
        "`{}`",
        "Tag the model to tree models: key -> tree model. Each key is a "
        "many-to-many of that name (generated, or yours adopted), the list filters "
        "`?<key>=` and `?<key>_descendants=`, the `facets/` counts and the `tree:<key>` scope "
        "([models: taxonomies](models.md#taxonomies)).",
        'taxonomies = {"region": "geo.Region", "category": "catalog.Category"}',
    ),
)


#: The actions every model has a permission for (Django's names, so the
#: admin's vocabulary and Karni's agree).
STANDARD_ACTIONS: Final[tuple[str, ...]] = ("view", "add", "change", "delete")


def karni_option(model: type[models.Model] | Any, name: str, default: Any = None) -> Any:
    """``model.Karni.<name>``, else ``default``."""
    return getattr(getattr(model, "Karni", None), name, default)


def model_actions(model: type[models.Model]) -> tuple[str, ...]:
    """The standard actions plus the model's own (``Karni.actions``), in order."""
    extra = tuple(karni_option(model, "actions", ()) or ())
    return STANDARD_ACTIONS + tuple(action for action in extra if action not in STANDARD_ACTIONS)


def explicit_actions(model: type[models.Model]) -> frozenset[str]:
    """``Karni.explicit_actions``: the actions only a grant that names them reaches.

    A wildcard pattern (``"*"``, ``"shop.order:*"``) skips them in
    ``KARNI_ROLES``, in a module's roles and in a user grant, so a broad role
    never holds an action like ``impersonate`` or ``refund`` by accident. A
    single string counts as one action (fail closed). ``karni check`` reports
    a name that is not one of the model's actions (``karni.E290``).
    """
    declared = karni_option(model, "explicit_actions", ()) or ()
    if isinstance(declared, str):
        declared = (declared,)
    return frozenset(str(action) for action in declared)


def permission_key(model: type[models.Model], action: str) -> str:
    """``"app_label.modelname:action"`` — how a grant names a permission."""
    return f"{model._meta.label_lower}:{action}"


def owner_field(model: type[models.Model]) -> str | None:
    """The field the ``own`` scope compares with the user, or ``None`` when the model has none.

    ``Karni.owner_field`` when declared; else ``created_by`` when the model
    carries it (every ``BaseModel`` does); else ``None``.
    """
    declared = karni_option(model, "owner_field")
    if declared:
        return str(declared)
    names = {field.name for field in model._meta.get_fields()}
    return "created_by" if "created_by" in names else None


def scope_paths(model: type[models.Model]) -> dict[str, str]:
    """``Karni.scope_paths``: scope key → lookup path on the model (``{"branch": "branch"}``)."""
    declared = karni_option(model, "scope_paths", None) or {}
    return {str(key): str(path) for key, path in dict(declared).items()}


def _slugs(model: type[models.Model], name: str, value: Any) -> tuple[str, ...]:
    if isinstance(value, str) or not all(isinstance(slug, str) and slug for slug in value):
        raise KarniImproperlyConfigured(
            f"{model.__name__}.Karni.field_roles[{name!r}] must list role slugs, e.g. "
            "{'read': ['staff', 'support'], 'write': ['staff']} or ['staff'].",
            code="E212",
        )
    return tuple(dict.fromkeys(value))


def field_roles(model: type[models.Model]) -> dict[str, FieldRule]:
    """``Karni.field_roles``: field name → :class:`FieldRule` (roles are the project's own).

    A list of slugs is the shorthand for "these roles read and write"; a
    mapping names ``read`` and, optionally, ``write`` (default: the readers).
    A field not listed is visible to everyone who may read the row.
    """
    declared = karni_option(model, "field_roles", None) or {}
    if not isinstance(declared, Mapping):
        raise KarniImproperlyConfigured(
            f"{model.__name__}.Karni.field_roles must be a dict of field name -> roles.",
            code="E212",
        )
    rules: dict[str, FieldRule] = {}
    for name, spec in declared.items():
        if isinstance(spec, Mapping):
            if "read" not in spec:
                raise KarniImproperlyConfigured(
                    f"{model.__name__}.Karni.field_roles[{name!r}] needs 'read': the roles "
                    "that may see the field ('write' defaults to them).",
                    code="E212",
                )
            read = _slugs(model, str(name), spec["read"])
            write = _slugs(model, str(name), spec.get("write", read))
        else:
            read = write = _slugs(model, str(name), spec)
        rules[str(name)] = FieldRule(read, write)
    return rules


# import and export (ADR 0002, P6)

_KEY_FIELD_TYPES: Final[tuple[str, ...]] = ("SlugField", "CharField", "EmailField")


#: The field names :func:`label_field` looks for, in order (as ``@karni/ui``'s ``displayLabel``).
LABEL_FIELD_NAMES: Final[tuple[str, ...]] = ("name", "title", "label")


def label_field(model: type[models.Model]) -> str | None:
    """The field that shows a row of ``model`` to people: ``Karni.label_field``.

    What an aggregate's group on a relation is labelled with, so a chart reads
    ``Europe`` where the key is a slug or an id. Declared explicitly, else the
    first concrete text field named ``name``, ``title`` or ``label``, else
    :func:`natural_key`, else ``None`` (the key is shown).
    """
    declared = karni_option(model, "label_field")
    if declared:
        name = str(declared)
        try:
            model._meta.get_field(name)
        except FieldDoesNotExist as exc:
            raise KarniImproperlyConfigured(
                f"{model.__name__}.Karni.label_field names {name!r}, which the model does "
                "not have.",
                code="E280",
            ) from exc
        return name
    for name in LABEL_FIELD_NAMES:
        try:
            found = model._meta.get_field(name)
        except FieldDoesNotExist:
            continue
        if (
            getattr(found, "concrete", False)
            and not found.is_relation
            and isinstance(found, models.CharField | models.TextField)
        ):
            return name
    return natural_key(model)


def key_field_problem(model: type[models.Model], option: str) -> str | None:
    """Why ``Karni.<option>`` (``natural_key``, ``import_key``) is not one field, or ``None``.

    The option names one field of the model, as a string. A list or tuple
    (``["name"]``) is refused with the fix: an import's relation cell and its
    matching column each carry one value, so a key of several fields has no
    form in a file. ``karni check`` reports it (``karni.E291``) and the
    readers raise it.
    """
    declared = karni_option(model, option)
    if declared is None or declared == "":
        return None
    where = f"{model.__name__}.Karni.{option}"
    if not isinstance(declared, str):
        names = list(declared) if isinstance(declared, list | tuple) else None
        if names is not None and len(names) == 1 and isinstance(names[0], str):
            return (
                f"{where} is {declared!r}, a {type(declared).__name__}. It names one field, "
                f"as a string: {option} = {names[0]!r}."
            )
        return (
            f'{where} is {declared!r}. It names one field, as a string ({option} = "sku"). '
            "A key of several fields is not supported: add one unique field that names the "
            "row (a SlugField built from them), or leave the option out to use the primary key."
        )
    try:
        model._meta.get_field(declared)
    except FieldDoesNotExist:
        return f"{where} names {declared!r}, which the model does not have."
    return None


def unique_fields(model: type[models.Model]) -> list[str]:
    """The fields of ``model`` whose value alone names one row, in field order.

    A field declared ``unique=True`` (a Karni field keeps that in a
    constraint over live rows), or the one field of a ``UniqueConstraint``
    with no condition but the live-row one (``LiveUniqueConstraint(fields=
    ["year"])``). The primary key and relations are not names.
    """
    from karni.fields.base import is_unique  # Karni fields keep uniqueness in a constraint
    from karni.fields.constraints import LiveUniqueConstraint, live_condition

    constrained: set[str] = set()
    for constraint in model._meta.constraints:
        if not isinstance(constraint, models.UniqueConstraint) or len(constraint.fields) != 1:
            continue
        if isinstance(constraint, LiveUniqueConstraint):
            whole = constraint.extra_condition is None
        else:
            whole = constraint.condition is None or constraint.condition == live_condition()
        if whole:
            constrained.add(constraint.fields[0])
    return [
        str(field.name)
        for field in model._meta.concrete_fields
        if not field.primary_key
        and not field.is_relation
        and (is_unique(field) or field.name in constrained)
    ]


def natural_key(model: type[models.Model]) -> str | None:
    """The field that names a row of ``model`` to people: ``Karni.natural_key``.

    How an import refers to a related row (``venue = "Arena"``), how an
    export writes a relation and what ``karni load`` matches rows on.
    Declared explicitly (one field name, a string), else the first unique
    slug/char/email field (``slug``, ``email``, ``sku``), else the model's
    one unique field of another type (a ``year`` integer, see
    :func:`unique_fields`), else ``None``: imports and exports then use the
    primary key. Two or more unique fields of other types are not guessed
    between. A declaration that is not one field of the model raises
    ``E291``, which ``karni check`` reports at boot.
    """
    declared = karni_option(model, "natural_key")
    if declared:
        problem = key_field_problem(model, "natural_key")
        if problem is not None:
            raise KarniImproperlyConfigured(problem, code="E291")
        return str(declared)
    from karni.fields.base import is_unique  # Karni fields keep uniqueness in a constraint

    for field in model._meta.concrete_fields:
        if (
            is_unique(field)
            and not field.primary_key
            and field.get_internal_type() in _KEY_FIELD_TYPES
        ):
            return str(field.name)
    candidates = unique_fields(model)
    return candidates[0] if len(candidates) == 1 else None


@dataclass(frozen=True)
class ImportOptions:
    """What generic import code cannot know about a model, from ``class Karni``.

    ``key`` is the column an import matches existing rows on (update instead
    of create); ``lookups`` maps a relation field to the target field its
    column carries; ``transform`` rewrites each row's mapped values before
    validation; ``after`` runs once a commit has succeeded, with the result.
    """

    key: str | None
    lookups: Mapping[str, str]
    transform: Callable[..., Mapping[str, Any]] | None
    after: Callable[..., Any] | None


def _callable_option(model: type[models.Model], name: str) -> Callable[..., Any] | None:
    value = karni_option(model, name)
    if value is None:
        return None
    if isinstance(value, str):
        from django.utils.module_loading import import_string

        try:
            value = import_string(value)
        except ImportError as exc:
            raise KarniImproperlyConfigured(
                f"{model.__name__}.Karni.{name} = {value!r} cannot be imported: {exc}",
                code="E801",
            ) from exc
    if isinstance(value, staticmethod):
        value = value.__func__
    if not callable(value):
        raise KarniImproperlyConfigured(
            f"{model.__name__}.Karni.{name} must be a callable or its dotted path, got {value!r}.",
            code="E801",
        )
    return value


def import_options(model: type[models.Model]) -> ImportOptions:
    """``Karni.import_key`` / ``import_lookup`` / ``import_transform`` / ``after_import``."""
    problem = key_field_problem(model, "import_key")
    if problem is not None:
        raise KarniImproperlyConfigured(problem, code="E291")
    key = karni_option(model, "import_key") or natural_key(model)
    if key is not None:
        try:
            model._meta.get_field(str(key))
        except FieldDoesNotExist as exc:
            raise KarniImproperlyConfigured(
                f"{model.__name__}.Karni.import_key names {key!r}, which the model does not have.",
                code="E801",
            ) from exc
    lookups = karni_option(model, "import_lookup", None) or {}
    if not isinstance(lookups, Mapping):
        raise KarniImproperlyConfigured(
            f"{model.__name__}.Karni.import_lookup must map a relation field to the target "
            "field its column carries, e.g. {'venue': 'name'}.",
            code="E801",
        )
    return ImportOptions(
        key=str(key) if key is not None else None,
        lookups={str(field): str(target) for field, target in lookups.items()},
        transform=_callable_option(model, "import_transform"),
        after=_callable_option(model, "after_import"),
    )
