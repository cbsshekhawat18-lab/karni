"""Inline event handlers move into the site's script file (C151), or stop the import (C152)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from karni_cli.design import script
from karni_cli.design.handlers import Handlers, design_globals
from karni_cli.main import app

from .conftest import TEMPLATE
from .test_make import fails

SINGLE = Path(__file__).parent / "fixtures" / "single"


def _moves(*declared: str) -> Handlers:
    return Handlers(design_globals(declared))


def test_free_names_skip_properties_keys_and_own_declarations() -> None:
    tokens = script.tokenize(
        "var n = document.getElementById('x'); n.value = {a: total}; [1].forEach(function (y) "
        "{ go(y, event, this) }); (z) => z + w"
    )
    assert script.free_names(tokens) == ["document", "total", "go", "event", "this", "w"]
    assert script.declared_names("function go(){} var total=1; window.later = 2; 'var no'") == {
        "go",
        "total",
        "later",
    }


def test_a_handler_moves_when_every_name_is_the_pages_or_the_browsers() -> None:
    moves = _moves("function setAmount(a){} function send(f){}")
    assert (
        moves.attribute(
            "p.html:3", "p@1", "button", "onclick", "setAmount(25)", "setAmount(25)", '"'
        )
        == 'data-on-click="setAmount(25)"'
    )
    code = "document.getElementById('team').scrollIntoView();return false;"
    assert moves.attribute("p.html:4", "p@2", "a", "onclick", code, code, "'") == (
        f"data-on-click='{code}'"
    )
    assert moves.attribute("p.html:5", "p@3", "form", "onsubmit", "return send(this)", "x", "")
    assert moves.attribute("p.html:6", "p@4", "body", "onload", "send(this)", "x", '"')
    # A name only an inline handler sees, and an image's error event, cannot move.
    assert moves.attribute("p.html:7", "p@5", "input", "oninput", "show(value)", "x", '"') is None
    assert moves.attribute("p.html:8", "p@6", "img", "onerror", "send(this)", "x", '"') is None
    assert [handler.where for handler in moves.moved] == [
        "p.html:3",
        "p.html:4",
        "p.html:5",
        "p.html:6",
    ]
    assert [handler.where for handler in moves.stuck] == ["p.html:7", "p.html:8"]
    assert "it reads show, value" in moves.stuck[0].problem
    assert "can run before a script file loads" in moves.stuck[1].problem
    # The same place rendered twice is one handler.
    moves.attribute("p.html:3", "p@1", "button", "onclick", "setAmount(25)", "setAmount(25)", '"')
    assert len(moves.found) == 6


def test_the_script_file_runs_each_handler_as_the_browser_did() -> None:
    moves = _moves("function setAmount(a){} function send(f){}")
    for key, (tag, name, code) in enumerate(
        [
            ("button", "onclick", "setAmount(25)"),
            ("button", "onclick", "setAmount(25)"),
            ("form", "onsubmit", "return send(this)"),
            ("body", "onload", "send(this) // ready"),
        ]
    ):
        moves.attribute(f"p.html:{key}", f"p@{key}", tag, name, code, code, '"')
    source = moves.source()
    assert source.count('"setAmount(25)": function (event)') == 1
    assert '"return send(this)": function (event) {\n      return send(this)\n    }' in source
    assert 'listen("click");\n  listen("submit");' in source
    assert 'window.addEventListener("load", function (event) {' in source
    assert "event.preventDefault();" in source
    node = shutil.which("node")
    if node is not None:  # the file is valid JavaScript
        checked = subprocess.run(
            [node, "--check", "-"], input=source, capture_output=True, text=True, check=False
        )
        assert checked.returncode == 0, checked.stderr


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    result = CliRunner().invoke(app, ["new", "Handler Check", "-o", str(tmp_path)])
    assert result.exit_code == 0, result.output
    root = tmp_path / "handler_check"
    monkeypatch.chdir(root)
    return root


def test_the_import_moves_a_single_file_designs_handlers(project: Path) -> None:
    result = CliRunner().invoke(
        app, ["import", "design", str(SINGLE / "lantern.html"), "--app", "website"]
    )
    assert result.exit_code == 0, result.output
    assert (
        "C151 inline event handlers: 2 moved into website/static/website/handlers.js"
        in result.output
    )
    assert "  - index.html:3 <button onclick> toggleMenu()" in result.output
    base = (project / "website" / "templates" / "website" / "base.html").read_text()
    assert 'data-on-click="toggleGiving()"' in base and "onclick" not in base
    handlers = (project / "website" / "static" / "website" / "handlers.js").read_text()
    assert '"toggleMenu()": function (event)' in handlers
    record = json.loads((project / ".karni" / "design.json").read_text())
    assert record["handlers"] == {
        "file": "static/website/handlers.js",
        "moved": 2,
        "kept": 0,
    }


def test_a_handler_that_cannot_move_stops_the_import(project: Path, tmp_path: Path) -> None:
    design = tmp_path / "design"
    design.mkdir()
    (design / "index.html").write_text(
        "<!DOCTYPE html><html><head><title>Field Club</title>"
        '<meta name="description" content="A club."></head><body>'
        '<input name="q" oninput="search(value)"><img src="a.png" onerror="hide(this)">'
        "</body></html>"
    )
    (design / "a.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    message = fails("import", "design", str(design), "--app", "website", match="C152")
    assert "index.html:1 <input oninput> search(value): it reads search, value" in message
    assert "<img onerror> hide(this): onerror of <img> can run before" in message
    assert not (project / "website" / "templates" / "website" / "home.html").exists()
    # --keep-handlers keeps them as written, under the hash, and says so.
    kept = CliRunner().invoke(
        app, ["import", "design", str(design), "--app", "website", "--keep-handlers"]
    )
    assert kept.exit_code == 0, kept.output
    assert "C152 inline event handlers kept as written (--keep-handlers)" in kept.output
    home = (project / "website" / "templates" / "website" / "home.html").read_text()
    assert 'oninput="{% csp_hash attribute %}search(value){% endcsp_hash %}"' in home
    assert not (project / "website" / "static" / "website" / "handlers.js").exists()
