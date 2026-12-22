"""``karni make model <Name> [field:type ...]`` — a model on BaseModel.

The field DSL is documented in :mod:`karni_cli.generators.fields`. ``--with
viewset,page,test,factory,seeder`` chains the other generators in the same
run: a viewset (``--access``/``--search`` apply), the list, detail and form
pages for the resource (linked to each other), its API test, an explicit
factory and a seeder. ``-a/--all`` chains viewset, page and test — factories
and seeders are overrides of what Karni already generates, so they are only
written when asked for.

``--external --table <[schema.]table>`` writes a model over a
table or view another system owns, from its columns instead of a field DSL
(:mod:`karni_cli.generators.external`), and always the viewset with it.
"""

from __future__ import annotations

import typer

from karni_cli import project as project_mod
from karni_cli import pyproject_edit
from karni_cli.generators import apitest as test_gen
from karni_cli.generators import external as external_gen
from karni_cli.generators import factory as factory_gen
from karni_cli.generators import migration as migration_gen
from karni_cli.generators import page as page_gen
from karni_cli.generators import seeder as seeder_gen
from karni_cli.generators import viewset as viewset_gen
from karni_cli.generators.core import (
    APP_OPTION,
    DRY_RUN_OPTION,
    FORCE_OPTION,
    App,
    Workspace,
    local_apps,
    project_workspace,
    resolve_app,
    split_csv,
)
from karni_cli.generators.fields import (
    FieldSpec,
    RelationTarget,
    images_extra_note,
    is_protected,
    is_user_target,
    parse_fields,
    pillow_note,
    reinstall_note,
    relation_name,
    render_model_body,
)
from karni_cli.generators.introspect import (
    PK_BASES,
    declared_pk,
    models_file,
    models_in,
    viewset_for,
)
from karni_cli.generators.naming import default_route, kebab, require_pascal, verbose_plural
from karni_cli.generators.pysource import Import, ensure_imports, pystr, replace_or_append
from karni_cli.project import CliError

NAME = "model"
SUMMARY = "Add a model on BaseModel from a field DSL (--with viewset,page,test or -a chains them)."

#: What ``--with`` can chain, in run order.
CHAINABLE = ("viewset", "page", "test", "factory", "seeder")
#: What ``-a/--all`` chains: everything except the explicit overrides (factory, seeder).
ALL = ("viewset", "page", "test")


def _targets(
    ws: Workspace, app: App, model: str, specs: list[FieldSpec]
) -> dict[str, RelationTarget]:
    resolved: dict[str, RelationTarget] = {}
    own = models_in(ws, app)
    for spec in specs:
        if not spec.is_relation:
            continue
        raw = relation_name(spec)
        if is_user_target(raw):
            resolved[spec.name] = RelationTarget("settings.AUTH_USER_MODEL", True, "user")
        elif raw in ("self", model, f"{app.label}.{model}"):
            # The model itself (a course's related courses): Django's "self".
            resolved[spec.name] = RelationTarget(pystr("self"), False, "self")
        elif "." in raw:
            label, _, name = raw.partition(".")
            for other in local_apps(ws):
                if other.label == label and name not in models_in(ws, other):
                    raise CliError(
                        f"Field {spec.name}: app {label} has no model {name}. "
                        f"Create it: karni make model {name} --app {label}",
                        code="C104",
                    )
            resolved[spec.name] = RelationTarget(pystr(raw), False, raw.lower())
        elif raw in own:
            resolved[spec.name] = RelationTarget(pystr(raw), False, f"{app.label}.{raw}".lower())
        else:
            owners = [other for other in local_apps(ws) if raw in models_in(ws, other)]
            if len(owners) != 1:
                where = "several apps" if owners else "no local app"
                raise CliError(
                    f"Field {spec.name}: {where} defines a model {raw!r}. Create it first "
                    f"(karni make model {raw}) or write app.Model, e.g. "
                    f"{spec.name}:{spec.kind}:shop.{raw}.",
                    code="C104",
                )
            target = f"{owners[0].label}.{raw}"
            resolved[spec.name] = RelationTarget(pystr(target), False, target.lower())
    return resolved


#: The extra that installs Pillow, which every ImageField needs.
IMAGES_EXTRA = "images"


def plan_images_extra(ws: Workspace, images: list[str]) -> None:
    """Make the project's ``karni`` dependency ``karni[images]`` for ``images`` (ImageFields).

    The one requirement string in ``pyproject.toml`` is edited in place
    (:mod:`karni_cli.pyproject_edit`), so ``--dry-run`` shows it in the diff.
    A project that lists the extra already is left alone. One the edit cannot
    handle gets the manual step instead, when its Python lacks Pillow.
    """
    has_pillow = project_mod.project_has_module(ws.root, "PIL")
    text = ws.read("pyproject.toml")
    try:
        if text is None:
            raise pyproject_edit.CannotEdit("the project has no pyproject.toml")
        edit = pyproject_edit.add_extra(text, "karni", IMAGES_EXTRA)
    except pyproject_edit.CannotEdit as exc:
        if has_pillow is not True:
            ws.note(f"{pillow_note(images, missing=has_pillow is False)} ({exc}.)")
        return
    if edit is None:
        if has_pillow is False:
            ws.note(reinstall_note(images))
        return
    ws.write("pyproject.toml", edit.text)
    ws.note(images_extra_note(images, edit.before, edit.after))


#: Fields every BaseModel has, which --order may name too.
_BASE_FIELDS = ("created_at", "updated_at", "id")


#: The ``--admin`` styles.
ADMIN_STYLES = ("simple",)


def _field_option(
    specs: list[FieldSpec], value: str, option: str, extra: tuple[str, ...] = ()
) -> str:
    """``--order``/``--key``: a field of the model (``-position`` for descending order)."""
    name = value.lstrip("-") if option == "--order" else value
    if name not in {s.name for s in specs} and name not in (*_BASE_FIELDS, *extra):
        names = ", ".join(s.name for s in specs) or "none"
        raise CliError(
            f"{option} {value}: {name!r} is not a field of the model (fields: {names}). "
            f"Declare it, e.g. {name}:int, or name another.",
            code="C104",
        )
    return value


def position_parent(specs: list[FieldSpec], order: str | None, key: str | None) -> str | None:
    """The parent foreign key of child rows keyed by their position, else ``None``.

    Rows are keyed by position when ``--key`` and ``--order`` name the same
    integer field (``position``): each row is its place in its parent's list.
    The parent is the model's one required foreign key to a model other than
    the user. The generator then writes a unique (parent, position) among
    live rows, so the database refuses two rows at one place.
    """
    if key is None or order != key:
        return None
    field = next((spec for spec in specs if spec.name == key), None)
    if field is None or field.kind != "int":
        return None
    parents = [
        spec.name
        for spec in specs
        if spec.kind == "fk" and not spec.optional and not is_user_target(relation_name(spec))
    ]
    return parents[0] if len(parents) == 1 else None


def plan(
    ws: Workspace,
    app: App,
    name: str,
    field_tokens: list[str],
    *,
    order: str | None = None,
    key: str | None = None,
    natural_key: str | None = None,
    pk: str | None = None,
    admin: str | None = None,
) -> str:
    """Plan the model class in ``<app>/models.py``; returns the class name.

    ``order`` writes ``Meta.ordering``, ``key`` writes ``Karni.import_key``: the
    field ``karni load`` and imports match rows on (for rows nested under a
    parent, the parent plus that field). Child rows keyed by their position
    (``key`` and ``order`` the same integer field) also get a unique (parent,
    position) among live rows (:func:`position_parent`). ``natural_key``
    writes ``Karni.natural_key``: the field that names a row, which loads,
    imports and exports match and refer to rows by. ``pk`` (``uuid`` or
    ``bigint``, else ``KARNI_PK``) picks the base: ``BaseModel`` or
    ``BigIntBaseModel``.

    ``admin="simple"`` writes a list a team sorts by dragging: the model
    inherits ``OrderedModel`` (its own ``position``, new rows last), orders by
    ``position`` unless ``order`` says otherwise, fields get plain names and
    help texts, and ``AdminMeta.simple = True`` leaves out the date drill-down
    and import/export.
    """
    base = _base_class(ws, pk)
    model = require_pascal(name, "Model name")
    specs = parse_fields(field_tokens)
    simple = admin == "simple"
    if simple:
        # OrderedModel declares position itself.
        specs = [spec for spec in specs if spec.name != "position"]
    _require_storage(ws, specs)
    try:
        served = viewset_for(ws, app, model) is not None
    except CliError:  # viewsets.py does not parse: that is its own command's to report
        served = False
    if served:
        ws.api_changed()  # its fields are the API's
    path = models_file(ws, app)
    rel = ws.rel(path)
    body = render_model_body(
        specs,
        model=model,
        app_label=app.label,
        resolve=_targets(ws, app, model, specs),
        line_length=ws.line_length,
        plain=simple,
    )
    bases = f"OrderedModel, {base}" if simple else base
    lines = [f"class {model}({bases}):"]
    if body.inner:
        lines += [*body.inner, ""]
    lines += body.lines
    meta: list[str] = []
    imports = [Import("karni.models", base), *body.imports]
    if simple:
        imports.append(Import("karni.models", "OrderedModel"))
    extra_names = ("position",) if simple else ()
    if simple and order is None:
        order = "position"
    if order is not None:
        ordered = _field_option(specs, order, "--order", extra_names)
        meta.append(f"        ordering = [{pystr(ordered)}]")
    plural = verbose_plural(model)
    if plural is not None:  # Django's own "categorys" is wrong: write the right one
        meta.append(f"        verbose_name_plural = {pystr(plural)}")
    parent = position_parent(specs, order, key)
    if parent is not None and key is not None:
        unique = f"LiveUniqueConstraint(fields=[{pystr(parent)}, {pystr(key)}])"
        line = f"        constraints = [{unique}]"
        if len(line) > ws.line_length:
            line = f"        constraints = [\n            {unique},\n        ]"
        meta.append(line)
        imports.append(Import("karni.fields", "LiveUniqueConstraint"))
    if meta:
        lines += ["", "    class Meta:", *meta]
    if simple:
        lines += ["", "    class AdminMeta:", "        simple = True"]
    karni: list[str] = []
    if natural_key is not None:
        name_field = _field_option(specs, natural_key, "--natural-key")
        karni.append(f"        natural_key = {pystr(name_field)}")
    if key is not None:
        keyed = _field_option(specs, key, "--key", extra_names)
        karni.append(f"        import_key = {pystr(keyed)}")
    if karni:
        lines += ["", "    class Karni:", *karni]
    text_field = next((s.name for s in specs if s.is_text), None)
    if text_field is not None:
        lines += ["", "    def __str__(self) -> str:", f"        return self.{text_field}"]
    if len(lines) == 1:
        lines.append("    pass")
    text = ws.read(path) or ""
    text = ensure_imports(ws, rel, text, imports)
    ws.write(path, replace_or_append(ws, rel, text, model, "\n".join(lines)))
    for note in body.notes:
        ws.note(note)
    if body.images:
        plan_images_extra(ws, body.images)
    return model


def _require_storage(ws: Workspace, specs: list[FieldSpec]) -> None:
    """``file:protected`` / ``image:protected`` need karni-storage added (``C720``)."""
    protected = [spec.name for spec in specs if is_protected(spec)]
    if not protected:
        return
    from karni_cli.settings_edit import block_entries

    settings = ws.read("config/settings.py")
    try:
        apps = block_entries(settings) if settings is not None else []
    except CliError:
        apps = []
    if "karni_storage" not in apps:
        raise CliError(
            f"{', '.join(protected)}: a protected file field needs the storage module. Add it "
            "first: karni add storage (then pip install karni-storage).",
            code="C720",
        )


def _base_class(ws: Workspace, pk: str | None) -> str:
    """The base class for ``--pk`` (``uuid``/``bigint``), else for the project's ``KARNI_PK``."""
    if pk is None:
        pk, note = declared_pk(ws)
        if note:
            ws.note(note)
    if pk not in PK_BASES:
        raise CliError(
            f"--pk {pk}: the key type is one of {', '.join(PK_BASES)} (uuid: BaseModel, "
            "bigint: BigIntBaseModel).",
            code="C106",
        )
    return PK_BASES[pk]


def plan_chain(
    ws: Workspace,
    app: App,
    model: str,
    chain: list[str],
    *,
    access: str | None,
    search: list[str],
    expand: list[str] | None = None,
) -> None:
    """The ``--with`` steps after the model, in :data:`CHAINABLE` order.

    ``expand``: relation fields the detail page asks the API to expand, so it
    shows the related rows' labels instead of raw ids.
    """
    if "viewset" in chain:
        viewset_gen.plan(ws, app, model, access=access, search=search)
    if "page" in chain:
        resource = default_route(model)
        singular = kebab(model)
        specs = [
            page_gen.spec_for(f"{singular}-form", resource=resource, kind="form", path=None),
            page_gen.spec_for(
                f"{singular}-detail", resource=resource, kind="detail", path=None, expand=expand
            ),
            page_gen.spec_for(resource, resource=resource, kind="list", path=None),
        ]
        planned = {path for spec in specs for path in spec.paths}
        for spec in specs:
            page_gen.plan(ws, spec, planned_routes=planned)
    if "test" in chain:
        test_gen.plan(ws, app, model)
    if "factory" in chain:
        factory_gen.plan(ws, app, model)
    if "seeder" in chain:
        seeder_gen.plan(ws, app, model)


def resolve_chain(with_: list[str], all_: bool) -> list[str]:
    chain = [*ALL, *split_csv(with_)] if all_ else split_csv(with_)
    unknown = [item for item in chain if item not in CHAINABLE]
    if unknown:
        raise CliError(
            f"--with {', '.join(unknown)}: unknown (available: {', '.join(CHAINABLE)}).",
            code="C106",
        )
    return [item for item in CHAINABLE if item in chain]


def command(
    name: str = typer.Argument(..., help="Model class name, PascalCase (e.g. Event)."),
    fields: list[str] | None = typer.Argument(
        None,
        help=(
            "Fields as name:type[:arg][?]. Types: str[:len] text int float "
            "decimal[:max:places] bool date datetime url file image uuid choice:a|b fk:Model "
            "m2m:Model o2o:Model. Typed fields (karni.fields): money[:EUR] percent[:min:max] "
            "quantity email[:unique] slug[:source] phone country currency json[:queried] "
            "array:str. A trailing ? makes the field optional."
        ),
        show_default=False,
    ),
    with_: list[str] | None = typer.Option(
        None,
        "--with",
        help="Also generate: viewset, page, test, factory, seeder (comma-separated or repeated).",
    ),
    all_: bool = typer.Option(
        False, "--all", "-a", help="Also generate the viewset, the pages and the API test."
    ),
    access: str | None = typer.Option(
        None,
        "--access",
        help=(
            f"With viewset: {viewset_gen.ACCESS_CHOICES}. public-read: anyone reads, only "
            f"role {viewset_gen.PUBLIC_READ_WRITER!r} (or :<role>) writes. public-create: "
            "anyone creates (a public form), only that role reads and writes."
        ),
    ),
    search: list[str] | None = typer.Option(
        None, "--search", help="With viewset: search_fields (comma-separated)."
    ),
    external: bool = typer.Option(
        False,
        "--external",
        help="A model over a table or view another system owns, written from "
        "the columns of --table (Meta.managed = False, class Karni: external = True), with "
        "its viewset. It reads the database, which must be reachable.",
    ),
    table: str | None = typer.Option(
        None, "--table", help="With --external: the table or view, e.g. sales or reporting.sales."
    ),
    database: str | None = typer.Option(
        None,
        "--database",
        help="With --external: the DATABASES alias the table lives in (class Karni: database).",
    ),
    writable: bool = typer.Option(
        False,
        "--writable",
        help="With --external: let the API and the admin write it (class Karni: writable).",
    ),
    migrate: bool = typer.Option(
        False, "--migrate", help="Run `karni make migration` for the app afterwards."
    ),
    order: str | None = typer.Option(
        None,
        "--order",
        help="Order rows by this field (Meta.ordering), e.g. position or -created_at.",
    ),
    key: str | None = typer.Option(
        None,
        "--key",
        help="The field karni load and imports match rows on (Karni.import_key). Rows nested "
        "under a parent are matched on the parent plus this field, e.g. position. With "
        "--order on the same integer field and one required fk (the parent), the model also "
        "gets a unique (parent, field) among live rows.",
    ),
    natural_key: str | None = typer.Option(
        None,
        "--natural-key",
        help="The field that names a row (Karni.natural_key): karni load, imports and "
        "exports match and refer to rows by it, e.g. year.",
    ),
    admin: str | None = typer.Option(
        None,
        "--admin",
        help="The admin's style: simple = plain names and help texts, a position the team "
        "sorts by dragging (new rows last), no date drill-down, no import or export.",
    ),
    pk: str | None = typer.Option(
        None,
        "--pk",
        help="The primary key: uuid (BaseModel) or bigint (BigIntBaseModel). "
        "Default: KARNI_PK in config/settings.py, else uuid.",
    ),
    app: str | None = APP_OPTION,
    force: bool = FORCE_OPTION,
    dry_run: bool = DRY_RUN_OPTION,
) -> None:
    """Add `class NAME(BaseModel)` with FIELDS to APP/models.py (BigIntBaseModel with --pk bigint).

    Example: karni make model Event title:str:200 starts_at:datetime
    "status:choice:draft|live" organizer:fk:User 'venue:fk:Venue?' -a
    --access owned:organizer

    karni make model Sale --external --table reporting.sales
    [--database warehouse] [--writable] writes a plain models.Model over that
    existing table or view from its columns (Meta.managed = False, class Karni:
    external = True), and its viewset. The database must be reachable.
    """
    ws = project_workspace(force)
    external_gen.check_options(
        external=external,
        table=table,
        database=database,
        writable=writable,
        fields=fields or [],
        key=key,
    )
    if admin is not None and admin not in ADMIN_STYLES:
        raise CliError(f"--admin {admin}: the styles are {', '.join(ADMIN_STYLES)}.", code="C106")
    if admin is not None and external:
        raise CliError("--admin applies to a model Karni writes, not to --external.", code="C004")
    chain = resolve_chain(with_ or [], all_)
    if external and "viewset" not in chain:
        chain = ["viewset", *chain]  # an external model always gets its viewset
    if (access or search) and "viewset" not in chain:
        raise CliError(
            "--access/--search configure the viewset: add --with viewset (or -a).", code="C004"
        )
    target = resolve_app(ws, app)
    if all_ and not ws.is_dir("frontend"):
        chain = [item for item in chain if item != "page"]
        ws.note("note: no frontend/ directory, so pages are skipped.")
    if external and table is not None:
        model = external_gen.plan(
            ws, target, name, table=table, database=database, writable=writable, order=order
        )
    else:
        model = plan(
            ws,
            target,
            name,
            fields or [],
            order=order,
            key=key,
            natural_key=natural_key,
            pk=pk,
            admin=admin,
        )
    expand = [
        spec.name
        for spec in parse_fields(fields or [])
        if spec.is_relation and not is_user_target(relation_name(spec))
    ]
    plan_chain(ws, target, model, chain, access=access, search=split_csv(search), expand=expand)
    if external and not migrate:
        ws.note(
            f"next: karni make migration --app {target.label} records the model with "
            "managed=False (no SQL ever runs for it), and karni check compares it with the table"
        )
    elif not migrate:
        ws.note(f"next: karni make migration --app {target.label}")
    ws.commit(dry_run=dry_run)
    if migrate and not dry_run:
        code = migration_gen.run(ws.root, target.label)
        if code != 0:
            raise typer.Exit(code)
