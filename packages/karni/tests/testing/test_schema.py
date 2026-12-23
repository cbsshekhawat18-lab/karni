"""karni.testing.schema: the OpenAPI snapshot and the response-contract validator."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from karni.testing import assert_schema_snapshot
from karni.testing import schema as schema_mod
from karni.testing.schema import (
    SNAPSHOT_ENV,
    find_operation,
    generate_schema,
    normalise_schema,
    render_changes,
    schema_changes,
    validate,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _no_ci(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv(SNAPSHOT_ENV, raising=False)
    monkeypatch.setattr(schema_mod, "UPDATE_SNAPSHOTS", False)


def test_a_missing_snapshot_is_written_locally_and_then_holds(tmp_path: Path) -> None:
    target = tmp_path / "openapi.snapshot.json"
    with pytest.warns(UserWarning, match="commit it"):
        assert_schema_snapshot(target)
    assert json.loads(target.read_text()) == normalise_schema(generate_schema())
    assert_schema_snapshot(target)  # unchanged API: passes silently


def test_ci_never_writes_a_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CI", "true")
    with pytest.raises(AssertionError, match="CI never writes snapshots"):
        assert_schema_snapshot(tmp_path / "missing.json")
    assert not (tmp_path / "missing.json").exists()


def test_an_api_break_fails_with_the_changes_listed(tmp_path: Path) -> None:
    target = tmp_path / "openapi.snapshot.json"
    committed = generate_schema()
    path = next(p for p in committed["paths"] if p.endswith("{id}/"))
    committed["paths"][path]["get"]["summary"] = "old summary"
    committed["paths"]["/api/gone/"] = {"get": {}}
    component = committed["components"]["schemas"]["TestappEvent"]
    component["properties"]["capacity"]["type"] = "string"
    del component["properties"]["title"]
    target.write_text(json.dumps(committed))
    with pytest.raises(AssertionError) as caught:
        assert_schema_snapshot(target, hint="extra hint")
    message = str(caught.value)
    assert "differs from" in message and "breaking" in message
    assert '- removed  paths["/api/gone/"]' in message
    assert "~ changed  components.schemas.TestappEvent.properties.capacity.type" in message
    assert "+ added    components.schemas.TestappEvent.properties.title" in message
    assert f"{SNAPSHOT_ENV}=1 karni test" in message and "\nextra hint\nSee " in message
    assert "pytest --karni-update-snapshots" in message  # how to accept it, in the message itself
    lines = message.splitlines()
    first_added = next(i for i, line in enumerate(lines) if "+ added" in line)
    first_removed = next(i for i, line in enumerate(lines) if "- removed" in line)
    assert first_removed < first_added  # breaking changes first


def test_update_rewrites_the_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "openapi.snapshot.json"
    target.write_text("{}")
    assert_schema_snapshot(target, update=True)
    assert json.loads(target.read_text()) == normalise_schema(generate_schema())
    target.write_text("{}")
    monkeypatch.setenv(SNAPSHOT_ENV, "1")
    assert_schema_snapshot(target)
    assert json.loads(target.read_text()) != {}


def test_changes_are_sorted_breaking_first() -> None:
    changes = schema_changes({"a": 1, "b": [1, 2], "c": {}}, {"a": 2, "b": [2, 3], "d": 1})
    assert [c.kind for c in changes] == ["changed", "removed", "removed", "added", "added"]
    assert render_changes(changes).startswith("3 breaking, 2 additive")


def test_a_parameter_is_compared_by_location_and_name_not_by_place() -> None:
    def operation(*names: str, required: str = "") -> dict[str, object]:
        parameters = [
            {"in": "query", "name": name, "schema": {"type": "string"}}
            | ({"required": True} if name == required else {})
            for name in names
        ]
        return {"paths": {"/api/rows/": {"get": {"parameters": parameters}}}}

    old = operation("amount", "status")
    added = schema_changes(old, operation("amount", "interval", "status"))
    assert [(c.kind, c.path[-1]) for c in added] == [("added", "query:interval")]
    assert render_changes(added).startswith("0 breaking, 1 additive")
    assert 'parameters["query:interval"]' in render_changes(added)
    removed = schema_changes(old, operation("status"))
    assert [(c.kind, c.path[-1]) for c in removed] == [("removed", "query:amount")]
    required = schema_changes(old, operation("amount", "code", "status", required="code"))
    assert [(c.kind, c.breaking) for c in required] == [("changed", True)]
    retyped = operation("amount", "status")
    retyped["paths"]["/api/rows/"]["get"]["parameters"][0]["schema"]["type"] = "integer"  # type: ignore[index]
    changed = schema_changes(old, retyped)
    assert [c.path[-3:] for c in changed] == [("query:amount", "schema", "type")]


DOCUMENT = {
    "components": {
        "schemas": {
            "Status": {"enum": ["draft", "live"], "type": "string"},
            "NullEnum": {"enum": [None]},
            "Row": {
                "type": "object",
                "required": ["id", "status"],
                "properties": {
                    "id": {"type": "integer"},
                    "status": {"oneOf": [{"$ref": "#/components/schemas/Status"},
                                         {"$ref": "#/components/schemas/NullEnum"}]},
                    "note": {"type": "string", "nullable": True},
                    "meta": {},
                },
            },
        }
    }
}  # fmt: skip
ROW = {"$ref": "#/components/schemas/Row"}


@pytest.mark.parametrize(
    ("instance", "problem"),
    [
        ({"id": 1, "status": "live", "note": None, "meta": {"x": [1]}}, None),
        ({"id": 1, "status": None}, None),
        ({"id": True, "status": "live"}, "$.id: expected integer, got bool"),
        ({"id": 1, "status": "gone"}, "$.status: matches none of the oneOf options"),
        ({"status": "live"}, "$.id: required by the schema but missing"),
        ({"id": 1, "status": "live", "extra": 1}, "$.extra: not declared in the schema"),
        ({"id": 1, "status": "live", "note": 3}, "$.note: expected string, got int"),
    ],
)
def test_validate(instance: dict[str, object], problem: str | None) -> None:
    errors = validate(instance, ROW, DOCUMENT)
    assert (errors == []) if problem is None else any(problem in e for e in errors), errors


def test_find_operation_matches_path_templates() -> None:
    document = {"paths": {"/api/events/{id}/": {"get": {"operationId": "x"}}}}
    assert find_operation(document, "/api/events/5/", "GET") == {"operationId": "x"}
    assert find_operation(document, "/api/events/5/", "DELETE") is None
    assert find_operation(document, "/api/events/", "GET") is None


def test_normalise_drops_backend_integer_bounds_only() -> None:
    from karni.testing.schema import normalise_schema

    schema = {
        "properties": {
            "capacity": {"type": "integer", "minimum": -2147483648, "maximum": 2147483647},
            "big": {"type": "integer", "format": "int64", "maximum": 9223372036854775807},
            "small": {"type": "integer", "minimum": 0, "maximum": 32767},
            "rating": {"type": "integer", "minimum": 1, "maximum": 5},
        }
    }
    normalised = normalise_schema(schema)
    assert normalised["properties"]["capacity"] == {"type": "integer"}
    assert normalised["properties"]["big"] == {"type": "integer"}
    assert normalised["properties"]["small"] == {"type": "integer", "minimum": 0, "maximum": 32767}
    assert normalised["properties"]["rating"] == {"type": "integer", "minimum": 1, "maximum": 5}


def test_a_snapshot_leaves_out_display_hints() -> None:
    from karni.testing.schema import normalise_schema

    schema = {"properties": {"price": {"type": "string", "x-karni-money": {"currency": "EUR"}}}}
    assert normalise_schema(schema) == {"properties": {"price": {"type": "string"}}}


def _add_labels(schema: object) -> int:
    """Put an ``x-karni-label`` on every list operation, as a 0.8.0 snapshot holds them."""
    added = 0
    for item in schema.get("paths", {}).values() if isinstance(schema, dict) else ():
        get = item.get("get")
        if isinstance(get, dict):
            get["x-karni-label"] = "Rows"
            added += 1
    return added


def test_a_snapshot_with_or_without_the_menu_labels_still_matches(tmp_path: Path) -> None:
    # Upgrading must not fail a project's snapshot over a display hint: one written by
    # 0.7.0 (no labels) and one written with labels both match the served schema.
    served = generate_schema()
    assert "x-karni-label" in json.dumps(served)  # the served document has them
    old = json.loads(json.dumps(served))
    for item in old.get("paths", {}).values():
        for operation in item.values():
            if isinstance(operation, dict):
                operation.pop("x-karni-label", None)
    before = tmp_path / "before.json"
    before.write_text(json.dumps(old))
    assert_schema_snapshot(before)
    with_labels = json.loads(before.read_text())
    assert _add_labels(with_labels) > 0
    after = tmp_path / "after.json"
    after.write_text(json.dumps(with_labels))
    assert_schema_snapshot(after)
    assert "x-karni-label" not in json.dumps(normalise_schema(generate_schema()))
