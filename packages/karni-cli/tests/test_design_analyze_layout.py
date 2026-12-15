"""``karni design analyze``: a layout is no model, each proposal has a confidence, and the
patterns a charity site repeats.

The ``charity`` fixture is an invented charity site with the structure of
real ones: inner pages that share a page hero and section heads and hold
different sections (no model), news posts with a page each (a model), a
list of questions and answers, story cards, a form's ``<select>``, and a
page in the single-file style (``section.page`` holding ``div.section``
parts) with layout classes (``row3 clear``) around its lists.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from karni_cli.design.analyze import MIN_CONFIDENCE, Analysis, Confidence, Model, analyze
from karni_cli.design.values import singular
from karni_cli.main import app

DESIGNS = Path(__file__).parent / "fixtures" / "designs"
CHARITY = DESIGNS / "charity"
INNER = {"support.html", "get-involved.html", "contact.html"}

_LAYOUT = (
    '<!doctype html><html lang="en"><head><title>{title}</title></head><body>'
    '<header class="header"><a href="{root}index.html">Home</a></header>'
    "<main>{main}</main>"
    '<footer class="footer"><p>A footer every page shares.</p></footer></body></html>'
)


def _charity(**options: float) -> Analysis:
    return analyze(CHARITY, "website", label="charity", **options)  # type: ignore[arg-type]


def _model(analysis: Analysis, name: str) -> Model:
    return next(m for m in analysis.models if m.name == name)


def _write(design: Path, path: str, main: str) -> None:
    file = design / path
    file.parent.mkdir(parents=True, exist_ok=True)
    root = "../" if "/" in path else ""
    file.write_text(_LAYOUT.format(title=path, root=root, main=main))


# --- pages that share a layout --------------------------------------------------


def test_inner_pages_that_share_a_layout_are_no_model() -> None:
    analysis = _charity(min_confidence=0)
    every = [*analysis.models, *analysis.low]
    for model in every:
        pages = {page.path for page in model.family.pages} if model.family else set()
        assert not pages & INNER, model.name
        # No model's rows are the sections of a page.
        for source in model.sources:
            assert all(entry.node.tag != "section" for entry in source.entries), model.name
    (shared,) = analysis.shared
    assert {page.path for page in shared.pages} == INNER
    assert shared.likeness < 0.7
    text = analysis.render()
    assert "Shared layout, no model (a page each, on one base template): support.html" in text


def test_no_yes_no_field_says_whether_a_section_or_a_block_is_there() -> None:
    analysis = _charity(min_confidence=0)
    for model in [*analysis.models, *analysis.low]:
        assert not [f.name for f in model.columns if f.type == "bool"], model.name
    # The three ways to give differ in what each holds: optional fields, not yes/no ones.
    give = next(m for m in analysis.models if m.name == "Give")
    assert {f.name for f in give.columns if f.optional} >= {"copy", "form_note", "muted"}


def test_a_badge_some_items_wear_is_still_a_yes_no_field(tmp_path: Path) -> None:
    cards = "".join(
        f'<div class="dish"><h3>{name}</h3><p>A plate of food number {i}.</p>'
        f'<p class="price">{i}.50</p>'
        + ('<span class="dish__badge">Vegan</span>' if i % 2 else "")
        + '<p class="dish__note">Ask about allergies.</p>' * (i == 2)
        + "</div>"
        for i, name in enumerate(("Soup", "Salad", "Stew", "Bread"), start=1)
    )
    design = tmp_path / "design"
    _write(design, "index.html", f'<section class="menu">{cards}</section>')
    _write(design, "about.html", "<section class='story'><h1>About</h1><p>Us.</p></section>")
    dish = _model(analyze(design, "website"), "Dish")
    types = {f.name: f.type + ("?" if f.optional else "") for f in dish.columns}
    assert types["vegan"] == "bool"  # a short label in a <span>
    assert types["note"].endswith("?") and types["note"] != "bool?"  # a paragraph: optional


def test_detail_pages_of_one_structure_are_still_a_model() -> None:
    analysis = _charity()
    news = _model(analysis, "News")
    assert news.family is not None
    assert sorted(page.path for page in news.family.pages) == [
        "news/breakfast-club.html",
        "news/clinic-day.html",
        "news/new-roof.html",
        "news/winter-coats.html",
    ]
    assert news.confidence is not None and news.confidence.score >= 0.9
    assert "4 detail pages with the same 2 section(s), element trees 100% alike" in (
        news.confidence.line()
    )


def test_a_folder_of_pages_that_share_only_a_layout_is_no_model(tmp_path: Path) -> None:
    hero = '<section class="page-hero"><p class="eyebrow">{0}</p><h1>{0} work</h1><p class="lead">What we do.</p></section>'
    head = '<div class="section-head"><p class="eyebrow">{0}</p><h2>{0} here</h2></div>'
    food = (
        hero.format("Food")
        + '<section class="section">'
        + head.format("Fund")
        + '<ul class="impact-list">'
        + "".join(f"<li><h3>Item {i}</h3><p>Text {i}.</p></li>" for i in range(3))
        + "</ul></section>"
    )
    health = (
        hero.format("Health")
        + '<section class="section">'
        + head.format("Help")
        + '<ol class="roles">'
        + "".join(
            f'<li class="role"><span class="role__num">0{i}</span><div><h3>Role {i}</h3>'
            f"<p>Text {i}.</p></div></li>"
            for i in range(3)
        )
        + '</ol></section><section class="section cta"><h2>Give now</h2><p>It helps.</p></section>'
    )
    design = tmp_path / "design"
    _write(design, "programs/food.html", food)
    _write(design, "programs/health.html", health)
    _write(design, "index.html", '<section class="hero"><h1>Welcome</h1><p>Hello.</p></section>')
    analysis = analyze(design, "website")
    assert all(m.family is None for m in analysis.models)
    (shared,) = analysis.shared
    assert shared.line().startswith("programs/food.html, programs/health.html: 2 vs 3 sections")


def test_page_sections_that_share_a_head_are_no_list_and_alike_ones_are(tmp_path: Path) -> None:
    def head(name: str) -> str:
        return f'<div class="section-head"><p class="eyebrow">{name}</p><h2>All about {name}</h2></div>'

    different = (
        f'<section class="section">{head("programs")}<div class="programs">'
        + "".join(
            f'<article class="program"><h3>P{i}</h3><p>Text {i}.</p></article>' for i in range(3)
        )
        + f'</div></section><section class="section">{head("gallery")}<div class="gallery">'
        + "".join(
            f'<figure><img src="img/p{i}.jpg" alt="A{i}"><figcaption>C{i}</figcaption></figure>'
            for i in (1, 2, 3)
        )
        + f'</div></section><section class="section">{head("years")}<div class="year">'
        + '<h3>2026</h3><p class="count">6 partners</p></div></section>'
    )
    services = "".join(
        f'<section class="service"><h2>Service {i}</h2><p>What service {i} is.</p>'
        f'<img src="img/p{i}.jpg" alt="Service {i}"><p class="price">{i}0.00</p></section>'
        for i in (1, 2, 3)
    )
    for main, sections_are_rows in ((different, False), (services, True)):
        design = tmp_path / f"design{int(sections_are_rows)}"
        _write(design, "index.html", main)
        _write(design, "about.html", "<section class='story'><h1>About</h1><p>Us.</p></section>")
        (design / "img").mkdir()
        analysis = analyze(design, "website")
        made_of_sections = [
            m.name
            for m in analysis.models
            if any(e.node.tag == "section" for s in m.sources for e in s.entries)
        ]
        assert bool(made_of_sections) is sections_are_rows, made_of_sections


# --- confidence ----------------------------------------------------------------------


def test_every_proposal_has_a_confidence_with_its_reasons_in_the_report_json_and_map() -> None:
    analysis = _charity()
    for model in analysis.models:
        assert model.confidence is not None and 0 <= model.confidence.score <= 1
        assert model.confidence.score >= MIN_CONFIDENCE and model.confidence.reasons
    text = analysis.render()
    assert "News: 4 row(s), on news.html" in text and "confidence 1.00" in text
    assert "  why: items' element trees 100% alike; 3 row(s)" in text
    data = analysis.to_dict()
    news = next(m for m in data["models"] if m["name"] == "News")
    assert news["confidence"]["score"] == 1.0 and news["confidence"]["reasons"]
    assert all(isinstance(m["confidence"], float) for m in data["map"]["models"])
    assert data["min_confidence"] == MIN_CONFIDENCE


def test_min_confidence_leaves_the_low_ones_out_and_names_them_on_one_line() -> None:
    analysis = _charity()
    assert [m.name for m in analysis.low] == ["Give"]
    assert "Give" not in {m["name"] for m in analysis.draft_map()["models"]}
    assert not any(" Give " in command for command in analysis.commands())
    lines = [line for line in analysis.render().splitlines() if line.startswith(("Give:", "Below"))]
    assert lines == [
        "Below confidence 0.5, not proposed: Give 0.34 (--min-confidence 0 shows them)."
    ]
    everything = _charity(min_confidence=0)
    assert not everything.low and "Give" in {m.name for m in everything.models}


def test_a_model_taken_out_takes_its_child_models_and_the_fields_pointing_at_it() -> None:
    def low_project(model: Model, models: object) -> Confidence:
        return Confidence(0.1 if model.name == "Project" else 0.9, ["test"])

    studio = analyze(DESIGNS / "studio", "website", score=low_project)
    assert {m.name for m in studio.low} == {"Project", "ProjectImage"}
    assert not any("Project" in d.model for d in studio.decisions)

    def low_type(model: Model, models: object) -> Confidence:
        return Confidence(0.1 if model.name == "ProjectType" else 0.9, ["test"])

    without = analyze(DESIGNS / "studio", "website", score=low_type)
    project = _model(without, "Project")
    assert all(f.target is None or f.target.name != "ProjectType" for f in project.fields)


def test_the_command_takes_min_confidence(tmp_path: Path) -> None:
    runner = CliRunner()
    shown = runner.invoke(app, ["design", "analyze", str(CHARITY), "--json"])
    assert shown.exit_code == 0, shown.output
    data = json.loads(shown.output)
    assert [m["name"] for m in data["low_confidence"]] == ["Give"]
    every = runner.invoke(
        app, ["design", "analyze", str(CHARITY), "--json", "--min-confidence", "0"]
    )
    assert "Give" in {m["name"] for m in json.loads(every.output)["models"]}
    refused = runner.invoke(app, ["design", "analyze", str(CHARITY), "--min-confidence", "2"])
    assert refused.exit_code != 0


# --- names, three items, patterns ----------------------------------------------------


def test_layout_classes_never_name_a_model_and_one_or_two_items_stay_page_copy() -> None:
    analysis = _charity(min_confidence=0)
    names = {m.name for m in [*analysis.models, *analysis.low]} | {c.name for c in analysis.choices}
    assert not names & {"Item", "Clear", "Clear2", "Section", "Sec", "Page", "New"}
    assert not any(name.endswith(("Clear", "Item")) for name in names)
    # Two year blocks and two "ways" are page copy: a model needs three items.
    reasons = {(c.where, c.step): c.reason for c in analysis.page_copy}
    assert reasons[("our-work.html", "div.year-block")] == "2 item(s): a model needs 3 or more"
    assert ("more-ways-to-give.html", "div.way") in reasons
    # Three method panels hold a table each: a model, its rows not zipped with other lists.
    method = _model(analysis, "Method")
    assert not method.notes and method.rows == 3


def test_questions_and_answers_are_a_model_with_a_question_and_an_answer() -> None:
    faq = _model(_charity(), "Faq")
    assert faq.pattern == "faq" and faq.rows == 5
    assert [f.name for f in faq.columns if f.name in ("question", "answer")] == [
        "question",
        "answer",
    ]
    assert faq.confidence is not None
    assert "a known pattern: questions and answers" in faq.confidence.reasons


def test_story_cards_are_a_model_even_with_two() -> None:
    story = _model(_charity(), "Story")
    assert story.rows == 2 and story.pattern == "cards"


def test_a_forms_select_is_a_list_staff_manage() -> None:
    analysis = _charity()
    lists = {c.name: c for c in analysis.choices}
    area = lists["AreaOfInterest"]
    assert area.page == "get-involved.html" and area.selector == "select#v-area"
    assert area.options == ["Event help", "Outreach", "Project visits", "Writing", "Skills"]
    purpose = lists["Purpose"]
    assert purpose.options[0] == "Where it is needed most"  # the empty prompt is no row
    assert (
        "karni make model AreaOfInterest name:str:80 slug:slug:name position:int "
        "--app website --order position"
    ) in analysis.commands()
    entry = next(m for m in analysis.draft_map()["models"] if m["name"] == "AreaOfInterest")
    assert entry["sources"][0]["items"] == "select#v-area option:not([value=''])"
    assert entry["sources"][0]["key"] == {"from": "field", "field": "name"}


@pytest.mark.parametrize(
    ("word", "one"), [("news", "news"), ("series", "series"), ("cards", "card")]
)
def test_singular_keeps_words_that_end_in_s(word: str, one: str) -> None:
    assert singular(word) == one
