"""Experimental. ``karni design models``: a content map's models, created or updated from it.

The content map (``content/design-map.json``) already says
which models a design needs: each model's ``fields`` in ``karni make model``
types, its ``key``, its ``order`` and its ``parent``. This module turns the
map into the models, through the generator ``karni make model`` uses
(:func:`karni_cli.generators.model.plan`), so nothing is retyped and the
models never drift from the map:

* **A new model** is written as ``karni make model`` would write it, with
  ``--order`` (the map's ``order``, else ``position`` when the model has
  one), ``--natural-key`` (a top-level model's ``key``) or ``--key`` (a
  child model's ``key``, with the unique parent and position of
  :func:`karni_cli.generators.model.position_parent`).
* **A model that exists** is updated statement by statement (a field, the
  ``Meta``, the ``class Karni``, ``__str__``): a missing one is added, one the
  map changed is rewritten, and one the map no longer has is removed only
  with ``allow_remove`` (a field's column and data go with it). Everything
  else in the class (methods, ``AdminMeta``, a field added by hand) is kept
  as it is.
* **The record.** ``.karni/design-models.json`` keeps a sha256 of every
  statement as it was last generated, the way ``karni build`` records the
  code it owns (``.karni/build.json``). A statement whose text no longer
  matches its record was changed by hand: it is reported and kept, never
  overwritten. A statement with no record (a model made before, by hand or
  by ``karni make model``) is adopted when it matches what the map
  generates, and kept and reported when it differs.
* **Decisions.** A field whose value still has an open ``decide`` in the map
  is left out and reported, and joins its model on the run after the
  decision is answered.

Running it twice changes nothing: the second run finds every statement as
the map generates it.

Override / escape hatch: :func:`plan_models` takes ``generate=``, the
function that plans one model (``karni make model``'s by default), and
:class:`Change` is plain data a caller can render another way. The record
is a JSON file in the project: delete a model's entry to make the command
treat its class as hand-written.
"""

from __future__ import annotations

import ast
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from karni_cli.generators import model as model_gen
from karni_cli.generators.core import App, Workspace
from karni_cli.generators.fields import parse_fields, relation_name
from karni_cli.generators.introspect import models_file
from karni_cli.generators.pysource import parse, replace_span, span, top_level
from karni_cli.project import CliError

__all__ = ["RECORD", "Change", "MapModel", "map_models", "plan_models"]

#: Where the sha256 of every generated statement is kept, relative to the project.
RECORD: Final = Path(".karni") / "design-models.json"
RECORD_VERSION: Final = 1

#: Statements that hold no data: removed without ``--allow-remove`` once the map drops them.
_OPTIONS: Final = frozenset({"Meta", "Karni"})

#: ``generate(ws, app, name, tokens, order=, key=, natural_key=)``: plans one model class.
Generate = Callable[..., str]


@dataclass(frozen=True)
class Change:
    """One line of the plan: what happens to one model or one of its statements."""

    model: str
    #: ``create``, ``add``, ``change``, ``remove``, ``hold`` (a removal waiting for
    #: ``--allow-remove``), ``keep`` (changed by hand) or ``skip`` (an open decision).
    action: str
    name: str = ""
    detail: str = ""

    @property
    def changes_code(self) -> bool:
        return self.action in ("create", "add", "change", "remove")

    def line(self) -> str:
        head = f"{self.model}: "
        if self.action == "create":
            return f"{head}create ({self.detail})"
        if self.action == "add":
            return f"{head}add {self.detail or self.name}"
        if self.action == "change":
            return f"{head}change {self.name}" + (f" to {self.detail}" if self.detail else "")
        if self.action == "remove":
            return f"{head}remove {self.name}"
        if self.action == "hold":
            return (
                f"{head}{self.name} is not in the map: kept. Pass --allow-remove to remove it "
                "(its column and data go too)."
            )
        if self.action == "keep":
            return f"{head}{self.name} {self.detail}: kept, not overwritten."
        return f"{head}{self.name} left out, its decision is open in the map."


@dataclass
class MapModel:
    """One model of the map, as ``karni make model`` options."""

    name: str
    tokens: dict[str, str]
    order: str | None
    key: str | None
    natural_key: str | None
    #: Fields left out: their value has an open decision.
    open: list[str] = field(default_factory=list)
    #: Field name -> the other map model its relation names.
    targets: dict[str, str] = field(default_factory=dict)


def map_models(spec: Mapping[str, Any], app: str) -> list[MapModel]:
    """The map's models with their ``karni make model`` tokens and options, in map order."""
    names = {str(m.get("name")) for m in spec.get("models", []) if isinstance(m, Mapping)}
    found: list[MapModel] = []
    for entry in spec.get("models", []):
        name = str(entry["name"])
        fields = {str(k): str(v) for k, v in dict(entry["fields"]).items()}
        undecided = {
            str(value_name)
            for source in entry.get("sources", []) or []
            for value_name, rule in (source.get("values") or {}).items()
            if isinstance(rule, Mapping) and rule.get("decide")
        }
        tokens = {
            field_name: f"{field_name}:{dsl}"
            for field_name, dsl in fields.items()
            if field_name not in undecided
        }
        targets: dict[str, str] = {}
        for field_name, token in tokens.items():
            (parsed,) = parse_fields([token])
            if parsed.is_relation:
                raw = relation_name(parsed)
                target = raw.split(".", 1)[1] if raw.startswith(f"{app}.") else raw
                if target in names and target != name:
                    targets[field_name] = target
        key = str(entry["key"]) if entry.get("key") else None
        order = entry.get("order") or ("position" if "position" in tokens else None)
        child = bool(entry.get("parent"))
        found.append(
            MapModel(
                name=name,
                tokens=tokens,
                order=str(order) if order else None,
                key=key if child else None,
                natural_key=key if not child and key in tokens else None,
                open=sorted(undecided & set(fields)),
                targets=targets,
            )
        )
    return found


def _passes(models: list[MapModel]) -> list[tuple[MapModel, list[str], bool]]:
    """Each model with the fields to plan and whether some are held back, targets first.

    Two models that name each other (a cycle) cannot both come first: the
    first is planned without the relation to the later one (``True``), and
    planned again with every field once the later one exists.
    """
    done: set[str] = set()
    planned: list[tuple[MapModel, list[str], bool]] = []
    later: list[MapModel] = []
    waiting = list(models)
    while waiting:
        ready = next(
            (m for m in waiting if set(m.targets.values()) <= done | {m.name}),
            None,
        )
        if ready is None:
            ready = waiting[0]
            missing = {f for f, target in ready.targets.items() if target not in done}
            partial = [t for f, t in ready.tokens.items() if f not in missing]
            planned.append((ready, partial, True))
            later.append(ready)
        else:
            planned.append((ready, list(ready.tokens.values()), False))
        done.add(ready.name)
        waiting.remove(ready)
    planned.extend((m, list(m.tokens.values()), False) for m in later)
    return planned


# --- the record ------------------------------------------------------------------------


def _normal(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.strip("\n").splitlines())


def digest(text: str) -> str:
    """The sha256 the record keeps for a statement (trailing spaces and blank lines aside)."""
    return hashlib.sha256(_normal(text).encode("utf-8")).hexdigest()[:16]


def read_record(ws: Workspace) -> dict[str, dict[str, str]]:
    text = ws.read(RECORD)
    if not text:
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CliError(
            f"{RECORD.as_posix()}: not valid JSON ({exc.msg}). Delete the file to treat every "
            "model as hand-written, then run again.",
            code="C121",
        ) from None
    models = data.get("models") if isinstance(data, Mapping) else None
    if not isinstance(models, Mapping):
        return {}
    return {str(k): {str(n): str(h) for n, h in dict(v).items()} for k, v in models.items()}


def write_record(ws: Workspace, record: Mapping[str, Mapping[str, str]]) -> None:
    data = {
        "version": RECORD_VERSION,
        "models": {label: dict(sorted(record[label].items())) for label in sorted(record)},
    }
    text = json.dumps(data, indent=2) + "\n"
    if ws.read(RECORD) != text:
        ws.write(RECORD, text)


# --- statements --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Statement:
    name: str
    first: int
    last: int
    text: str
    node: ast.stmt

    @property
    def is_field(self) -> bool:
        return isinstance(self.node, ast.Assign | ast.AnnAssign)


def _name_of(node: ast.stmt) -> str | None:
    if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
        return node.name
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        target = node.targets[0]
        return target.id if isinstance(target, ast.Name) else None
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    return None


def _statements(lines: list[str], cls: ast.ClassDef) -> dict[str, _Statement]:
    found: dict[str, _Statement] = {}
    for node in cls.body:
        name = _name_of(node)
        if name is None:
            continue
        first, last = span(lines, node)
        found[name] = _Statement(name, first, last, "\n".join(lines[first - 1 : last]), node)
    return found


def _class(ws: Workspace, rel: str, text: str, name: str) -> ast.ClassDef | None:
    node = top_level(parse(ws, rel, text), name)
    if node is not None and not isinstance(node, ast.ClassDef):
        raise CliError(
            f"{rel}: {name} is not a class there, so the map's model {name} cannot be written. "
            "Rename one of them.",
            code="C110",
        )
    return node


@dataclass
class _Merge:
    """Edits to one class's lines: replacements, deletions and insertions after a line."""

    edits: list[tuple[int, int, int, list[str]]] = field(default_factory=list)

    def replace(self, first: int, last: int, text: str) -> None:
        self.edits.append((last, 0, first, text.splitlines()))

    def delete(self, first: int, last: int) -> None:
        self.edits.append((last, 0, first, []))

    def insert_after(self, line: int, text: str) -> None:
        for index, (last, insert, first, new) in enumerate(self.edits):
            if insert and last == line:  # several at one place keep their order
                self.edits[index] = (last, insert, first, [*new, *text.splitlines()])
                return
        self.edits.append((line, 1, line + 1, text.splitlines()))

    def apply(self, lines: list[str]) -> list[str]:
        out = list(lines)
        # Bottom up, an insertion after a line before the edit that ends on it.
        for last, insert, first, new in sorted(
            self.edits, key=lambda e: (e[0], e[1]), reverse=True
        ):
            if insert:
                out[last:last] = new
            else:
                out[first - 1 : last] = new
        return out


def _tidy(block: list[str]) -> list[str]:
    """One blank line at most between the statements of a class, none at its end."""
    out: list[str] = []
    for line in block:
        if not line.strip() and out and not out[-1].strip():
            continue
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return out


def _merge(
    label: str,
    before: list[str],
    current: ast.ClassDef,
    generated: dict[str, _Statement],
    recorded: Mapping[str, str],
    *,
    tokens: Mapping[str, str],
    allow_remove: bool,
) -> tuple[list[str], list[Change], dict[str, str]]:
    """The current class merged with the generated one: its lines, the changes, the record."""
    first, last = span(before, current)
    have = _statements(before, current)
    merge = _Merge()
    changes: list[Change] = []
    kept: dict[str, str] = {}
    fields = [s for s in have.values() if s.is_field]
    head = current.body[0]
    is_doc = isinstance(head, ast.Expr) and isinstance(head.value, ast.Constant)
    top = (head.end_lineno or head.lineno) if is_doc else head.lineno - 1
    after_fields = max((s.last for s in fields), default=top)
    before_fields = min((s.first for s in fields), default=after_fields + 1) - 1
    for name, made in generated.items():
        now = have.get(name)
        if now is not None and _normal(now.text) == _normal(made.text):
            kept[name] = digest(made.text)
        elif now is not None and recorded.get(name) == digest(now.text):
            merge.replace(now.first, now.last, made.text)
            detail = tokens.get(name, "").partition(":")[2] if made.is_field else ""
            changes.append(Change(label, "change", name, detail))
            kept[name] = digest(made.text)
        elif now is not None:
            changes.append(Change(label, "keep", name, "changed by hand"))
            if name in recorded:
                kept[name] = recorded[name]
        elif name in recorded:
            changes.append(Change(label, "keep", name, "removed by hand"))
            kept[name] = recorded[name]
        else:
            if made.is_field:
                merge.insert_after(after_fields, made.text)
            elif isinstance(made.node, ast.ClassDef) and name not in _OPTIONS:
                merge.insert_after(before_fields, made.text + "\n")  # a field's choices
            else:
                merge.insert_after(last, "\n" + made.text)
            changes.append(Change(label, "add", name, tokens.get(name, "")))
            kept[name] = digest(made.text)
    for name, now in have.items():
        if name in generated or recorded.get(name) != digest(now.text):
            continue  # generated and handled above, or written by hand
        if now.is_field and not allow_remove:
            changes.append(Change(label, "hold", name))
            kept[name] = recorded[name]
        else:
            merge.delete(now.first, now.last)
            changes.append(Change(label, "remove", name))
    block = merge.apply(before)[first - 1 : last + sum(_growth(e) for e in merge.edits)]
    return _tidy(block), changes, kept


def _growth(edit: tuple[int, int, int, list[str]]) -> int:
    last, insert, first, new = edit
    return len(new) if insert else len(new) - (last - first + 1)


# --- the plan -----------------------------------------------------------------------------


def plan_models(
    ws: Workspace,
    app: App,
    spec: Mapping[str, Any],
    *,
    allow_remove: bool = False,
    generate: Generate | None = None,
) -> list[Change]:
    """Plan the map's models into ``ws`` (and the record); returns one :class:`Change` each.

    ``ws`` must be a ``force`` workspace: the generator replaces a class that
    exists, and this merges the class back statement by statement. Nothing
    is written until ``ws.commit``.
    """
    generate = generate or model_gen.plan
    record = read_record(ws)
    models = map_models(spec, app.label)
    changes: list[Change] = []
    created: set[str] = set()
    for model in models:
        label = f"{app.label}.{model.name}"
        changes.extend(Change(label, "skip", name) for name in model.open)
    for model, tokens, partial in _passes(models):
        label = f"{app.label}.{model.name}"
        path = models_file(ws, app)
        rel = ws.rel(path)
        before = ws.read(path) or ""
        current = _class(ws, rel, before, model.name)
        if partial and current is not None:
            continue  # it exists: merged once, with every field, on the second pass
        generate(
            ws,
            app,
            model.name,
            tokens,
            order=model.order,
            key=model.key,
            natural_key=model.natural_key,
        )
        after = ws.read(path) or ""
        made_class = _class(ws, rel, after, model.name)
        if made_class is None:  # pragma: no cover - the generator always writes the class
            raise CliError(f"{rel}: {model.name} was not written.", code="C199")
        after_lines = after.splitlines()
        generated = _statements(after_lines, made_class)
        if current is None or label in created:
            if current is None:
                created.add(label)
                changes.append(Change(label, "create", detail=", ".join(model.tokens)))
            record[label] = {name: digest(s.text) for name, s in generated.items()}
            continue
        lines, found, kept = _merge(
            label,
            before.splitlines(),
            current,
            generated,
            record.get(label, {}),
            tokens=model.tokens,
            allow_remove=allow_remove,
        )
        made_first, made_last = span(after_lines, made_class)
        ws.write(path, replace_span(after, made_first, made_last, "\n".join(lines)))
        record[label] = kept
        changes.extend(found)
    write_record(ws, record)
    return changes
