"""The ``karni make model`` field DSL: ``name:type[:arg...][?]``.

:data:`FIELD_DOCS` lists every type with the Django field it produces (it is
also rendered into docs/cli.md). A trailing ``?`` makes the field optional:
``null=True, blank=True``; string and file fields get ``blank=True`` only
(Django stores ``""``, not ``NULL``); an optional FK/O2O uses
``on_delete=models.SET_NULL``. Choice values are separated by ``|`` (quote
the argument in a shell) or ``,``. Quote any field with ``?`` in zsh.
"""

from __future__ import annotations

import keyword
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from karni_cli.generators import lifecycle_fields
from karni_cli.generators.naming import pascal, snake
from karni_cli.generators.pysource import Import, call, pystr
from karni_cli.project import CliError

#: (syntax, what it generates) — the DSL reference, rendered into docs/cli.md.
FIELD_DOCS: tuple[tuple[str, str], ...] = (
    ("title:str[:len]", "CharField(max_length=len), 255 when omitted"),
    ("body:text", "TextField()"),
    ("count:int", "IntegerField()"),
    ("ratio:float", "FloatField()"),
    (
        "price:decimal[:max:places]",
        "DecimalField(max_digits=max, decimal_places=places), 10 and 2 when omitted",
    ),
    ("done:bool", "BooleanField(default=False)"),
    ("day:date / at:datetime", "DateField() / DateTimeField()"),
    ("site:url[:len]", "URLField()"),
    # typed fields (karni.fields): the column, constraint and index the intent needs
    ("price:money:EUR", 'MoneyField(currency="EUR"): NUMERIC(19,4), Decimal only'),
    (
        "price:money",
        'MoneyField(currency_field="price_currency") + price_currency = CurrencyField()',
    ),
    ("rate:percent[:min:max]", "PercentField() with a CHECK between the bounds (0..100)"),
    ("stock:quantity", "QuantityField(default=0) with a CHECK that it is never negative"),
    ("email:email[:unique]", "EmailField(), where unique=True is case-insensitive (LOWER index)"),
    ("slug:slug[:source]", 'SlugField(populate_from="source"), unique among live rows (:len too)'),
    ("phone:phone", "PhoneField(): E.164, CHECK format"),
    (
        "notes:markdown",
        "MarkdownField(): text, edited with a preview and shown formatted in @karni/ui",
    ),
    (
        "country:country / currency:currency",
        "CountryField() / CurrencyField() with a CHECK against the ISO list",
    ),
    ("meta:json[:queried]", "JSONField(default=dict), and queried adds a GIN index"),
    ("tags:array:str[:len]", "ArrayField(models.CharField(...)) with a GIN index, PostgreSQL only"),
    (
        "doc:file / photo:image",
        (
            'FileField / ImageField with `upload_to="<app>/<model>/"`. An image field makes '
            "pyproject.toml depend on `karni[images]` (Pillow)"
        ),
    ),
    (
        "doc:file:protected / photo:image:protected",
        (
            "ProtectedFileField / ProtectedImageField (karni-storage): stored "
            "privately, downloaded only through the row's viewset. Needs `karni add storage`"
        ),
    ),
    ("ref:uuid", "UUIDField(default=uuid.uuid4)"),
    ("status:choice:draft|live", "a TextChoices class + CharField(choices=..., default=first)"),
    (
        "kind:choice:event=Event Support|other",
        "the same, with a label for a value (`value=Label`, split on `|`): the label a form shows",
    ),
    *lifecycle_fields.FIELD_DOCS,  # state, ranges, capacity
    ("owner:fk:User", "ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)"),
    ("venue:fk:Venue / fk:shop.Venue", 'ForeignKey("Venue") in the same app, or "app.Model"'),
    ("tags:m2m:Tag / profile:o2o:User", "ManyToManyField / OneToOneField"),
    ("name:type?", "optional: null=True, blank=True (strings and files: blank=True)"),
)

#: Fields BaseModel already declares, and names its methods/managers use.
RESERVED = frozenset(
    {
        "id",
        "pk",
        "created_at",
        "updated_at",
        "deleted_at",
        "created_by",
        "updated_by",
        "objects",
        "all_objects",
        "is_deleted",
        "delete",
        "hard_delete",
        "restore",
        "save",
        "clean",
    }
)

ALIASES = {
    "string": "str",
    "char": "str",
    "integer": "int",
    "boolean": "bool",
    "choices": "choice",
    "foreignkey": "fk",
    "manytomany": "m2m",
    "onetoone": "o2o",
}

#: Django-field types rendered inline by :func:`render_model_body`.
_DJANGO_TYPES = (
    "str",
    "text",
    "int",
    "float",
    "decimal",
    "bool",
    "date",
    "datetime",
    "url",
    "file",
    "image",
    "uuid",
    "choice",
    *lifecycle_fields.TYPES,  # state, daterange, datetimerange, capacity
    "fk",
    "m2m",
    "o2o",
)

_STRINGISH = frozenset(
    {
        "str",
        "text",
        "email",
        "url",
        "slug",
        "file",
        "image",
        "choice",
        "phone",
        "country",
        "currency",
        "markdown",
    }
)
_RELATIONS = {"fk": "ForeignKey", "o2o": "OneToOneField", "m2m": "ManyToManyField"}
_SIMPLE = {
    "text": "TextField",
    "int": "IntegerField",
    "float": "FloatField",
    "date": "DateField",
    "datetime": "DateTimeField",
}
_USER_NAMES = frozenset({"user", "auth.user", "settings.auth_user_model"})

#: karni.fields.checks.MONEY_WORDS and FINANCIAL_MODEL_WORDS, mirrored (the CLI runs
#: without karni; a test keeps them equal): what makes karni.W965 treat a model as financial.
MONEY_WORDS = frozenset(
    {
        *("price", "prices", "amount", "amounts", "total", "totals", "subtotal", "cost"),
        "costs",
        "fee",
        *("fees", "tax", "taxes", "balance", "salary", "wage", "wages", "revenue", "budget"),
        *("charge", "payment", "refund", "payout", "fare", "money", "deposit", "discount"),
    }
)
FINANCIAL_MODEL_WORDS = frozenset(
    {
        *("payment", "invoice", "refund", "payout", "charge", "transaction", "ledger"),
        *("receipt", "settlement", "wallet", "transfer", "credit", "debit"),
    }
)
_NAME_PARTS = re.compile(r"[_\W]+|(?<=[a-z0-9])(?=[A-Z])")


def _name_parts(name: str) -> set[str]:
    return {part.lower() for part in _NAME_PARTS.split(name) if part}


def is_financial(model: str, specs: list[FieldSpec]) -> bool:
    """Whether karni.W965 treats ``model`` with these fields as financial.

    As :func:`karni.fields.checks.is_financial`: a money field, a decimal or
    percent field named like money (``unit_price``), or a model named like a
    payment (``Invoice``, ``LedgerEntry``).
    """
    if _name_parts(model) & FINANCIAL_MODEL_WORDS:
        return True
    return any(
        spec.kind == "money"
        or (spec.kind in ("decimal", "percent") and bool(_name_parts(spec.name) & MONEY_WORDS))
        for spec in specs
    )


_CHOICE_VALUE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


@dataclass(frozen=True)
class FieldSpec:
    name: str
    kind: str
    args: tuple[str, ...]
    optional: bool

    @property
    def is_relation(self) -> bool:
        return self.kind in _RELATIONS

    @property
    def is_text(self) -> bool:
        """A plain string column usable as ``__str__`` / search field."""
        return self.kind in {"str", "slug", "email"}


@dataclass
class Rendered:
    """A model body: inner classes, field lines and the imports they need."""

    inner: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    imports: list[Import] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    #: ``Model.field`` of every ImageField: the project needs Pillow for them.
    images: list[str] = field(default_factory=list)


def _image_fields(images: list[str]) -> str:
    noun = "is an ImageField" if len(images) == 1 else "are ImageFields"
    return f"{', '.join(images)} {noun}"


def pillow_note(images: list[str], *, missing: bool) -> str:
    """The note for ImageFields when pyproject.toml cannot be edited.

    ``missing``: the project's interpreter was asked and has no Pillow.
    """
    state = "and the project's Python has no Pillow" if missing else "so the project needs Pillow"
    return (
        f'note: {_image_fields(images)}, {state}. List "karni[images]" instead of "karni" in '
        "pyproject.toml's dependencies (it adds Pillow) and reinstall: pip install 'karni[images]'."
    )


def images_extra_note(images: list[str], before: str, after: str) -> str:
    """The note for the pyproject.toml edit that adds the ``images`` extra."""
    return (
        f'note: pyproject.toml: "{before}" -> "{after}", because {_image_fields(images)} and '
        "the images extra installs Pillow. Then reinstall the project to install it: "
        "pip install -e . (docker compose build for the image)."
    )


def reinstall_note(images: list[str]) -> str:
    """The note when pyproject.toml lists the extra but the project's Python has no Pillow."""
    return (
        f"note: {_image_fields(images)}. pyproject.toml already lists karni[images], but the "
        "project's Python has no Pillow. Reinstall the project: pip install -e ."
    )


def parse_field(token: str) -> FieldSpec:
    raw = token.strip()
    optional = raw.endswith("?")
    parts = raw.rstrip("?").split(":")
    if len(parts) < 2 or not parts[0] or not parts[1]:
        raise CliError(
            f"Field {token!r}: expected name:type[:arg][?], e.g. title:str:200 or "
            "starts_at:datetime? (types: " + ", ".join(TYPES) + ").",
            code="C104",
        )
    name, kind, *args = parts
    kind = ALIASES.get(kind.lower(), kind.lower())
    if kind not in TYPES:
        raise CliError(
            f"Field {token!r}: unknown type {kind!r} (types: {', '.join(TYPES)}).", code="C104"
        )
    if not name.isidentifier() or keyword.iskeyword(name) or name != name.lower():
        raise CliError(f"Field {token!r}: {name!r} must be a snake_case identifier.", code="C104")
    if name.startswith("_") or "__" in name:
        raise CliError(
            f"Field {token!r}: names may not start with _ or contain __ (Django).", code="C104"
        )
    if name in RESERVED:
        raise CliError(
            f"Field {token!r}: {name!r} is reserved. BaseModel already provides it "
            "(id, created_at, updated_at, deleted_at, created_by, updated_by) or uses the name.",
            code="C104",
        )
    return FieldSpec(name, kind, tuple(args), optional)


def parse_fields(tokens: list[str]) -> list[FieldSpec]:
    specs = [parse_field(token) for token in tokens]
    seen: set[str] = set()
    for spec in specs:
        if spec.name in seen:
            raise CliError(f"Field {spec.name!r} is declared twice.", code="C104")
        seen.add(spec.name)
    return specs


#: How many arguments each type takes after it, with an example. A field that
#: writes more is refused (C104): an argument is never dropped without a word. ``choice`` and
#: ``state`` read the rest as their values, and the range and capacity types check their own.
ARG_SHAPES: dict[str, tuple[int, str]] = {
    "str": (1, "title:str:200"),
    "url": (1, "site:url:300"),
    "slug": (1, "slug:slug:title"),
    "decimal": (2, "price:decimal:10:2"),
    "money": (1, "price:money:EUR"),
    "percent": (2, "rate:percent:0:100"),
    "email": (1, "email:email:unique"),
    "json": (1, "meta:json:queried"),
    "array": (2, "tags:array:str:40"),
    "file": (1, "doc:file:protected"),
    "image": (1, "photo:image:protected"),
    "fk": (1, "venue:fk:Venue"),
    "o2o": (1, "profile:o2o:User"),
    "m2m": (1, "tags:m2m:Tag"),
    **{
        kind: (0, f"{example}:{kind}")
        for kind, example in (
            ("text", "body"),
            ("int", "count"),
            ("float", "ratio"),
            ("bool", "done"),
            ("date", "day"),
            ("datetime", "at"),
            ("uuid", "ref"),
            ("quantity", "stock"),
            ("phone", "phone"),
            ("markdown", "notes"),
            ("country", "country"),
            ("currency", "currency"),
        )
    },
}

#: The types a ``:unique`` after the type means a unique value for.
_UNIQUE_TEXT = frozenset({"str", "url", "text", "int", "phone", "uuid"})


def refuse_extra_args(spec: FieldSpec) -> None:
    """Refuse an argument ``spec``'s type does not take (C104), never drop it.

    ``title:str:200:unique`` is refused with the way to a unique value: a
    ``LiveUniqueConstraint`` in the Meta of the project's class.
    """
    shape = ARG_SHAPES.get(spec.kind)
    if shape is None:
        return
    limit, example = shape
    if spec.kind == "array" and spec.args[:1] != ("str",):
        limit = 1  # only an array of str takes a length
    extra = spec.args[limit:]
    if "unique" in spec.args and spec.kind in _UNIQUE_TEXT:
        raise CliError(
            f"Field {spec.name}: {spec.kind} takes no :unique, so it would be dropped "
            f"({spec.name}:{':'.join([spec.kind, *spec.args])}). A value unique among live rows "
            f'is LiveUniqueConstraint(fields=["{spec.name}"]) from karni.fields, in the Meta '
            "of the model's class in <app>/models.py (class Meta(karni.<Model>.Meta)), then "
            "karni make migration. email:unique is the one type that takes it.",
            code="C104",
        )
    if not extra or (len(extra) == 1 and extra[0] == "" and limit == 0):
        return
    shown = ":".join(extra)
    takes = (
        "takes no argument"
        if limit == 0
        else f"takes {limit} argument{'s' if limit != 1 else ''} after the type"
    )
    raise CliError(
        f"Field {spec.name}: {spec.kind} {takes} (e.g. {example}), so {shown!r} would be "
        "dropped. Remove it (field types: karni make model --help).",
        code="C104",
    )


def _int_arg(spec: FieldSpec, index: int, default: int, what: str) -> int:
    if len(spec.args) <= index or spec.args[index] == "":
        return default
    value = spec.args[index]
    if not value.isdigit() or int(value) <= 0:
        raise CliError(
            f"Field {spec.name}: {what} must be a positive integer, got {value!r}.", code="C104"
        )
    return int(value)


def _optional_kwargs(spec: FieldSpec) -> list[str]:
    if not spec.optional:
        return []
    if spec.kind in _STRINGISH:
        return ["blank=True"]
    return ["null=True", "blank=True"]


@dataclass(frozen=True)
class RelationTarget:
    """How a relation field refers to its target model."""

    expr: str
    is_user: bool
    key: str


def render_model_body(
    specs: list[FieldSpec],
    *,
    model: str,
    app_label: str,
    resolve: dict[str, RelationTarget],
    line_length: int,
    protect: bool = False,
    plain: bool = False,
) -> Rendered:
    """Field lines (indented four spaces) for ``model`` in ``app_label``.

    :param resolve: relation target per field name (``spec.args[0]`` resolved
        by the caller, which can see the project's models).
    :param protect: a required fk or o2o is ``on_delete=models.PROTECT``
        instead of ``CASCADE`` (``karni build`` for an audited or financial
        entity, as ``karni.W965`` asks).
    :param plain: plain ``verbose_name`` and ``help_text`` arguments
        (:mod:`karni_cli.generators.plain`, ``--admin simple``).
    """
    out = Rendered()
    targets = [resolve[s.name].key for s in specs if s.is_relation]
    for spec in specs:
        start = len(out.lines)
        render_field(
            spec,
            out,
            specs=specs,
            model=model,
            app_label=app_label,
            resolve=resolve,
            line_length=line_length,
            targets=targets,
            protect=protect,
        )
        if plain:
            from karni_cli.generators import plain as plain_mod

            plain_mod.add_kwargs(out, start, plain_mod.plain_kwargs(spec), "    ", line_length)
    if out.lines:
        out.imports.append(Import("django.db", "models"))
    return out


def render_field(
    spec: FieldSpec,
    out: Rendered,
    *,
    specs: list[FieldSpec],
    model: str,
    app_label: str,
    resolve: dict[str, RelationTarget],
    line_length: int,
    targets: list[str],
    protect: bool = False,
) -> None:
    """Append one field's line (and its inner class, imports and notes) to ``out``.

    ``specs`` are all the model's fields (a slug source, a capacity total and a
    money companion are checked against them) and ``targets`` the relation keys
    of all of them (a second relation to one model gets a ``related_name``).
    ``karni spec validate`` runs every field of a spec through it, so the spec
    and ``karni make model`` accept exactly the same fields.
    """
    refuse_extra_args(spec)
    indent = "    "
    head = f"{spec.name} = models."
    typed = TYPED.get(spec.kind)
    if typed is not None:
        typed(spec, out, indent, line_length, specs)
        return
    if spec.kind in {"str", "url"}:
        django = {"str": "CharField", "url": "URLField"}[spec.kind]
        args: list[str] = []
        if spec.kind == "str":
            args.append(f"max_length={_int_arg(spec, 0, 255, 'max_length')}")
        elif spec.args and spec.args[0]:
            args.append(f"max_length={_int_arg(spec, 0, 1, 'max_length')}")
        out.lines.append(call(head + django, args + _optional_kwargs(spec), indent, line_length))
    elif spec.kind in _SIMPLE:
        out.lines.append(
            call(head + _SIMPLE[spec.kind], _optional_kwargs(spec), indent, line_length)
        )
    elif spec.kind == "decimal":
        digits = _int_arg(spec, 0, 10, "max_digits")
        places = _int_arg(spec, 1, 2, "decimal_places")
        if places > digits:
            raise CliError(
                f"Field {spec.name}: decimal_places ({places}) > max_digits ({digits}).",
                code="C104",
            )
        args = [f"max_digits={digits}", f"decimal_places={places}", *_optional_kwargs(spec)]
        out.lines.append(call(head + "DecimalField", args, indent, line_length))
    elif spec.kind == "bool":
        args = _optional_kwargs(spec) or ["default=False"]
        out.lines.append(call(head + "BooleanField", args, indent, line_length))
    elif spec.kind == "uuid":
        if spec.optional:
            args = _optional_kwargs(spec)
        else:
            args = ["default=uuid.uuid4"]
            out.imports.append(Import("uuid"))
        out.lines.append(call(head + "UUIDField", args, indent, line_length))
    elif spec.kind in {"file", "image"}:
        django = "FileField" if spec.kind == "file" else "ImageField"
        upload = pystr(f"{app_label}/{snake(model)}/")
        args = [f"upload_to={upload}", *_optional_kwargs(spec)]
        if is_protected(spec):
            django = f"Protected{django}"
            out.imports.append(Import(PROTECTED_MODULE, django))
            out.lines.append(call(f"{spec.name} = {django}", args, indent, line_length))
        else:
            out.lines.append(call(head + django, args, indent, line_length))
        if spec.kind == "image":
            # The caller asks the project's interpreter and notes Pillow only if it is missing.
            out.images.append(f"{model}.{spec.name}")
    elif spec.kind == "choice":
        _render_choice(spec, out, indent, line_length)
    elif spec.kind in lifecycle_fields.TYPES:
        names = {s.name for s in specs}
        lifecycle_fields.render(spec, out, indent, line_length, model, names)
    else:
        target = resolve[spec.name]
        args = [target.expr]
        if spec.kind != "m2m":
            if spec.optional:
                args += ["on_delete=models.SET_NULL", "null=True", "blank=True"]
            else:
                args.append("on_delete=models.PROTECT" if protect else "on_delete=models.CASCADE")
        else:
            if target.key == "self":
                # A hand-picked list of its own kind goes one way: a course that lists
                # another does not make that one list it back.
                args.append("symmetrical=False")
            if spec.optional:
                args.append("blank=True")
        if targets.count(target.key) > 1:
            args.append(f"related_name={pystr(snake(model) + '_' + spec.name + '_set')}")
        out.lines.append(call(head + _RELATIONS[spec.kind], args, indent, line_length))
        if target.is_user:
            out.imports.append(Import("django.conf", "settings"))


def choice_options(spec: FieldSpec) -> list[tuple[str, str]]:
    """``(value, label)`` of a ``choice`` field. ``a|b`` has no label (``""``), ``a=Label|b`` has one.

    The values are split on ``|`` or ``,``. When any value has a label the split is on ``|``
    only, so a label may hold a comma.
    """
    raw = ":".join(spec.args)
    parts = re.split(r"\|" if "=" in raw else r"[|,]", raw)
    found: list[tuple[str, str]] = []
    for part in parts:
        value, _equals, label = part.partition("=")
        if value.strip():
            found.append((value.strip(), label.strip()))
    return found


def _render_choice(spec: FieldSpec, out: Rendered, indent: str, line_length: int) -> None:
    options = choice_options(spec)
    if not options:
        raise CliError(
            f"Field {spec.name}: choice needs values, e.g. '{spec.name}:choice:draft|published'.",
            code="C104",
        )
    members: list[tuple[str, str, str]] = []
    for value, label in options:
        if not _CHOICE_VALUE.match(value):
            raise CliError(
                f"Field {spec.name}: choice value {value!r} may only use letters, digits, - and _.",
                code="C104",
            )
        member = re.sub(r"[^A-Za-z0-9]", "_", value).upper()
        if member[0].isdigit():
            member = f"V_{member}"
        if member in {m for m, _, _ in members}:
            raise CliError(
                f"Field {spec.name}: choice value {value!r} is listed twice.", code="C104"
            )
        members.append((member, value, label))
    enum = pascal(spec.name)
    out.inner.append(f"{indent}class {enum}(models.TextChoices):")
    out.inner += [
        f"{indent}    {member} = {pystr(value)}" + (f", {pystr(label)}" if label else "")
        for member, value, label in members
    ]
    length = max(20, *(len(value) for _, value, _ in members))
    args = [f"max_length={length}", f"choices={enum}.choices"]
    args += _optional_kwargs(spec) or [f"default={enum}.{members[0][0]}"]
    out.lines.append(call(f"{spec.name} = models.CharField", args, indent, line_length))


#: Where ``file:protected`` and ``image:protected`` come from (the karni-storage module).
PROTECTED_MODULE = "karni_storage.fields"


def is_protected(spec: FieldSpec) -> bool:
    """True for ``file:protected`` / ``image:protected`` (karni-storage).

    :raises CliError: ``C104`` for any other argument of a file or image field, so
        a misspelt ``protected`` never leaves a file public without a word.
    """
    if spec.kind not in {"file", "image"} or not spec.args:
        return False
    if spec.args != ("protected",):
        raise CliError(
            f"Field {spec.name}: {spec.kind} takes one argument, protected "
            f"({spec.name}:{spec.kind}:protected), not {':'.join(spec.args)!r}.",
            code="C104",
        )
    return True


def relation_name(spec: FieldSpec) -> str:
    """The raw target the user wrote for a relation field."""
    if not spec.args or not spec.args[0]:
        raise CliError(
            f"Field {spec.name}: {spec.kind} needs a target model, e.g. "
            f"'{spec.name}:{spec.kind}:User' or '{spec.name}:{spec.kind}:shop.Product'.",
            code="C104",
        )
    return spec.args[0]


def is_user_target(name: str) -> bool:
    return name.lower() in _USER_NAMES


# --- typed fields (karni.fields) ---------------------------------------------
# One renderer per DSL type, in TYPED below: adding a type is one function and
# one entry (plus its FIELD_DOCS line). Renderers import from karni.fields and
# never import it: the CLI does not need Django.

TypedRenderer = Callable[[FieldSpec, Rendered, str, int, list[FieldSpec]], None]

_CURRENCY = re.compile(r"^[A-Z]{3}$")
_ARRAY_BASES = {
    "str": "CharField",
    "text": "TextField",
    "int": "IntegerField",
    "bool": "BooleanField",
    "date": "DateField",
    "datetime": "DateTimeField",
    "uuid": "UUIDField",
}


def _typed_line(
    spec: FieldSpec, out: Rendered, kind: str, args: list[str], indent: str, line_length: int
) -> None:
    out.lines.append(call(f"{spec.name} = {kind}", args, indent, line_length))
    out.imports.append(Import("karni.fields", kind))


def _render_money(
    spec: FieldSpec, out: Rendered, indent: str, line_length: int, specs: list[FieldSpec]
) -> None:
    currency = spec.args[0].upper() if spec.args and spec.args[0] else ""
    if currency and not _CURRENCY.match(currency):
        raise CliError(
            f"Field {spec.name}: money currency {spec.args[0]!r} is not an ISO 4217 code. "
            f"Write {spec.name}:money:EUR (three letters), or {spec.name}:money for a "
            "currency per row.",
            code="C360",
        )
    if currency:
        _typed_line(
            spec,
            out,
            "MoneyField",
            [f"currency={pystr(currency)}", *_optional_kwargs(spec)],
            indent,
            line_length,
        )
        return
    companion = f"{spec.name}_currency"
    if any(other.name == companion for other in specs):
        raise CliError(
            f"Field {spec.name}: {spec.name}:money adds {companion} = CurrencyField(), but "
            f"{companion} is declared too. Drop it, or write {spec.name}:money:EUR.",
            code="C360",
        )
    companion_args = ["blank=True"] if spec.optional else []  # a string: blank, never null
    out.lines.append(call(f"{companion} = CurrencyField", companion_args, indent, line_length))
    out.imports.append(Import("karni.fields", "CurrencyField"))
    args = [f"currency_field={pystr(companion)}", *_optional_kwargs(spec)]
    _typed_line(spec, out, "MoneyField", args, indent, line_length)


def _number_arg(spec: FieldSpec, index: int, what: str) -> str | None:
    if len(spec.args) <= index or spec.args[index] == "":
        return None
    value = spec.args[index]
    if not re.fullmatch(r"-?\d+", value):
        raise CliError(f"Field {spec.name}: {what} must be an integer, got {value!r}.", code="C360")
    return value


def _render_percent(
    spec: FieldSpec, out: Rendered, indent: str, line_length: int, specs: list[FieldSpec]
) -> None:
    low, high = _number_arg(spec, 0, "min_value"), _number_arg(spec, 1, "max_value")
    if low is not None and high is not None and int(low) > int(high):
        raise CliError(
            f"Field {spec.name}: percent bounds {low}..{high} are reversed.", code="C360"
        )
    args = [*([f"min_value={low}"] if low else []), *([f"max_value={high}"] if high else [])]
    _typed_line(
        spec,
        out,
        "PercentField",
        args + (_optional_kwargs(spec) or ["default=0"]),
        indent,
        line_length,
    )


def _render_quantity(
    spec: FieldSpec, out: Rendered, indent: str, line_length: int, specs: list[FieldSpec]
) -> None:
    _typed_line(
        spec, out, "QuantityField", _optional_kwargs(spec) or ["default=0"], indent, line_length
    )


def _render_email(
    spec: FieldSpec, out: Rendered, indent: str, line_length: int, specs: list[FieldSpec]
) -> None:
    flag = spec.args[0] if spec.args else ""
    if flag not in ("", "unique"):
        raise CliError(
            f"Field {spec.name}: email takes :unique or nothing, got {flag!r} "
            f"(e.g. {spec.name}:email:unique).",
            code="C360",
        )
    args = ["unique=True"] if flag == "unique" else []
    _typed_line(spec, out, "EmailField", args + _optional_kwargs(spec), indent, line_length)


def _render_slug(
    spec: FieldSpec, out: Rendered, indent: str, line_length: int, specs: list[FieldSpec]
) -> None:
    arg = spec.args[0] if spec.args else ""
    args: list[str] = []
    if arg.isdigit():
        args.append(f"max_length={_int_arg(spec, 0, 50, 'max_length')}")
    elif arg:
        if not any(other.name == arg for other in specs):
            raise CliError(
                f"Field {spec.name}: slug source {arg!r} is not a field of this model. "
                f"Declare it (e.g. {arg}:str:200) or name another, {spec.name}:slug:title.",
                code="C360",
            )
        args.append(f"populate_from={pystr(arg)}")
    _typed_line(spec, out, "SlugField", args + _optional_kwargs(spec), indent, line_length)


def _code_renderer(kind: str) -> TypedRenderer:
    def render(
        spec: FieldSpec, out: Rendered, indent: str, line_length: int, specs: list[FieldSpec]
    ) -> None:
        _typed_line(spec, out, kind, _optional_kwargs(spec), indent, line_length)

    return render


def _render_json(
    spec: FieldSpec, out: Rendered, indent: str, line_length: int, specs: list[FieldSpec]
) -> None:
    flag = spec.args[0] if spec.args else ""
    if flag not in ("", "queried"):
        raise CliError(
            f"Field {spec.name}: json takes :queried or nothing, got {flag!r}.", code="C360"
        )
    args = (_optional_kwargs(spec) or ["default=dict"]) + (["queried=True"] if flag else [])
    _typed_line(spec, out, "JSONField", args, indent, line_length)


def _render_array(
    spec: FieldSpec, out: Rendered, indent: str, line_length: int, specs: list[FieldSpec]
) -> None:
    base = spec.args[0] if spec.args else ""
    if base not in _ARRAY_BASES:
        raise CliError(
            f"Field {spec.name}: array needs a base type ({', '.join(_ARRAY_BASES)}), e.g. "
            f"{spec.name}:array:str:40. Arrays are PostgreSQL-only, but json works everywhere.",
            code="C360",
        )
    inner = f"models.{_ARRAY_BASES[base]}"
    if base == "str":
        length = _int_arg(
            FieldSpec(spec.name, spec.kind, spec.args[1:], False), 0, 50, "max_length"
        )
        inner += f"(max_length={length})"
    else:
        inner += "()"
    args = [inner, *(_optional_kwargs(spec) or ["default=list", "blank=True"])]
    _typed_line(spec, out, "ArrayField", args, indent, line_length)
    out.imports.append(Import("django.db", "models"))
    out.notes.append(
        f"note: {spec.name} is an ArrayField, which is PostgreSQL only (karni.E964 on any "
        "other database), while json is the portable list."
    )


#: DSL type -> renderer for Karni's typed fields (see the section comment).
TYPED: dict[str, TypedRenderer] = {
    "money": _render_money,
    "percent": _render_percent,
    "quantity": _render_quantity,
    "email": _render_email,
    "slug": _render_slug,
    "phone": _code_renderer("PhoneField"),
    "markdown": _code_renderer("MarkdownField"),
    "country": _code_renderer("CountryField"),
    "currency": _code_renderer("CurrencyField"),
    "json": _render_json,
    "array": _render_array,
}

TYPES = (*_DJANGO_TYPES, *TYPED)
