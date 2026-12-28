"""``karni explain ui [Name]``: @karni/ui's components and hooks from its manifest."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from karni_cli.main import app
from karni_cli.project import CliError
from karni_cli.uiref import MANIFEST

DATA = {
    "components": ["Badge", "ResourceTable"],
    "hooks": ["useToast"],
    "roles": {},
    "props": {
        "Badge": {
            "props": [
                {"name": "label", "type": "string", "required": True},
                {"name": "tone", "type": '"info" | "warn"', "required": False, "default": '"info"'},
            ],
            "inherited": 260,
            "from": ["AriaAttributes", "HTMLAttributes"],
        },
        "ResourceTable": {
            "props": [{"name": "resource", "type": "string", "required": True}],
            "inherited": 0,
            "from": [],
        },
    },
    "signatures": {
        "useToast": {
            "signature": "(): UseToastResult",
            "returns": [
                "toast: (options: ToastOptions) => ToastHandle",
                "dismiss: (id?: string) => void",
            ],
        }
    },
}


@pytest.fixture
def frontend(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "frontend" / MANIFEST
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(DATA), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return path


def _out(*argv: str) -> str:
    result = CliRunner().invoke(app, ["explain", "ui", *argv])
    assert result.exit_code == 0, result.output
    return result.output


def test_a_component_is_one_line_per_prop(frontend: Path) -> None:
    assert _out("badge") == (
        "Badge props (2, ? optional, = default):\n"
        "  label: string\n"
        '  tone?: "info" | "warn" = "info"\n'
        "  ...and 260 inherited (AriaAttributes, HTMLAttributes)\n"
    )


def test_a_hook_is_its_signature_and_result(frontend: Path) -> None:
    assert _out("useToast") == (
        "useToast(): UseToastResult\n"
        "Returns:\n"
        "  toast: (options: ToastOptions) => ToastHandle\n"
        "  dismiss: (id?: string) => void\n"
    )


def test_the_index_and_json(frontend: Path) -> None:
    index = _out()
    assert index.startswith("@karni/ui components: Badge ResourceTable\nHooks: useToast\n")
    data = json.loads(_out("ResourceTable", "--json"))
    assert data["name"] == "ResourceTable" and data["props"][0]["name"] == "resource"


def test_unknown_names_and_missing_manifests_are_coded(
    frontend: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unknown = CliRunner().invoke(app, ["explain", "ui", "Nope"])
    assert isinstance(unknown.exception, CliError) and unknown.exception.code == "C376"
    frontend.write_text(json.dumps({"components": ["Badge"], "hooks": []}), encoding="utf-8")
    old = CliRunner().invoke(app, ["explain", "ui"])
    assert isinstance(old.exception, CliError) and old.exception.code == "C377"
    assert "lists no props" in str(old.exception)
    monkeypatch.chdir(tmp_path / "frontend")
    (tmp_path / "frontend" / "node_modules").rename(tmp_path / "gone")
    none = CliRunner().invoke(app, ["explain", "ui", "Badge"])
    assert isinstance(none.exception, CliError) and none.exception.code == "C377"


def test_only_ui_takes_a_second_name(frontend: Path) -> None:
    result = CliRunner().invoke(app, ["explain", "E104", "extra"])
    assert isinstance(result.exception, CliError) and result.exception.code == "C204"
