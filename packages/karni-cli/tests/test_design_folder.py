"""The design folder a project keeps: ``karni import design`` and ``karni new --design`` copy
the design into ``<project>/design/`` and record ``design``, so a re-import runs from the copy
after the folder it came from is gone. ``--no-copy-design`` records an absolute path."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from karni_cli.design import folder
from karni_cli.main import app

from .conftest import TEMPLATE
from .test_make import ok

DESIGNS = Path(__file__).parent / "fixtures" / "designs"


def _record(project: Path) -> dict[str, object]:
    return json.loads((project / ".karni" / "design.json").read_text())


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    result = CliRunner().invoke(app, ["new", "Folder Check", "-o", str(tmp_path / "work")])
    assert result.exit_code == 0, result.output
    root = tmp_path / "work" / "folder_check"
    monkeypatch.chdir(root)
    return root


def _bakery_elsewhere(tmp_path: Path) -> Path:
    """The bakery design in a folder outside the project, with what a designer's folder
    also holds: a git folder, node_modules, an editor's file and a large video."""
    source = tmp_path / "elsewhere" / "deep" / "bakery"
    shutil.copytree(DESIGNS / "bakery", source)
    (source / ".git").mkdir()
    (source / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (source / "node_modules" / "tool").mkdir(parents=True)
    (source / "node_modules" / "tool" / "index.js").write_text("// a tool\n")
    (source / ".DS_Store").write_bytes(b"\0")
    (source / "video.mp4").write_bytes(b"\0" * 40 * 1024)
    return source


def test_copy_design_leaves_out_tools_history_and_large_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(folder, "MAX_FILE_BYTES", 32 * 1024)
    source = _bakery_elsewhere(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    copied = folder.copy_design(source, project)
    target = project / "design"
    assert copied.folder == target.resolve() and (target / "index.html").is_file()
    assert not (target / ".git").exists() and not (target / "node_modules").exists()
    assert not (target / ".DS_Store").exists() and not (target / "video.mp4").exists()
    lines = copied.lines()
    assert lines[0].startswith("copied the design to design/: ")
    assert lines[1] == "  not copied: .git, node_modules; 1 file(s) over 32 KB (video.mp4)."
    # Again: nothing changed, nothing written. A file the new version lacks is named, kept.
    (target / "old.html").write_text("<p>old</p>")
    again = folder.copy_design(source, project)
    assert again.copied == 0 and again.unchanged == copied.copied
    assert again.stale == ["old.html"] and (target / "old.html").is_file()
    # The project's own design/ folder: nothing to copy.
    assert folder.copy_design(target, project).already_there
    # A folder that holds the project is refused.
    with pytest.raises(ValueError, match="holds the project itself"):
        folder.copy_design(tmp_path, project)


def test_design_label_is_relative_inside_the_project_and_absolute_outside(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    assert folder.design_label(project / "design", project) == "design"
    outside = tmp_path / "x"
    assert folder.design_label(outside, project) == outside.resolve().as_posix()


def test_import_copies_the_design_and_a_reimport_runs_from_the_copy(
    project: Path, tmp_path: Path
) -> None:
    source = _bakery_elsewhere(tmp_path)
    result = ok("import", "design", str(source), "--app", "website")
    assert "copied the design to design/: " in result.output
    assert "not copied: .git, node_modules." in result.output
    assert _record(project)["source"] == "design"
    assert (project / "design" / "index.html").is_file()
    shutil.rmtree(tmp_path / "elsewhere")  # the temporary folder is gone
    again = ok("import", "design", "design", "--app", "website")
    assert "the design is the project's design/ already: nothing copied." in again.output
    assert _record(project)["source"] == "design"


def test_no_copy_design_records_an_absolute_path(project: Path, tmp_path: Path) -> None:
    source = _bakery_elsewhere(tmp_path)
    result = ok("import", "design", str(source), "--app", "website", "--no-copy-design")
    assert "copied the design" not in result.output
    assert not (project / "design").exists()
    assert _record(project)["source"] == source.resolve().as_posix()


def test_a_dry_run_copies_nothing(project: Path, tmp_path: Path) -> None:
    source = _bakery_elsewhere(tmp_path)
    result = ok("import", "design", str(source), "--app", "website", "--dry-run")
    assert "would have copied the design to design/: " in result.output
    assert not (project / "design").exists()


def test_new_here_with_a_temporary_design_records_the_projects_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    source = _bakery_elsewhere(tmp_path)
    here = tmp_path / "site"
    here.mkdir()
    monkeypatch.chdir(here)
    result = CliRunner().invoke(
        app, ["new", "Here Bakery", "--here", "--no-staff-app", "--design", str(source)]
    )
    assert result.exit_code == 0, f"{result.output}\n{result.exception!r}"
    assert "$ karni design analyze design --app website --map content/design-map.json" in (
        result.output
    )
    assert _record(here)["source"] == "design"
    content_map = json.loads((here / "content" / "design-map.json").read_text())
    assert content_map["design"] == "../design"
    shutil.rmtree(tmp_path / "elsewhere")
    again = ok("import", "design", "design", "--editable", "--map", "content/design-map.json")
    assert "nothing copied" in again.output


def test_analyze_writes_an_absolute_design_path_for_a_folder_outside_the_project(
    project: Path, tmp_path: Path
) -> None:
    source = _bakery_elsewhere(tmp_path)
    ok("design", "analyze", str(source), "--map", "content/design-map.json")
    content_map = json.loads((project / "content" / "design-map.json").read_text())
    assert content_map["design"] == source.resolve().as_posix()
    shutil.copytree(source, project / "design")
    ok("design", "analyze", "design", "--map", "content/design-map.json", "--force")
    content_map = json.loads((project / "content" / "design-map.json").read_text())
    assert content_map["design"] == "../design"


def test_new_stops_before_writing_when_the_design_holds_the_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    source = tmp_path / "bakery"
    shutil.copytree(DESIGNS / "bakery", source)
    monkeypatch.chdir(source)
    result = CliRunner().invoke(
        app, ["new", "Inside Bakery", "--no-staff-app", "--design", str(source)]
    )
    assert result.exit_code != 0
    assert "holds the project itself" in f"{result.output}{result.exception}"
    assert not (source / "inside_bakery").exists()
