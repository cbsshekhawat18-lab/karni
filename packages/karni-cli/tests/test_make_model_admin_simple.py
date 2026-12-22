"""``karni make model --admin simple``: a list a team sorts by dragging, in plain words."""

from __future__ import annotations

from pathlib import Path

from .test_make import fails, ok, project  # noqa: F401 - the project fixture


def test_simple_admin_writes_an_ordered_plain_model(project: Path) -> None:  # noqa: F811
    ok("make", "app", "website")
    ok(
        "make", "model", "NewsStory", "title:str:80", "link_url:url?", "image:image?",
        "image_alt:str:200?", "published:bool", "position:int",
        "--app", "website", "--admin", "simple",
    )  # fmt: skip
    source = (project / "website" / "models.py").read_text()
    assert "class NewsStory(OrderedModel, BaseModel):" in source
    assert "from karni.models import" in source and "OrderedModel" in source
    assert "position = models" not in source
    assert '    class Meta:\n        ordering = ["position"]\n' in source
    assert "    class AdminMeta:\n        simple = True\n" in source
    assert 'verbose_name="link address"' in source
    assert 'verbose_name="picture description"' in source
    assert "What the picture shows" in source
    assert "Untick to keep this off the site" in source
    compile(source, "models.py", "exec")


def test_without_admin_nothing_changes(project: Path) -> None:  # noqa: F811
    ok("make", "app", "website")
    ok("make", "model", "Note", "link_url:url", "--app", "website")
    source = (project / "website" / "models.py").read_text()
    assert "OrderedModel" not in source and "AdminMeta" not in source
    assert "verbose_name=" not in source


def test_admin_style_must_be_known(project: Path) -> None:  # noqa: F811
    ok("make", "app", "website")
    fails(
        "make", "model", "Note", "body:text", "--app", "website", "--admin", "fancy", match="C106"
    )
