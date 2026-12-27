"""A single-file design: pages as sections switched by the ``#hash``, images inside the file.

Three invented designs, each in the shape a designer delivers it:

* ``lantern.html``: ``<section class="page active">``, the titles in an
  object literal inside ``document.title = ...``, the descriptions in a
  ``var descriptions`` map, the photos in ``var IMGS`` with ``<img
  data-img>`` (two keys share one photo), a dropdown in the menu, a footer
  menu and a ``<noscript>`` that showed every page;
* ``meadow.html``: ``class="page on"``, ``var titles`` and
  ``document.title = "..." + titles[id]``, no descriptions, a top-level
  statement that reaches for one page's tab list, and a link to a page
  inside a script's string;
* ``inline.html``: ``<div class="page">`` shown by a class only the CSS
  names, the photos as ``data:`` URIs in ``<img src>`` and in the CSS, and
  ``window.onhashchange``.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from karni_cli.design import script, single
from karni_cli.main import app

from .conftest import TEMPLATE
from .test_make import fails

SINGLE = Path(__file__).parent / "fixtures" / "single"


def _split(name: str, tmp_path: Path) -> tuple[single.Split, Path]:
    folder = tmp_path / "design"
    return single.split(SINGLE / name, folder), folder


def test_the_tokenizer_gives_the_source_back_and_finds_statements() -> None:
    source = (
        "var a='x;y', r=/[;]/g;\nfunction f(){return 1}\nf()\n"
        "document.title='N | '+({one:'One',two:\"Two\"}[id]);"
    )
    tokens = script.tokenize(source)
    assert "".join(token.text for token in tokens) == source
    found = [source[s.start : s.end] for s in script.statements(tokens)]
    assert found == [
        "var a='x;y', r=/[;]/g;",
        "function f(){return 1}",
        "f()",
        "document.title='N | '+({one:'One',two:\"Two\"}[id]);",
    ]
    maps = script.string_maps(tokens)
    assert [values for _s, _e, values, _v in maps] == [{"one": "One", "two": "Two"}]
    assert script.string_value("'It\\'s \\u00e9'") == "It's é"


def test_is_single_file() -> None:
    assert single.is_single_file(SINGLE / "lantern.html")
    assert single.is_single_file(SINGLE / "inline.html")
    assert not single.is_single_file(Path(__file__).parent / "fixtures/designs/bakery/index.html")


def test_lantern_splits_into_pages_with_the_scripts_titles_and_images(tmp_path: Path) -> None:
    result, folder = _split("lantern.html", tmp_path)
    assert result.pages == [
        ("home", "index.html"),
        ("about", "about.html"),
        ("give", "give.html"),
        ("ways", "ways.html"),
        ("privacy", "privacy.html"),
    ]
    # Two keys hold the same photo: one file.
    assert result.images == ["img/crew.png", "img/kitchen.png"]
    assert sorted(result.files) == sorted(
        [*(file for _id, file in result.pages), *result.images, "css/site.css", "js/site.js"]
    )
    give = (folder / "give.html").read_text()
    # Only its own page, shown, with the title and description of the script's maps.
    assert '<section class="page active" id="give">' in give
    assert 'id="about"' not in give and 'id="home"' not in give
    assert "<title>Lantern Pantry | Give</title>" in give
    assert (
        '<meta content="Buy the ingredients for the next cooking day." name="description"/>' in give
    )
    # Links to pages are links to files, a link to another page's element keeps its anchor.
    assert '<a href="about.html#team">Meet the team</a>' in give
    assert '<a class="skip" href="#main">' in give
    # The menu's link to this page is marked current, as the script marked it.
    assert '<a href="give.html" class="active" aria-current="page">Give</a>' in give
    assert '<a href="index.html">Home</a>' in give
    # The images are files, the loader script and the <noscript> are gone.
    assert '<img alt="Volunteers again" width="4" height="3" src="img/crew.png"/>' in give
    assert "data-img" not in give and "IMGS" not in give and "<noscript>" not in give
    assert '<link rel="stylesheet" href="css/site.css">' in give and "<style>" not in give
    assert give.count('<script src="js/site.js"></script>') == 1
    assert (folder / "img/crew.png").read_bytes().startswith(b"\x89PNG")
    # The site's script keeps its functions, and no longer switches pages on the #hash.
    js = (folder / "js/site.js").read_text()
    assert "function toggleGiving()" in js and "function route()" in js
    assert "hashchange" not in js and "route();" not in js
    css = (folder / "css/site.css").read_text()
    assert ".page.active{display:block}" in css
    home = (folder / "index.html").read_text()
    assert "<title>Lantern Pantry | Food for Every Neighbour</title>" in home
    assert '<section class="page active" id="home">' in home


def test_meadow_guards_one_pages_elements_and_reads_a_titles_variable(tmp_path: Path) -> None:
    result, folder = _split("meadow.html", tmp_path)
    give = (folder / "give.html").read_text()
    assert "<title>Meadow Friends | Give Today</title>" in give
    assert '<section class="page on" id="give">' in give
    assert '<a href="give.html" class="on" aria-current="page">Give</a>' in give
    # No description map: the page's first paragraph, and the report says so.
    assert (
        'content="A gift of any size fills a school bag or a grocery box for a family that '
        'needs one."' in give
    )
    assert any(note.startswith("descriptions: from the first paragraph") for note in result.notes)
    home = (folder / "index.html").read_text()
    assert (
        'content="Meadow Friends packs school bags and grocery boxes for families in the '
        'valley."' in home
    )
    js = (folder / "js/site.js").read_text()
    # The tab list is on one page: its statement runs only where it is. The menu is everywhere.
    assert (
        "if (document.querySelector('[role=tablist]')) document.querySelector('[role=tablist]')"
        in js
    )
    assert "\ndocument.getElementById('mainNav').addEventListener" in js
    # A link inside a script's string goes to the page's address on the site.
    assert 'Please see <a href="/ways/">other ways to help</a>' in js
    assert "img/boxes.png" in (folder / "index.html").read_text()


def test_inline_images_and_a_class_only_the_css_names(tmp_path: Path) -> None:
    result, folder = _split("inline.html", tmp_path)
    assert result.pages == [("start", "index.html"), ("visit", "visit.html")]
    visit = (folder / "visit.html").read_text()
    assert '<div class="page is-shown" id="visit">' in visit
    # The same photo on two pages is one file, named from the first one's alt text.
    assert '<img src="img/apple-trees-in-bloom.png" alt="The same trees">' in visit
    assert result.images == ["img/apple-trees-in-bloom.png", "img/background.png"]
    assert "url(../img/background.png)" in (folder / "css/site.css").read_text()
    # No title map: the site's name and the menu's text. No paragraph: no description.
    assert "<title>Orchard Club | Visit us</title>" in visit
    assert 'name="description"' not in visit
    assert "onhashchange" not in (folder / "js/site.js").read_text()


def test_a_new_split_replaces_the_old_one_and_nothing_else(tmp_path: Path) -> None:
    _result, folder = _split("lantern.html", tmp_path)
    record = json.loads((folder / single.RECORD).read_text())
    assert record["source"] == "lantern.html" and "about.html" in record["files"]
    edited = tmp_path / "other.html"
    edited.write_text((SINGLE / "lantern.html").read_text().replace('id="about"', 'id="story"'))
    single.split(edited, folder)
    assert (folder / "story.html").is_file() and not (folder / "about.html").exists()
    # A folder of someone else's files is never mixed with a split.
    foreign = tmp_path / "theirs"
    foreign.mkdir()
    (foreign / "notes.txt").write_text("mine")
    with pytest.raises(single.SplitError, match="holds files of its own"):
        single.split(SINGLE / "lantern.html", foreign)
    with pytest.raises(single.SplitError, match="has no pages to split"):
        single.split(Path(__file__).parent / "fixtures/designs/bakery/index.html", tmp_path / "x")


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    result = CliRunner().invoke(app, ["new", "Single Check", "-o", str(tmp_path)])
    assert result.exit_code == 0, result.output
    root = tmp_path / "single_check"
    monkeypatch.chdir(root)
    return root


def test_import_design_takes_a_single_file(project: Path, tmp_path: Path) -> None:
    design = tmp_path / "lantern.html"
    shutil.copy(SINGLE / "lantern.html", design)
    dry = CliRunner().invoke(
        app, ["import", "design", str(design), "--app", "website", "--dry-run"]
    )
    assert dry.exit_code == 0, dry.output
    assert not (project / "design").exists()  # --dry-run splits into a temporary folder
    assert "copied the design" not in dry.output  # the split writes design/, never a copy
    result = CliRunner().invoke(app, ["import", "design", str(design), "--app", "website"])
    assert result.exit_code == 0, result.output
    assert "split    the single-file design into design/ (5 pages, 2 images" in result.output
    assert "imported 5 page(s)" in result.output
    assert "copied the design" not in result.output and "nothing copied" not in result.output
    record = json.loads((project / ".karni" / "design.json").read_text())
    assert record["source"] == "design"
    assert [page["route"] for page in record["pages"]] == [
        "/",
        "/about/",
        "/give/",
        "/privacy/",
        "/ways/",
    ]
    templates = project / "website" / "templates" / "website"
    give = (templates / "give.html").read_text()
    assert "{% block title %}Lantern Pantry | Give{% endblock %}" in give
    assert "{% static 'website/img/crew.png' %}" in give
    assert "{% url 'website:about' %}#team" in give
    assert (project / "website" / "static" / "website" / "img" / "crew.png").is_file()
    # A page that is not a single-file site is refused with the reason.
    page = tmp_path / "page.html"
    page.write_text("<html><body><p>One page</p></body></html>")
    fails("import", "design", str(page), "--app", "website", match="not a single-file site")


def test_new_with_a_single_file_design(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KARNI_TEMPLATES", str(TEMPLATE))
    result = CliRunner().invoke(
        app,
        [
            "new",
            "Meadow Site",
            "--no-staff-app",
            "--design",
            str(SINGLE / "meadow.html"),
            "-o",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, f"{result.output}\n{result.exception!r}"
    project = tmp_path / "meadow_site"
    assert "split    the single-file design into design/ (4 pages" in result.output
    assert "$ karni design analyze design --app website --map content/design-map.json" in (
        result.output
    )
    assert (project / "design" / "programs.html").is_file()
    assert "copied the design" not in result.output
    record = json.loads((project / ".karni" / "design.json").read_text())
    assert record["source"] == "design" and len(record["pages"]) == 4
    content_map = json.loads((project / "content" / "design-map.json").read_text())
    assert content_map["design"] == "../design"
