"""``karni design models``: the map's models, created or updated from the map.

The agent used to retype every ``karni make model`` command analyze printed,
and the models drifted from the map. Now one command writes them through the
same generator, then makes and runs the migration: a design goes from
analyze to loaded rows with no hand edit to a model. A second run changes
nothing, a field the map drops stays until ``--allow-remove``, and a field
changed by hand is reported, never overwritten.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from .test_design_content import DESIGNS, _load, _manage, project  # noqa: F401
from .test_make import ok
from .test_make_gate import _karni_importable, _project_interpreter

MAPPED = Path(__file__).parent / "fixtures" / "mapped"
MAP = "content/design-map.json"


def _answer_decisions(root: Path) -> None:
    """Keep every value a decision holds back: the documented answer, in the map."""
    path = root / MAP
    data = json.loads(path.read_text())
    for model in data["models"]:
        for source in model.get("sources", []):
            for rule in source["values"].values():
                if isinstance(rule, dict):
                    rule.pop("decide", None)
    path.write_text(json.dumps(data, indent=2))


def _edit_map(root: Path, edit: Any) -> None:
    path = root / MAP
    data = json.loads(path.read_text())
    edit({model["name"]: model for model in data["models"]})
    path.write_text(json.dumps(data, indent=2))


def _migrations(root: Path) -> list[str]:
    return sorted(p.name for p in (root / "website" / "migrations").glob("0*.py"))


@pytest.mark.skipif(not _karni_importable(), reason="needs karni + Django in this interpreter")
@pytest.mark.parametrize("design", ["school", "patisserie", "studio", "charity", "grants"])
def test_from_the_map_to_loaded_rows_with_no_hand_edits(
    project: Path,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    design: str,
) -> None:
    folder = MAPPED / design if (MAPPED / design).is_dir() else DESIGNS / design
    if not folder.is_dir():
        pytest.skip(f"the {design} design is not in this checkout")
    python = _project_interpreter(project, tmp_path, monkeypatch)
    ok("make", "app", "website")
    if (folder / "design-map.json").is_file():  # a map written for the design
        (project / "content").mkdir(exist_ok=True)
        shutil.copy(folder / "design-map.json", project / MAP)
    else:
        ok("design", "analyze", str(folder), "--app", "website", "--map", MAP)
        _answer_decisions(project)

    dry = ok("design", "models").output
    assert "create (" in dry and "nothing written" in dry
    assert not (project / "website" / "models.py").read_text().count("class ")

    applied = ok("design", "models", "--apply").output
    assert "create (" in applied and "next: karni design extract" in applied
    models = (project / "website" / "models.py").read_text()
    made = _migrations(project)
    assert made, "the migration was made"

    again = ok("design", "models", "--apply").output
    assert "Nothing to change: the models match the map." in again
    assert (project / "website" / "models.py").read_text() == models
    assert _migrations(project) == made

    ok("design", "extract", str(folder), "--map", MAP, "-o", "content/site.json")
    first = _load(python, project)
    assert first["changed"] and not first["problems"]
    assert not _load(python, project)["changed"]
    if design == "grants":  # keyed by a year, children by their place in the year
        assert 'natural_key = "year"' in models
        assert 'LiveUniqueConstraint(fields=["grant_year", "position"])' in models
        counts = {label: c["created"] for label, c in first["models"].items()}
        assert counts == {"website.GrantYear": 2, "website.Grant": 3}


def _school(project: Path) -> None:  # noqa: F811
    ok("make", "app", "website")
    ok("design", "analyze", str(DESIGNS / "school"), "--app", "website", "--map", MAP)


def test_open_decisions_wait_and_join_once_answered(project: Path) -> None:  # noqa: F811
    _school(project)
    first = ok("design", "models", "--apply", "--no-migrate").output
    assert "website.Course: featured left out, its decision is open in the map." in first
    assert "featured" not in (project / "website" / "models.py").read_text()
    _answer_decisions(project)
    second = ok("design", "models", "--apply", "--no-migrate").output
    assert "website.Course: add featured:bool" in second
    assert "website.Course: add related:m2m:website.Course?" in second
    models = (project / "website" / "models.py").read_text()
    assert "featured = models.BooleanField(default=False)" in models


def test_a_changed_map_updates_the_model_and_keeps_what_was_written_by_hand(
    project: Path,  # noqa: F811
) -> None:
    _school(project)
    _answer_decisions(project)
    ok("design", "models", "--apply", "--no-migrate")
    path = project / "website" / "models.py"
    hand = path.read_text().replace(
        "    level = models.CharField(max_length=80)\n",
        '    level = models.CharField(max_length=80, help_text="Beginner or advanced")\n',
    )
    hand = hand.replace(
        "class CourseImage(BaseModel):\n",
        'class CourseImage(BaseModel):\n    """A picture of a course."""\n\n',
    )
    hand += "\n\ndef helper() -> int:\n    return 1\n"
    path.write_text(hand)

    def edit(models: dict[str, Any]) -> None:
        course = models["Course"]
        course["fields"]["price"] = "decimal:12:2"
        course["fields"]["level"] = "str:120"
        course["fields"]["subtitle"] = "str:80?"
        del course["fields"]["weeks"]
        for source in course["sources"]:
            source["values"].pop("weeks", None)

    _edit_map(project, edit)
    dry = ok("design", "models").output.splitlines()
    assert dry == [
        "website.Course: change price to decimal:12:2",
        "website.Course: level changed by hand: kept, not overwritten.",
        "website.Course: add subtitle:str:80?",
        (
            "website.Course: weeks is not in the map: kept. Pass --allow-remove to remove it "
            "(its column and data go too)."
        ),
        "next: karni design models --apply (nothing written).",
    ]
    assert path.read_text() == hand
    ok("design", "models", "--apply", "--no-migrate")
    models = path.read_text()
    assert "price = models.DecimalField(max_digits=12, decimal_places=2)" in models
    assert 'help_text="Beginner or advanced"' in models and "weeks = " in models
    assert "subtitle = models.CharField(max_length=80, blank=True)" in models
    assert '"""A picture of a course."""' in models and "def helper() -> int:" in models

    removed = ok("design", "models", "--apply", "--no-migrate", "--allow-remove").output
    assert "website.Course: remove weeks" in removed
    assert "weeks = " not in path.read_text()
    last = ok("design", "models", "--apply", "--no-migrate").output.splitlines()
    assert last == [
        "website.Course: level changed by hand: kept, not overwritten.",
        "Nothing to change: the models match the map.",
    ]


def test_a_model_made_before_is_adopted_where_it_matches(project: Path) -> None:  # noqa: F811
    ok("make", "app", "website")
    ok(
        "make", "model", "GrantYear", "year:int", "position:int",
        "--app", "website", "--order", "position",
    )  # fmt: skip
    (project / "content").mkdir(exist_ok=True)
    shutil.copy(MAPPED / "grants" / "design-map.json", project / MAP)
    output = ok("design", "models", "--apply", "--no-migrate").output.splitlines()
    # The class make model wrote matches the map but for the natural key, which joins it.
    assert output == [
        "website.GrantYear: add Karni",
        "website.Grant: create (grant_year, organization, details, position)",
        "modified website/models.py",
        "created  .karni/design-models.json",
        "next: karni make migration --app website && karni migrate",
    ]
    models = (project / "website" / "models.py").read_text()
    assert '    class Karni:\n        natural_key = "year"\n' in models
    record = json.loads((project / ".karni" / "design-models.json").read_text())
    assert set(record["models"]["website.GrantYear"]) == {
        "year",
        "position",
        "Meta",
        "Karni",
    }


def test_two_models_that_name_each_other(project: Path) -> None:  # noqa: F811
    ok("make", "app", "website")
    (project / "content").mkdir(exist_ok=True)
    (project / MAP).write_text(
        json.dumps(
            {
                "version": 1,
                "design": "../design",
                "app": "website",
                "models": [
                    {
                        "name": "Author",
                        "fields": {"name": "str:80", "slug": "slug:name", "best": "fk:Book?"},
                        "key": "slug",
                    },
                    {
                        "name": "Book",
                        "fields": {"title": "str:80", "slug": "slug:title", "author": "fk:Author"},
                        "key": "slug",
                    },
                ],
            }
        )
    )
    output = ok("design", "models", "--apply", "--no-migrate").output
    assert "website.Author: create (name, slug, best)" in output
    models = (project / "website" / "models.py").read_text()
    assert models.index("class Author(") < models.index("class Book(")
    assert 'best = models.ForeignKey(\n        "Book"' in models or '"Book", on_delete' in models
    again = ok("design", "models").output
    assert "Nothing to change" in again
