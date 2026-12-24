"""``karni make form <name> <field:type> ... [--notify SETTING]``: a public form, end to end.

One command gives a site a form that works with and without JavaScript and
cannot be abused, for a contact form, a booking request, a newsletter
sign-up or a job application alike. It writes project code only. The
runtime is the ``karni-site`` module:

* ``<app>/models.py``: the model, with the visitor's fields from the field
  DSL, a ``status`` StateField for the inbox (``--states``, default
  ``new>replied|new>archived|replied>archived``), staff-only ``notes``, and
  ``class Karni`` (``field_roles`` hides both from visitors, ``audit`` and
  ``dashboard``) and ``class AdminMeta`` (the admin inbox: newest first,
  filtered by status, searchable).
* ``<app>/viewsets.py``: a BaseViewSet with ``create=Public()``, read and
  written by ``--role`` (default ``staff``). Karni limits each visitor's
  creates (``KARNI_PUBLIC_CREATE_RATE``) and gives the form a honeypot
  field by itself, so no throttle code is written.
* With ``--notify SETTING``: a queued listener in ``<app>/listeners.py``
  that calls ``karni_site.notify.notify_recipients``, the email's subject
  and body templates under ``<app>/templates/<app>/email/``, the setting
  in config/settings.py and a line in .env.example and .env.prod.example.
  Without it nothing is sent.
* ``<app>/tests/test_<name>_form.py``: anonymous submit, the form without
  JavaScript, the email, the protected fields, the rate limit and
  staff-only reading.
* With a ``frontend/``: the staff app's list, detail and form pages.
* ``config/urls.py`` includes ``karni_site.urls`` (the view the form posts
  to), and the project gets ``karni-site`` as ``karni add site`` would.

It prints the tag to put in a page, ``{% karni_form "<name>" %}``. When the
project's site came from ``karni import design`` and one of its templates
holds a ``<form>``, it names the template and the line, and prints the tag
with the arguments that keep that form's own class names, labels, rows,
button and control attributes (a textarea's ``rows``, an input's ``min``,
``max``, ``step`` or ``pattern``). ``karni make form <name> --tag`` prints
the tag again later and writes nothing.
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

import typer

from karni_cli.commands.add import record_guidance
from karni_cli.design.forms import DesignForm, best_match, forms_in, match_fields, suggest_tag
from karni_cli.generators import migration as migration_gen
from karni_cli.generators import model as model_gen
from karni_cli.generators import site as site_gen
from karni_cli.generators import viewset as viewset_gen
from karni_cli.generators.core import (
    APP_OPTION,
    DRY_RUN_OPTION,
    FORCE_OPTION,
    SETTINGS,
    App,
    Workspace,
    local_apps,
    project_workspace,
    resolve_app,
)
from karni_cli.generators.fields import (
    FieldSpec,
    choice_options,
    is_user_target,
    parse_fields,
    relation_name,
    render_model_body,
)
from karni_cli.generators.introspect import models_file
from karni_cli.generators.lifecycle_fields import _states
from karni_cli.generators.naming import default_route, humanize, pascal, pluralize, snake
from karni_cli.generators.pysource import (
    Import,
    append,
    call,
    comment,
    docstring,
    ensure_imports,
    parse,
    pystr,
    replace_or_append,
    top_level,
    tuple_literal,
)
from karni_cli.project import CliError

NAME = "form"
SUMMARY = "Add a public form: model, viewset, notification, tests, staff pages ({% karni_form %})."

#: The inbox lifecycle every form gets unless --states says otherwise.
DEFAULT_STATES = "new>replied|new>archived|replied>archived"
#: Field types a visitor types or picks. The rest (money, json, ranges...) are not form input.
FORM_TYPES = (
    "str",
    "text",
    "email",
    "url",
    "phone",
    "int",
    "float",
    "decimal",
    "bool",
    "date",
    "datetime",
    "choice",
    "country",
    "file",
    "image",
    "fk",
    "m2m",
)
#: The fields the command adds to every form's model.
STATUS, NOTES, SEARCH = "status", "notes", "search"
ENV_EXAMPLE = Path(".env.example")
ENV_PROD_EXAMPLE = Path(".env.prod.example")
#: The section of .env.prod.example the recipients go above (karni make deploy compose).
ENV_PROD_BEFORE = "# --- Database and Redis"
ENV_SECTION = "# --- Forms (karni make form) ----------------------------------------------"
_SETTING = re.compile(r"^[A-Z][A-Z0-9_]*$")
_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_LISTABLE = frozenset({"str", "email", "url", "phone", "int", "float", "decimal", "bool", "date"})
_LISTABLE |= frozenset({"datetime", "choice", "country", "fk"})


# validation


def form_name(raw: str) -> str:
    """The form's name, snake_case (``booking-request`` becomes ``booking_request``)."""
    name = snake(raw.replace("-", "_"))
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", raw) or not _NAME.match(name):
        raise CliError(
            f"Form name {raw!r} must be a word in snake_case, e.g. contact or booking_request.",
            code="C103",
        )
    return name


_LIST_TOKEN = re.compile(r"^([a-z][a-z0-9_]*):list:([A-Z][A-Za-z0-9]*)(\??)$")
#: The fields of a list model staff manage (``area:list:VolunteerArea``).
LIST_FIELDS: Final = ("name:str:80", "slug:slug:name", "position:int")
LISTS_FILE: Final = Path("content") / "lists.json"


def list_targets(tokens: list[str]) -> dict[str, str]:
    """``{field: ListModel}`` for each ``name:list:Model`` token."""
    found: dict[str, str] = {}
    for token in tokens:
        match = _LIST_TOKEN.match(token.strip())
        if match:
            found[match.group(1)] = match.group(2)
    return found


def form_fields(tokens: list[str]) -> list[FieldSpec]:
    """The visitor's fields: the model DSL, limited to what a person types or picks.

    ``area:list:VolunteerArea`` is a choice from a list staff manage: a foreign key to
    that list model, which :func:`plan_lists` writes.
    """
    tokens = [
        f"{m.group(1)}:fk:{m.group(2)}{m.group(3)}" if (m := _LIST_TOKEN.match(t.strip())) else t
        for t in tokens
    ]
    if not tokens:
        raise CliError(
            "karni make form needs the fields a visitor fills, e.g. name:str email:email "
            "message:text.",
            code="C104",
        )
    specs = parse_fields(tokens)
    for spec in specs:
        if spec.name in {STATUS, NOTES}:
            raise CliError(
                f"Field {spec.name!r}: karni make form adds {STATUS} (the inbox lifecycle, "
                f"--states) and {NOTES} (staff-only) itself. Name the visitor's field another "
                "way, e.g. topic or message.",
                code="C104",
            )
        if spec.kind not in FORM_TYPES:
            raise CliError(
                f"Field {spec.name}:{spec.kind}: a public form takes what a visitor types or "
                f"picks ({', '.join(FORM_TYPES)}). Add other columns to the model afterwards.",
                code="C104",
            )
        if spec.is_relation and is_user_target(relation_name(spec)):
            raise CliError(
                f"Field {spec.name}: a visitor cannot pick a user. A form a signed-in user "
                "sends is a model with an owner: karni make model ... --access owned:<field>.",
                code="C104",
            )
    return specs


def setting_name(raw: str | None) -> str | None:
    if raw is None:
        return None
    if not _SETTING.match(raw):
        raise CliError(
            f"--notify {raw!r}: name a Django setting in capitals, e.g. ENQUIRY_RECIPIENTS. "
            "It holds the addresses each new submission is emailed to.",
            code="C106",
        )
    return raw


def states_spec(raw: str | None) -> str:
    spec = (raw or DEFAULT_STATES).strip()
    _states(STATUS, spec)  # raises C370 naming the problem
    return spec


# the model


def _first(specs: list[FieldSpec], kinds: set[str]) -> FieldSpec | None:
    return next((spec for spec in specs if spec.kind in kinds), None)


def searched(specs: list[FieldSpec]) -> list[str]:
    """The fields staff search the inbox by: the short text a visitor typed."""
    return [spec.name for spec in specs if spec.kind in {"str", "email", "phone"}][:4]


def _admin_meta(specs: list[FieldSpec], line: int) -> list[str]:
    shown = [spec.name for spec in specs if spec.kind in _LISTABLE][:4]
    filters = [STATUS, *(spec.name for spec in specs if spec.kind in {"choice", "bool"})][:4]
    search = searched(specs)
    indent = "        "

    def names(head: str, items: list[str]) -> str:
        return tuple_literal(head, [pystr(item) for item in items], indent, line)

    lines = [
        "    class AdminMeta:",
        f"{indent}# The inbox in the admin: newest first, filtered by status.",
        names("list_display = ", [*shown, STATUS, "created_at"]),
        names("list_filter = ", filters),
    ]
    if search:
        lines.append(names("search_fields = ", search))
    lines.append(names("ordering = ", ["-created_at"]))
    return lines


#: The roles karni-site declares for a site that read a form's staff-only fields too:
#: the owner (everything) and the viewer (reads the inbox).
SITE_READERS = ("owner", "viewer")


def site_readers(ws: Workspace, role: str) -> tuple[str, ...]:
    """Who reads the inbox's status and notes: ``role``, and on a site the owner and viewer."""
    from karni_cli.kinds import project_kind

    kind = project_kind(ws.root)
    if kind is None or not kind.site:
        return (role,)
    return tuple(dict.fromkeys((role, *SITE_READERS)))


def plan_model(
    ws: Workspace, app: App, model: str, name: str, specs: list[FieldSpec], states: str, role: str
) -> None:
    """``class <Model>(BaseModel)`` with the visitor's fields, the inbox status and notes."""
    from karni_cli.generators.fields import parse_field

    status = parse_field(f"{STATUS}:state:{states}")
    path = models_file(ws, app)
    rel = ws.rel(path)
    line = ws.line_length
    body = render_model_body(
        [*specs, status],
        model=model,
        app_label=app.label,
        resolve=model_gen._targets(ws, app, model, specs),
        line_length=line,
    )
    verbose = humanize(name).lower()
    lines = [
        f"class {model}(BaseModel):",
        docstring(
            f"What a visitor sends with {{% karni_form {pystr(name)} %}} on the public site. "
            f"Visitors fill the fields above {STATUS}. Only role {role!r} reads them"
            + (" (and the site's owner and viewer)." if site_readers(ws, role) != (role,) else "."),
            "    ",
            line,
        ),
        "",
    ]
    if body.inner:
        lines += [*body.inner, ""]
    lines += body.lines
    lines.append(
        call(
            f"{NOTES} = models.TextField",
            ["blank=True", 'help_text="Staff only: visitors never see or send it."'],
            "    ",
            line,
        )
    )
    imports = [
        Import("typing", "ClassVar"),
        Import("karni.models", "BaseModel"),
        Import("django.db", "models"),
        *body.imports,
    ]
    search = searched(specs)
    if search and all(spec.name != SEARCH for spec in specs):
        lines += [
            "    # What ?search= and the staff app's search box match, through an index.",
            call(
                f"{SEARCH} = SearchField",
                [f"sources=[{', '.join(map(pystr, search))}]"],
                "    ",
                line,
            ),
        ]
        imports.append(Import("karni.fields", "SearchField"))
    readers = site_readers(ws, role)
    roles = (
        "(" + ", ".join(pystr(slug) for slug in readers) + ("," if len(readers) == 1 else "") + ")"
    )
    head = "        field_roles: ClassVar[dict[str, tuple[str, ...]]] = "
    entries = [f"{pystr(STATUS)}: {roles}", f"{pystr(NOTES)}: {roles}"]
    rule = head + "{" + ", ".join(entries) + "}"
    if len(rule) > line:  # ruff format: one entry per line, trailing comma
        rule = "\n".join([head + "{", *(f"            {entry}," for entry in entries), "        }"])
    plural = pluralize(verbose)
    if plural != f"{verbose}s":  # Django's own plural only adds an s ("enquirys")
        lines += ["", "    class Meta:", f"        verbose_name_plural = {pystr(plural)}"]
    lines += [
        "",
        "    class Karni:",
        "        audit = True  # every change staff make shows on the History tab",
        "        dashboard = True  # counts per status on the staff app's home page",
        comment(
            "Only the role sees or sets these: the API, the form and the admin hide them "
            "from everyone else.",
            "        ",
            line,
        ),
        rule,
        "",
        *_admin_meta(specs, line),
    ]
    text_field = _first(specs, {"str", "email"})
    if text_field is not None:
        lines += ["", "    def __str__(self) -> str:", f"        return self.{text_field.name}"]
    text = ws.read(path) or ""
    text = ensure_imports(ws, rel, text, imports)
    ws.write(path, replace_or_append(ws, rel, text, model, "\n".join(lines)))
    for note in body.notes:
        if "moves" not in note:
            ws.note(note)
    if body.images:
        model_gen.plan_images_extra(ws, body.images)


# the notification


def _shown_when(spec: FieldSpec) -> str:
    """The condition under which an optional field's line is in the email: it has a value."""
    value = f"submission.{spec.name}"
    if spec.kind == "m2m":
        return f"{value}.exists"
    if spec.kind in {"int", "float", "decimal", "bool"}:
        return f"{value} is not None"  # 0 and no are values
    return value


def _email_line(spec: FieldSpec) -> str:
    label = humanize(spec.name)
    value = f"submission.{spec.name}"
    if spec.kind == "text":
        return f"{label}:\n{{{{ {value} }}}}"
    if spec.kind in {"choice", "country"}:
        return f"{label}: {{{{ submission.get_{spec.name}_display }}}}"
    if spec.kind == "date":
        return f'{label}: {{{{ {value}|date:"j M Y" }}}}'
    if spec.kind == "datetime":
        return f'{label}: {{{{ {value}|date:"j M Y, H:i" }}}}'
    if spec.kind == "bool":
        return f'{label}: {{{{ {value}|yesno:"yes,no" }}}}'
    if spec.kind in {"file", "image"}:
        return f"{label}: {{{{ {value}.name }}}}"
    if spec.kind == "m2m":
        return f'{label}: {{{{ {value}.all|join:", " }}}}'
    return f"{label}: {{{{ {value} }}}}"


def email_templates(
    ws: Workspace, app: App, name: str, specs: list[FieldSpec], setting: str
) -> str:
    """The subject and body templates. Returns the template stem for the listener."""
    verbose = humanize(name).lower()
    stem = f"{app.label}/email/{name}"
    folder = app.file("templates", app.label, "email")
    titled = next((s for s in specs if s.name in {"subject", "title", "topic"}), None)
    named = _first(specs, {"str"})
    if titled is not None and titled.kind in {"str", "choice"}:
        shown = (
            f"submission.get_{titled.name}_display"
            if titled.kind == "choice"
            else f"submission.{titled.name}"
        )
        subject = f"New {verbose}: {{{{ {shown} }}}}"
        if titled.optional:
            subject = (
                f"New {verbose}{{% if submission.{titled.name} %}}: {{{{ {shown} }}}}{{% endif %}}"
            )
    elif named is not None:
        subject = f"New {verbose} from {{{{ submission.{named.name} }}}}"
        if named.optional:
            subject = (
                f"New {verbose}{{% if submission.{named.name} %}} from "
                f"{{{{ submission.{named.name} }}}}{{% endif %}}"
            )
    else:
        subject = f"New {verbose} from the website"
    ws.create(
        folder / f"{name}_subject.txt",
        f"{{# The subject of the email each new {verbose} sends to settings.{setting}. One line. #}}\n"
        f"{subject}\n",
    )
    email = _first(specs, {"email"})
    body = [
        (
            f"{{# The email each new {verbose} sends to settings.{setting} (karni_site.notify). "
            "Plain text, so autoescape is off. A field the visitor left empty is left out. "
            "Edit it freely. #}"
        ),
        f"{{% autoescape off %}}A new {verbose} arrived from the website.",
        "",
    ]
    # An optional field's line hangs off the line before it, inside {% if %}, so an empty
    # value leaves no line and no blank line behind.
    for spec in specs:
        if spec.kind == "text":
            continue
        if spec.optional:
            body[-1] += f"{{% if {_shown_when(spec)} %}}\n{_email_line(spec)}{{% endif %}}"
        else:
            body.append(_email_line(spec))
    body.append("")
    for spec in specs:
        if spec.kind != "text":
            continue
        if spec.optional:
            body[-1] += f"{{% if {_shown_when(spec)} %}}\n{_email_line(spec)}\n{{% endif %}}"
        else:
            body += [_email_line(spec), ""]
    if email is not None:
        line = f"Reply to this email to answer {{{{ submission.{email.name} }}}}."
        if email.optional:
            body[-1] += f"{{% if submission.{email.name} %}}\n{line}{{% endif %}}"
        else:
            body.append(line)
    if ws.is_dir("frontend"):
        body.append(
            f"Staff app: {{{{ frontend_url }}}}/{default_route(pascal(name))}/{{{{ submission.pk }}}}"
        )
    body += ["In the admin: {{ admin_url }}{% endautoescape %}", ""]
    ws.create(folder / f"{name}_body.txt", "\n".join(body))
    return stem


def plan_listener(
    ws: Workspace, app: App, model: str, name: str, specs: list[FieldSpec], setting: str, stem: str
) -> str:
    """``@on_created(<Model>, queued=True)`` calling ``notify_recipients``. Returns its name."""
    function = f"notify_{name}"
    param = name if name != function else "row"
    line = ws.line_length
    email = _first(specs, {"email"})
    args = [param, f"setting={pystr(setting)}", f"template={pystr(stem)}"]
    if email is not None:
        args.append(f"reply_to={param}.{email.name}")
    lines = [
        f"@on_created({model}, queued=True)",
        f"def {function}({param}: {model}) -> None:",
        docstring(
            f"Emails each new {humanize(name).lower()} to settings.{setting} (after commit).",
            "    ",
            line,
        ),
        call("notify_recipients", args, "    ", line),
    ]
    path = app.file("listeners.py")
    rel = ws.rel(path)
    imports = [
        Import("karni.events", "on_created"),
        Import("karni_site.notify", "notify_recipients"),
        Import(f"{app.module}.models", model),
    ]
    text = ensure_imports(ws, rel, ws.read(path) or "", imports)
    ws.write(path, replace_or_append(ws, rel, text, function, "\n".join(lines)))
    return function


def plan_setting(ws: Workspace, name: str, setting: str) -> None:
    """``SETTING = env.list("SETTING", default=[])`` in settings.py, the two env examples."""
    rel = SETTINGS.as_posix()
    text = ws.read(SETTINGS)
    if text is None:
        raise CliError(f"{rel} not found. Run inside a Karni project.", code="C001")
    if top_level(parse(ws, rel, text), setting) is None:
        block = (
            comment(
                f"Who is emailed each new {humanize(name).lower()} (karni make form {name} "
                f"--notify). Comma-separated in .env: {setting}=team@example.com",
                "",
                ws.line_length,
            )
            + f"\n{setting} = env.list({pystr(setting)}, default=[])  # noqa: F821\n"
        )
        ws.write(SETTINGS, append(text, block))
    verbose = humanize(name).lower()
    _env_lines(
        ws,
        ENV_EXAMPLE,
        setting,
        [
            f"# Who is emailed each new {verbose} form submission, comma-separated.",
            f"# {setting}=team@example.com",
        ],
    )
    _env_lines(
        ws,
        ENV_PROD_EXAMPLE,
        setting,
        [
            f"# Who is emailed each new {verbose} form submission, comma-separated. Empty",
            "# sends nothing: the submissions still wait in the admin.",
            f"{setting}=",
        ],
        before=ENV_PROD_BEFORE,
    )


def _env_lines(
    ws: Workspace, path: Path, setting: str, added: list[str], *, before: str | None = None
) -> None:
    """``added`` in the forms section of an env file, unless it names ``setting`` already.

    The section goes at the end, or above the line starting with ``before``.
    """
    text = ws.read(path)
    if text is None or re.search(rf"^#?\s*{setting}=", text, re.MULTILINE):
        return
    lines = text.rstrip("\n").split("\n")
    if ENV_SECTION in lines:
        index = lines.index(ENV_SECTION) + 1
        while index < len(lines) and lines[index].strip():
            index += 1
        lines[index:index] = added
    else:
        at = next((i for i, line in enumerate(lines) if before and line.startswith(before)), None)
        if at is None:
            lines += ["", ENV_SECTION, *added]
        else:
            lines[at:at] = [ENV_SECTION, *added, ""]
    ws.write(path, "\n".join(lines) + "\n")


# the site


def _design_record(ws: Workspace) -> dict[str, Any] | None:
    text = ws.read(Path(".karni") / "design.json")
    if not text:
        return None
    try:
        record = json.loads(text)
    except ValueError:
        return None
    return record if isinstance(record, dict) else None


def _page_keys(record: dict[str, Any]) -> dict[str, str]:
    """Template name → the first part of its blocks' keys, as the import gave them."""
    found: dict[str, str] = {}
    base = record.get("base")
    if isinstance(base, dict) and base.get("template"):
        found[str(base["template"])] = "shared"
    for entry in record.get("partials") or []:
        if isinstance(entry, dict) and entry.get("template"):
            found[str(entry["template"])] = "shared"
    for key in ("pages", "error_pages"):
        for entry in record.get(key) or []:
            if isinstance(entry, dict) and entry.get("template"):
                name = str(entry.get("name") or "")
                found[str(entry["template"])] = re.sub(r"[^a-z0-9_]+", "_", name.lower()) or "page"
    return found


def design_forms(ws: Workspace) -> list[tuple[str, DesignForm]]:
    """``(template path, form)`` for every ``<form>`` in the imported design's templates."""
    return [(path, form) for path, form, _page in _design_forms(ws)]


def _design_forms(ws: Workspace) -> list[tuple[str, DesignForm, str]]:
    """``(template path, form, page key)`` for every ``<form>`` of the imported templates."""
    record = _design_record(ws)
    if record is None:
        return []
    label = str(record.get("app") or "")
    app = next((a for a in local_apps(ws) if label in (a.label, a.module)), None)
    if app is None:
        return []
    pages = _page_keys(record)
    found: list[tuple[str, DesignForm, str]] = []
    for template, page in pages.items():
        path = app.file("templates", template)
        source = ws.read(path)
        if source is None:
            continue
        found += [(ws.rel(path), form, page) for form in forms_in(source)]
    return found


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def design_options(ws: Workspace, field: str, kinds: Mapping[str, str]) -> list[tuple[str, str]]:
    """``(value, label)`` of the imported design's select that fills ``field``, or ``[]``."""
    found = _design_forms(ws)
    best = best_match([form for _, form, _page in found], kinds) if found else None
    if best is None:
        return []
    matches, _unmatched = match_fields(best, kinds)
    control = next((m.design for m in matches if m.model == field), None)
    item = next((f for f in best.fields if f.name == control), None)
    return list(item.options) if item is not None else []


def plan_lists(ws: Workspace, app: App, lists: Mapping[str, str], kinds: Mapping[str, str]) -> None:
    """The list models of ``name:list:Model`` fields, their viewsets and the rows to load.

    A list is a model with a ``name``, a ``slug`` (the key ``karni load`` matches on) and a
    ``position``, read by anyone (``public-read``) and edited in the admin. Its rows are the
    design's own ``<option>`` texts, written to ``content/lists.json`` for ``karni load``.
    """
    rows: dict[str, list[dict[str, Any]]] = {}
    for field, model in lists.items():
        text = ws.read(models_file(ws, app)) or ""
        if not re.search(rf"^class {model}\(", text, re.MULTILINE):
            model_gen.plan(ws, app, model, list(LIST_FIELDS), order="position", key="slug")
            viewset_gen.plan(ws, app, model, access="public-read", search=[])
            ws.note(f"list: {model} (name, slug, position) is edited in the admin, read by anyone")
        options = design_options(ws, field, kinds)
        if options:
            rows[f"{app.label}.{model}"] = [
                {"name": label, "slug": _slug(label), "position": index}
                for index, (_value, label) in enumerate(options, start=1)
            ]
            ws.note(
                f"list: {len(options)} rows of {model} from the design's options: "
                f"karni load {LISTS_FILE.as_posix()} (after karni migrate)"
            )
        else:
            ws.note(f"list: no design options found for {field}: add the {model} rows in the admin")
    if not rows:
        return
    current = ws.read(LISTS_FILE)
    try:
        merged = json.loads(current) if current else {}
    except ValueError:
        merged = {}
    merged.update(rows)
    ws.write(LISTS_FILE, json.dumps(merged, indent=2, ensure_ascii=False) + "\n")


def _editable(ws: Workspace) -> bool:
    """Whether the import made the site editable (``--editable``)."""
    record = _design_record(ws) or {}
    return bool((record.get("editable") or {}).get("enabled"))


def design_notes(ws: Workspace, name: str, fields: Mapping[str, str]) -> None:
    """Which imported template holds the ``<form>`` this one replaces, and the tag that keeps it.

    ``fields`` maps the form's field names to their kinds (``"date"``). The
    design's controls are matched to them by name, then by their label and
    type (:func:`karni_cli.design.forms.match_fields`), and the notes say
    which control fills which field and which fill none.
    """
    found = _design_forms(ws)
    if not found:
        return
    best = best_match([form for _, form, _page in found], fields)
    for template, form, _page in found:
        mark = form is best
        ws.note(
            f"design: {template}:{form.line}: <form"
            + (f' id="{form.id}"' if form.id else "")
            + (f' action="{form.action}"' if form.action else "")
            + f"> with {', '.join(form.names) or 'no named fields'}"
            + (f" (the fields of {name})" if mark else "")
        )
    if best is None:
        ws.note(
            f'design: no <form> there has the fields of {name}. Put {{% karni_form "{name}" %}} '
            "where the form belongs."
        )
        return
    template, page = next((t, p) for t, form, p in found if form is best)
    matches, unmatched = match_fields(best, fields)
    ws.note(
        "fields: the design's form fills "
        + ", ".join(match.describe(best) for match in matches)
        + "."
    )
    editable = f"{page}.{name}" if _editable(ws) else ""
    filled = {match.model for match in matches}
    extra = [field_name for field_name in fields if field_name not in filled]
    lines = [
        f"replace: in {template}, replace that <form> ... </form> (line {best.line}) with:",
        f"    {suggest_tag(name, best, fields, editable=editable)}",
    ]
    if unmatched:
        lines.append(
            f"  The design's form also asks for {', '.join(unmatched)}, which no field of {name} "
            "fills: add them to the command, rename a field to match, or leave them out."
        )
    if extra:
        lines.append(
            f"  {name} also has {', '.join(extra)}, which the design's form does not show: the "
            'tag renders them too (fields="..." chooses which).'
        )
    if editable:
        lines.append(
            f'  editable="{editable}": the labels, placeholders, button and sent message are '
            f"blocks the client edits in the admin (Page content, {editable}.*)."
        )
    if any(item.attrs for item in best.fields):
        lines.append(
            '  attrs="...": the design\'s own rows, min, max, step or pattern on those fields.'
        )
    lines.append(f"  `karni make form {name} --tag` prints this again, and writes nothing.")
    ws.note("\n".join(lines))


#: Django field classes and the field DSL kind each one is, for ``--tag`` (no Django needed).
_KINDS: Final[dict[str, str]] = {
    "CharField": "str",
    "SlugField": "str",
    "TextField": "text",
    "EmailField": "email",
    "URLField": "url",
    "PhoneField": "phone",
    "IntegerField": "int",
    "SmallIntegerField": "int",
    "BigIntegerField": "int",
    "PositiveIntegerField": "int",
    "PositiveSmallIntegerField": "int",
    "FloatField": "float",
    "DecimalField": "decimal",
    "BooleanField": "bool",
    "DateField": "date",
    "DateTimeField": "datetime",
    "CountryField": "country",
    "FileField": "file",
    "ImageField": "image",
    "ForeignKey": "fk",
    "ManyToManyField": "m2m",
}


def model_fields(ws: Workspace, app: App, model: str) -> dict[str, str]:
    """The visitor's fields of the form's model in ``<app>/models.py``: name -> DSL kind.

    Read from the source, as ``karni make form`` wrote them. The inbox's own
    fields (status, notes, search) are left out, and so is anything a visitor
    does not fill.

    :raises CliError: ``C105`` when the app has no such model yet.
    """
    path = models_file(ws, app)
    rel = ws.rel(path)
    text = ws.read(path) or ""
    cls = next(
        (
            node
            for node in (parse(ws, rel, text).body if text else [])
            if isinstance(node, ast.ClassDef) and node.name == model
        ),
        None,
    )
    if cls is None:
        raise CliError(
            f"{rel} has no class {model}, so there is no form to print a tag for. Make it "
            f"first: karni make form {snake(model)} <field:type> ... (--tag prints the tag of a "
            "form made already).",
            code="C105",
        )
    found: dict[str, str] = {}
    for stmt in cls.body:
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1):
            continue
        target, value = stmt.targets[0], stmt.value
        if not isinstance(target, ast.Name) or not isinstance(value, ast.Call):
            continue
        if target.id in {STATUS, NOTES, SEARCH}:
            continue
        called = value.func
        name = called.attr if isinstance(called, ast.Attribute) else getattr(called, "id", "")
        kind = _KINDS.get(name)
        if kind is None:
            continue
        if kind == "str" and any(keyword.arg == "choices" for keyword in value.keywords):
            kind = "choice"
        found[target.id] = kind
    return found


def print_tag(ws: Workspace, app: App, raw_name: str, tokens: list[str]) -> None:
    """``--tag``: the tag and the design notes again, for a form made already. Writes nothing."""
    name = form_name(raw_name)
    fields = (
        {spec.name: spec.kind for spec in form_fields(tokens)}
        if tokens
        else model_fields(ws, app, pascal(name))
    )
    ws.note(f'tag: {{% load karni_site %}} then {{% karni_form "{name}" %}} in a site template')
    design_notes(ws, name, fields)
    for note in ws.notes:
        typer.echo(note)


# the tests


def _sample(spec: FieldSpec, app_label: str) -> str:
    """A Python expression for a valid value of ``spec`` in a multipart post."""
    if spec.kind == "email":
        return pystr("ada@example.com")
    if spec.kind == "text":
        return pystr("Hello. This is a sample message.")
    if spec.kind == "url":
        return pystr("https://example.com/")
    if spec.kind == "phone":
        return pystr("+14155550123")
    if spec.kind in {"int", "decimal"}:
        return pystr("3")
    if spec.kind == "float":
        return pystr("1.5")
    if spec.kind == "bool":
        return pystr("true")
    if spec.kind == "date":
        return pystr("2030-01-15")
    if spec.kind == "datetime":
        return pystr("2030-01-15T10:30")
    if spec.kind == "choice":
        return pystr(choice_options(spec)[0][0])
    if spec.kind == "country":
        return pystr("US")
    if spec.kind == "file":
        return f"file_upload({pystr(spec.name)})"
    if spec.kind == "image":
        return f"image_upload({pystr(spec.name)})"
    if spec.kind in {"fk", "m2m"}:
        created = f"str(create({pystr(_relation_label(spec, app_label))}).pk)"
        return f"[{created}]" if spec.kind == "m2m" else created
    size = int(spec.args[0]) if spec.args and spec.args[0].isdigit() else 255
    named = spec.name in {"name", "full_name", "your_name"}
    text = "Ada Lovelace" if named else f"A sample {humanize(spec.name).lower()}"
    return pystr(text[:size])


def _relation_label(spec: FieldSpec, app_label: str) -> str:
    """``app_label.Model`` for ``create()``: the DSL's target, qualified by the form's app."""
    name = relation_name(spec)
    return name if "." in name else f"{app_label}.{name}"


def render_tests(
    ws: Workspace,
    app: App,
    model: str,
    viewset: str,
    name: str,
    specs: list[FieldSpec],
    *,
    setting: str | None,
    role: str,
) -> str:
    """The form's test module, ruff-clean in the project's layout."""
    route = default_route(model)
    verbose = humanize(name).lower()
    # The initial state is read from the model, so editing the states later keeps the tests true.
    initial = f"{model}().{STATUS}"
    required = [spec for spec in specs if not spec.optional]
    sample = required or specs
    email = _first(specs, {"email"})
    lines = [
        docstring(
            f"The {verbose} form (karni make form {name}): anyone may send it, role {role!r} "
            "reads it.",
            "",
            ws.line_length,
        ),
        "",
        f"API = {pystr('/api/' + route + '/')}",
        "",
        "",
        "def valid() -> dict[str, Any]:",
        '    """A submission that passes every check (a new dict, and new files, each call)."""',
        "    return {",
        *(f"        {pystr(spec.name)}: {_sample(spec, app.label)}," for spec in sample),
        "    }",
        "",
        "",
        "@pytest.fixture(autouse=True)",
        "def _in_process(settings: Settings, tmp_path: Path) -> None:",
        "    settings.CELERY_TASK_ALWAYS_EAGER = True  # queued listeners run inside the test",
        "    settings.CELERY_TASK_EAGER_PROPAGATES = True",
        "    settings.MEDIA_ROOT = str(tmp_path)  # uploads go to a folder the test owns",
    ]
    if setting:
        lines.append(f'    settings.{setting} = ["team@example.com"]')
    lines += [
        "",
        "",
        "def test_anyone_may_send_it(client: Client) -> None:",
        "    response = client.post(API, valid())",
        "    assert response.status_code == 201, response.content",
        f"    assert {model}.objects.get().{STATUS} == {initial}",
        "",
        "",
        "def test_it_works_without_javascript(client: Client) -> None:",
        f'    form = reverse("karni_site:form", args=[{pystr(name)}])',
        '    sent = client.post(form, {**valid(), "karni-next": "/"})',
        f'    assert (sent.status_code, sent["Location"]) == (303, "/?sent={name}")',
        "    # Nothing filled in: the page comes back with the errors (here the plain page,",
        "    # since /no-such-page/ is not a page of the site).",
        '    refused = client.post(form, {"karni-next": "/no-such-page/"})',
        "    assert refused.status_code == 400",
        f"    assert {model}.objects.count() == 1",
        "",
        "",
    ]
    if setting:
        lines += [
            "def test_the_recipients_are_emailed(",
            "    client: Client, django_capture_on_commit_callbacks: Callable[..., Any]",
            ") -> None:",
            "    with django_capture_on_commit_callbacks(execute=True):",
            "        client.post(API, valid())",
            '    assert [message.to for message in mail.outbox] == [["team@example.com"]]',
        ]
        if email is not None and not email.optional:
            lines.append('    assert mail.outbox[0].reply_to == ["ada@example.com"]')
        lines += ["", ""]
    else:
        lines += [
            "def test_nobody_is_emailed(",
            "    client: Client, django_capture_on_commit_callbacks: Callable[..., Any]",
            ") -> None:",
            "    with django_capture_on_commit_callbacks(execute=True):",
            "        client.post(API, valid())",
            "    assert mail.outbox == []",
            "",
            "",
        ]
    lines += [
        "def test_visitors_cannot_set_the_staff_fields(client: Client) -> None:",
        f'    client.post(API, {{**valid(), "{STATUS}": "x", "{NOTES}": "set by a visitor"}})',
        f"    row = {model}.objects.get()",
        f'    assert (row.{STATUS}, row.{NOTES}) == ({initial}, "")',
        "",
        "",
        "def test_sending_is_rate_limited(client: Client, settings: Settings) -> None:",
        '    settings.KARNI_PUBLIC_CREATE_RATE = "2/hour"',
        "    codes = [client.post(API, valid()).status_code for _ in range(3)]",
        "    assert codes == [201, 201, 429]",
        "",
        "",
        "def test_only_the_role_reads_it(client: Client, client_as: Callable[..., Any]) -> None:",
        "    client.post(API, valid())",
        "    assert client.get(API).status_code in (401, 403)",
        "    assert client_as().get(API).status_code == 403",
        f"    staff = client_as({pystr(role)}).get(API)",
        '    assert staff.status_code == 200 and staff.json()["count"] == 1',
        f'    assert staff.json()["results"][0]["{NOTES}"] == ""',
        "",
        "",
        "def test_the_role_works_the_inbox_through_the_api() -> None:",
        f"    assert_crud({viewset}, {pystr(role)})",
    ]
    text = "\n".join(lines) + "\n"
    imports = [
        Import("collections.abc", "Callable"),
        Import("pathlib", "Path"),
        Import("typing", "Any"),
        Import("pytest"),
        Import("django.core", "mail"),
        Import("django.test", "Client"),
        Import("django.urls", "reverse"),
        Import("karni.testing", "assert_crud"),
        Import("pytest_django", "Settings"),
        Import(f"{app.module}.models", model),
        Import(f"{app.module}.viewsets", viewset),
    ]
    if any(spec.kind == "file" for spec in sample):
        imports.append(Import("karni.testing.api", "file_upload"))
    if any(spec.kind == "image" for spec in sample):
        imports.append(Import("karni.testing.api", "image_upload"))
    if any(spec.is_relation for spec in sample):
        imports.append(Import("karni.testing.factories", "create"))
    head = "pytestmark = pytest.mark.django_db\n"
    text = text.replace("\nAPI = ", f"\n{head}\nAPI = ", 1)
    return ensure_imports(ws, "tests/test.py", text, imports)


# planning


def plan(
    ws: Workspace,
    app: App,
    raw_name: str,
    tokens: list[str],
    *,
    notify: str | None,
    states: str | None,
    role: str,
) -> str:
    """Plan every file of the form ``raw_name``. Returns its name."""
    name = form_name(raw_name)
    model = pascal(name)
    specs = form_fields(tokens)
    setting = setting_name(notify)
    spec = states_spec(states)
    _states(STATUS, spec)  # the same check the model's field makes (C370)
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$", role):
        raise CliError(f"--role {role!r}: name a role (a group), e.g. staff.", code="C106")
    lists = list_targets(tokens)
    plan_lists(ws, app, lists, {s.name: s.kind for s in specs})
    plan_model(ws, app, model, name, specs, spec, role)
    search = searched(specs) if all(s.name != SEARCH for s in specs) else []
    access = "public-create" if role == viewset_gen.PUBLIC_READ_WRITER else f"public-create:{role}"
    viewset_gen.plan(ws, app, model, access=access, search=search)
    if setting:
        stem = email_templates(ws, app, name, specs, setting)
        function = plan_listener(ws, app, model, name, specs, setting, stem)
        plan_setting(ws, name, setting)
        ws.note(
            f"notify: {app.module}.listeners.{function} emails each new {model} to settings."
            f"{setting} (queued, after commit), from {app.label}/templates/{stem}_*.txt"
        )
    else:
        ws.note(f"notify: none (add --notify SETTING to email each new {model})")
    tests = app.file("tests")
    if not ws.exists(tests / "__init__.py"):
        ws.create(tests / "__init__.py", "")
    ws.create(
        tests / f"test_{name}_form.py",
        render_tests(
            ws,
            app,
            model,
            f"{model}ViewSet",
            name,
            specs,
            setting=setting,
            role=role,
        ),
    )
    if ws.is_dir("frontend"):
        model_gen.plan_chain(ws, app, model, ["page"], access=None, search=[])
    site_gen.wire_site_module(ws)
    site_gen.wire_site_urls(ws)
    if role != viewset_gen.PUBLIC_READ_WRITER:
        ws.note(
            f"role: declare {role!r} in KARNI_ROLES (config/settings.py): field_roles and the "
            "viewset name it, and karni check refuses a role nobody declared (E212)."
        )
    ws.note(
        f'tag: {{% load karni_site %}} then {{% karni_form "{name}" %}} in a site template '
        f"(karni make form {name} --tag prints it again)"
    )
    design_notes(ws, name, {spec.name: spec.kind for spec in specs})
    return name


def command(
    name: str = typer.Argument(
        ..., help="The form's name, snake_case: contact, booking_request, newsletter."
    ),
    fields: list[str] | None = typer.Argument(
        None,
        help=(
            "The fields a visitor fills, as name:type[:arg][?] (karni make model's DSL): str "
            "text email url phone int float decimal bool date datetime choice:a|b country file "
            "image fk:Model m2m:Model, and list:Model (a choice from a list staff manage: the model, "
            "its public-read viewset and the design's options as content/lists.json are written). "
            "A trailing ? makes a field optional."
        ),
        show_default=False,
    ),
    notify: str | None = typer.Option(
        None,
        "--notify",
        help=(
            "A Django setting (e.g. ENQUIRY_RECIPIENTS) holding the addresses each new "
            "submission is emailed to, by a queued listener. Without it nothing is sent."
        ),
    ),
    states: str | None = typer.Option(
        None,
        "--states",
        help=(
            f"The inbox lifecycle of the status field (default {DEFAULT_STATES}): "
            "a,b,c moves in order, and a>b|a>c declares each move. The first state is where a "
            "submission starts."
        ),
    ),
    role: str = typer.Option(
        viewset_gen.PUBLIC_READ_WRITER,
        "--role",
        help="The role that reads, answers and deletes submissions (default staff).",
    ),
    migrate: bool = typer.Option(
        False, "--migrate", help="Run `karni make migration` for the app afterwards."
    ),
    tag: bool = typer.Option(
        False,
        "--tag",
        help=(
            "Write nothing: print the {% karni_form %} tag of a form made already, with the "
            "arguments that keep the imported design's <form>. Its fields are read from the "
            "model unless FIELDS are given."
        ),
    ),
    app: str | None = APP_OPTION,
    force: bool = FORCE_OPTION,
    dry_run: bool = DRY_RUN_OPTION,
) -> None:
    """Add a public form NAME with FIELDS: it works with and without JavaScript, safely.

    Writes the model (the visitor's fields, a status lifecycle and staff-only
    notes, hidden from visitors through field_roles, an admin inbox), a
    BaseViewSet with create=Public() (Karni's rate limit and honeypot apply
    by themselves), the tests, the staff app's pages when there is a
    frontend, and with --notify a queued email to the addresses in that
    setting. It wires karni-site and its form view. Put
    {% karni_form "NAME" %} in a site template: the output names the
    imported design's <form> it replaces, with the arguments that keep its
    markup.

    A choice staff manage in the admin: area:list:VolunteerArea writes that list model
    (name, slug, position), a ForeignKey to it, and the imported design's own <option>
    texts as content/lists.json, which karni load puts in the list.

    Example: karni make form contact name:str email:email subject:str
    message:text --notify ENQUIRY_RECIPIENTS
    """
    ws = project_workspace(force)
    target = resolve_app(ws, app)
    if tag:
        print_tag(ws, target, name, fields or [])
        return
    try:
        form = plan(ws, target, name, fields or [], notify=notify, states=states, role=role)
    except CliError as exc:
        if exc.code != "C101":
            raise
        raise CliError(
            f"{exc.message} To print the form's tag again without writing anything: "
            f"karni make form {form_name(name)} --tag",
            code="C101",
        ) from exc
    if not migrate:
        ws.note(f"next: karni make migration --app {target.label}, then karni test")
    ws.commit(dry_run=dry_run)
    if dry_run:
        return
    record_guidance(ws.root, site_gen.SITE_MODULE)
    if migrate:
        code = migration_gen.run(ws.root, target.label)
        if code != 0:
            raise typer.Exit(code)
    typer.echo(
        f'done: {{% karni_form "{form}" %}} is ready for a page. '
        f"karni make form {form} --tag prints the tag again."
    )
