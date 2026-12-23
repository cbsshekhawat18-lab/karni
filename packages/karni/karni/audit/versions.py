"""Experimental. A row as it was after one change-history entry, and putting it back.

Every :class:`~karni.audit.models.ChangeLog` entry of a row is a version: the
row as it was right after that change. :func:`values_after` rebuilds it from
the row as stored now, undoing every later entry (each entry keeps the old
and new value of every field it changed). :func:`restore` writes those values
back with one ordinary ``save()``, so everything a save runs runs here too:
the change history records the restore as a new entry, ``pre_write``
receivers can refuse it (a block kept for a role, ``SITE060``) or hold it for
approval (karni-approvals raises ``KarniWriteDeferred``, and nothing is
written yet).

Only what the history holds comes back: the audited fields
(``Karni.audit``). A field the history redacted (``Karni.sensitive`` or
``KARNI_AUDIT_REDACT``) cannot come back and is left as it is.

Override / escape hatch: pass ``fields=`` to restore some fields only, or call
:func:`values_after` and write the values your own way.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import models

from karni.audit import REDACTED
from karni.audit.capture import audited_fields, stored_snapshot
from karni.audit.models import ChangeLog

__all__ = ["changes_to_restore", "restore", "values_after"]


def values_after(obj: models.Model, entry: ChangeLog) -> dict[str, Any]:
    """The audited values of *obj* right after *entry*, JSON-shaped as the history keeps them.

    A field the history redacted is left out.
    """
    names = audited_fields(type(obj)) or ()
    values = dict(stored_snapshot(obj, tuple(names)) or {})
    later = (
        ChangeLog.objects.for_object(obj)
        .filter(
            models.Q(timestamp__gt=entry.timestamp)
            | models.Q(timestamp=entry.timestamp, id__gt=entry.id)
        )
        .order_by("-timestamp", "-id")
    )
    redacted: set[str] = set()
    for newer in later:
        for name, change in (newer.diff or {}).items():
            if name not in values or not isinstance(change, list) or len(change) != 2:
                continue
            if change[0] == REDACTED:
                redacted.add(name)
            values[name] = change[0]
    for name, change in (entry.diff or {}).items():
        if isinstance(change, list) and len(change) == 2 and change[1] == REDACTED:
            redacted.add(name)
    return {name: value for name, value in values.items() if name not in redacted}


def _python(field: models.Field[Any, Any], value: Any) -> Any:
    """The history's JSON value of *field* as the model takes it."""
    if value is None:
        return None
    if isinstance(field, models.DurationField) and isinstance(value, int | float):
        return dt.timedelta(seconds=value)
    if field.is_relation:
        target = field.target_field  # type: ignore[attr-defined]
        return target.to_python(value)
    if isinstance(field, models.FileField):
        return value
    return field.to_python(value)


def changes_to_restore(
    obj: models.Model, entry: ChangeLog, fields: list[str] | None = None
) -> dict[str, tuple[Any, Any]]:
    """``{field: (now, then)}`` for every field :func:`restore` would change, as Python values."""
    model = type(obj)
    then = values_after(obj, entry)
    found: dict[str, tuple[Any, Any]] = {}
    for name, value in then.items():
        if fields is not None and name not in fields:
            continue
        field = model._meta.get_field(name)
        old = _python(field, value)
        current = getattr(obj, field.attname)  # type: ignore[union-attr]
        if isinstance(field, models.FileField):
            current = current.name or "" if current else ""
            old = old or ""
        if current != old:
            found[name] = (current, old)
    return found


def restore(obj: models.Model, entry: ChangeLog, fields: list[str] | None = None) -> list[str]:
    """Put *obj* back as it was after *entry* and save it. Returns the fields that changed.

    One ``save(update_fields=...)``: a ``pre_write`` receiver may refuse or defer it
    (the exception goes up, and nothing is written).
    """
    changes = changes_to_restore(obj, entry, fields)
    if not changes:
        return []
    model = type(obj)
    for name, (_now, then) in changes.items():
        field = model._meta.get_field(name)
        setattr(obj, field.attname, then)  # type: ignore[union-attr]
    update = list(changes)
    if any(f.name == "updated_at" for f in model._meta.concrete_fields):
        update.append("updated_at")
    obj.save(update_fields=update)
    return list(changes)
