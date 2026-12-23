"""The content review loop: export every block to a .docx or Markdown file, edit it, import it.

The site is tests/templates/review/: an invented food pantry with a shared
header and footer, two pages, texts with bold, a link, a highlight and line
breaks, and two pictures. The "client's file" tests build what a reviewer
sends back: tracked changes, a comment, formatting the blocks do not keep, a
picture replaced by a note, and a document made by another tool, with a
heading per page and the keys as plain lines.
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.template.loader import render_to_string
from karni.audit.models import ChangeBatch, ChangeLog
from karni.exceptions import KarniCommandError

from karni_site.models import Block
from karni_site.review import (
    export_document,
    plan_import,
    read_docx,
    read_markdown,
    render_plan,
    write_docx,
    write_markdown,
)
from karni_site.review.content import apply_import, word_diff
from karni_site.review.inline import canonical, lines_from_html, preferred_tags, to_html

pytestmark = pytest.mark.django_db

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def render_site() -> dict[str, str]:
    return {page: render_to_string(f"review/{page}.html") for page in ("home", "about")}


def parts_of(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def zipped(parts: dict[str, bytes | str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def control(xml: str, key: str) -> re.Match[str]:
    """The content of the block control tagged ``key`` (a text block: no inner controls)."""
    found = re.search(
        rf'<w:tag w:val="{re.escape(key)}"/>.*?<w:sdtContent>(.*?)</w:sdtContent></w:sdt>',
        xml,
        re.S,
    )
    assert found is not None, key
    return found


def edit_text(data: bytes, key: str, paragraphs: str, **extra: bytes | str) -> bytes:
    """``data`` with the block ``key``'s content replaced, as a word processor saves it."""
    parts: dict[str, bytes | str] = dict(parts_of(data))
    xml = parts["word/document.xml"].decode()  # type: ignore[union-attr]  # the writer's bytes
    found = control(xml, key)
    parts["word/document.xml"] = xml[: found.start(1)] + paragraphs + xml[found.end(1) :]
    parts.update(extra)
    return zipped(parts)


def text_paragraph(text: str) -> str:
    return f'<w:p><w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'


# the lines a file carries


@pytest.mark.parametrize(
    "html",
    [
        "Plain words",
        "We share <b>fresh</b> food, and <a href='/v/'>volunteers</a> help.",
        "Food for every <mark>neighbour</mark>",
        "Line one<br>Line two<br><br>after a gap",
        "a == b, not a highlight",
        "<strong>Bold <em>and italic</em></strong> then plain",
        "Tom &amp; Ann &lt;3 &nbsp;bread",
    ],
)
def test_a_text_goes_through_the_file_unchanged(html: str) -> None:
    lines = lines_from_html(html).lines
    assert to_html(lines, preferred_tags(html)) == canonical(html)
    assert canonical(canonical(html)) == canonical(html)
    document = export_document()
    assert document.pages == []  # nothing stored yet: the round trip is the inline model's


def test_bold_and_spaces_read_the_same_however_runs_are_split() -> None:
    assert canonical("<b>fresh </b>food") == canonical("<b>fresh</b> food") == ("<b>fresh</b> food")
    assert canonical("a  <em> b </em>  c") == "a <em>b</em> c"
    assert canonical("<strong>x</strong>") == "<strong>x</strong>"


def test_markup_the_file_cannot_carry_is_flagged() -> None:
    assert lines_from_html('a <span class="badge">van</span>').lossy
    assert not lines_from_html("a <b>van</b> <a href='/x/' target='_blank'>x</a>").lossy


def test_word_diff_marks_only_the_words_that_differ() -> None:
    assert word_diff("How we started", "How it began") == "How [-we-]{+it+} [-started-]{+began+}"


# export


def test_the_export_holds_every_block_page_by_page_with_its_key() -> None:
    render_site()
    document = export_document()
    assert [page.name for page in document.pages] == ["shared", "home", "about"]
    home = document.pages[1]
    assert home.title == "Home"
    assert [block.key for block in home.blocks] == [
        "home.hero.title",
        "home.hero.lead",
        "home.hero.photo",
        "home.visit.text",
    ]
    photo = home.blocks[2]
    assert (photo.kind, photo.picture, photo.alt) == (
        "image",
        "shelves.jpg",
        "Shelves of tins and fruit",
    )
    markdown = write_markdown(document)
    assert "Food for every ==neighbour==" in markdown
    assert "We share **fresh** groceries every Saturday, and [volunteers](/volunteer/)" in markdown
    assert "Saturdays 9 to 12.\nBring a bag." in markdown


def test_the_docx_keeps_each_key_in_a_locked_box_and_in_grey_above_it() -> None:
    render_site()
    parts = parts_of(write_docx(export_document()))
    xml = parts["word/document.xml"].decode()
    assert '<w:tag w:val="home.hero.lead"/>' in xml
    assert xml.count('<w:lock w:val="sdtLocked"/>') >= 9
    assert (
        '<w:pStyle w:val="KarniKey"/></w:pPr><w:r><w:t xml:space="preserve">home.hero.lead' in xml
    )
    assert "Heading1" in xml
    record = parts["customXml/item1.xml"].decode()
    assert 'key="home.hero.lead" kind="text" base="' in record
    rels = parts["word/_rels/document.xml.rels"].decode()
    assert 'Target="/volunteer/" TargetMode="External"' in rels


def test_an_orphan_is_not_exported() -> None:
    render_site()
    Block.objects.create(key="home.gone", html="No template shows me", default_html="x")
    keys = [block.key for block in export_document().blocks()]
    assert "home.gone" not in keys
    assert "home.hero.title" in keys


def test_an_unchanged_file_changes_nothing() -> None:
    render_site()
    document = export_document()
    for read in (read_docx(write_docx(document)), read_markdown(write_markdown(document))):
        plan = plan_import(read, "review")
        assert (plan.changes, plan.conflicts, plan.notes, plan.unknown, plan.missing) == (
            [],
            [],
            [],
            [],
            [],
        )
        assert plan.unchanged == 9


# the reviewer's file


COMMENTS = (
    f'<?xml version="1.0" encoding="UTF-8"?><w:comments {W}>'
    '<w:comment w:id="0" w:author="Reviewer"><w:p><w:r><w:t>Can we say Saturdays?</w:t>'
    "</w:r></w:p></w:comment></w:comments>"
)


def test_a_file_saved_by_a_word_processor_reads_back_as_the_reviewers_changes() -> None:
    render_site()
    data = write_docx(export_document())
    # Tracked changes, a run split in two, an underline and a colour, and a comment.
    lead = (
        '<w:p><w:r><w:t xml:space="preserve">We share </w:t></w:r>'
        "<w:r><w:rPr><w:b/></w:rPr><w:t>fresh</w:t></w:r>"
        '<w:r><w:t xml:space="preserve"> </w:t></w:r>'
        '<w:del w:id="1" w:author="R"><w:r><w:delText>groceries</w:delText></w:r></w:del>'
        '<w:ins w:id="2" w:author="R"><w:r><w:t>food</w:t></w:r></w:ins>'
        '<w:r><w:rPr><w:u w:val="single"/><w:color w:val="FF0000"/></w:rPr>'
        '<w:t xml:space="preserve"> every Saturday, and </w:t></w:r>'
        '<w:hyperlink r:id="rIdLink1"><w:r><w:rPr><w:rStyle w:val="Hyperlink"/></w:rPr>'
        "<w:t>volunteers</w:t></w:r></w:hyperlink>"
        '<w:commentRangeStart w:id="0"/><w:r><w:t xml:space="preserve"> make it work.</w:t></w:r>'
        '<w:commentRangeEnd w:id="0"/><w:r><w:commentReference w:id="0"/></w:r></w:p>'
    )
    data = edit_text(data, "home.hero.lead", lead, **{"word/comments.xml": COMMENTS})
    # Text typed between two boxes.
    parts: dict[str, bytes | str] = dict(parts_of(data))
    xml = parts["word/document.xml"].decode()  # type: ignore[union-attr]
    end = control(xml, "home.visit.text").end()
    xml = xml[:end] + text_paragraph("Call me about the opening hours.") + xml[end:]
    # The about photo's alt text emptied and a note written under it.
    photo = xml.index('<w:tag w:val="about.team.photo"/>')
    alt = xml.index('<w:tag w:val="alt"/>', photo)
    alt_end = xml.index("</w:sdtContent>", alt)
    alt_start = xml.index("<w:sdtContent>", alt) + len("<w:sdtContent>")
    xml = xml[:alt_start] + xml[alt_end:]
    block_end = xml.index("</w:sdtContent></w:sdt>", xml.index("</w:sdt></w:p>", alt_start))
    xml = xml[:block_end] + text_paragraph("Use the newer group photo here.") + xml[block_end:]
    parts["word/document.xml"] = xml.replace(
        "<w:t>How we started</w:t>", "<w:t>How it began</w:t>"
    ).replace('xml:space="preserve">How we started<', 'xml:space="preserve">How it began<')

    read = read_docx(zipped(parts))
    plan = plan_import(read, "review.docx")
    changed = {change.key: change for change in plan.changes}
    assert set(changed) == {"home.hero.lead", "about.story.title", "about.team.photo"}
    assert changed["home.hero.lead"].html == (
        "We share <b>fresh</b> food every Saturday, and "
        '<a href="/volunteer/" target="_blank">volunteers</a> make it work.'
    )
    assert changed["about.team.photo"].alt == ""
    assert ("home.hero.lead", "comment: Can we say Saturdays?") in plan.notes
    assert ("about.team.photo", "Use the newer group photo here.") in plan.notes
    assert ("", "Call me about the opening hours.") in plan.notes
    printed = render_plan(plan, dry_run=True)
    assert "We share <b>fresh</b> [-groceries-]{+food+} every Saturday" in printed
    assert "? SITE043 about.team.photo: Use the newer group photo here." in printed
    assert "Dry run: nothing written." in printed
    assert Block.objects.get(key="home.hero.lead").html.startswith("We share <b>fresh</b> groc")


def test_a_picture_pasted_into_its_box_becomes_the_new_image() -> None:
    render_site()
    data = write_docx(export_document())
    parts: dict[str, bytes | str] = dict(parts_of(data))
    xml = parts["word/document.xml"].decode()  # type: ignore[union-attr]
    start = xml.index('<w:tag w:val="home.hero.photo"/>')
    content = xml.index("<w:sdtContent>", start) + len("<w:sdtContent>")
    drawing = (
        '<w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/'
        'drawingml/2006/wordprocessingDrawing"><a:graphic xmlns:a="http://schemas.'
        'openxmlformats.org/drawingml/2006/main"><a:graphicData><a:blip r:embed="rIdPic"/>'
        "</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>"
    )
    parts["word/document.xml"] = xml[:content] + drawing + xml[content:]
    rels = parts["word/_rels/document.xml.rels"].decode()  # type: ignore[union-attr]
    parts["word/_rels/document.xml.rels"] = rels.replace(
        "</Relationships>",
        '<Relationship Id="rIdPic" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/image" Target="media/image1.png"/></Relationships>',
    )
    parts["word/media/image1.png"] = PNG
    plan = plan_import(read_docx(zipped(parts)), "review.docx")
    assert [(c.key, c.image[0] if c.image else None) for c in plan.changes] == [
        ("home.hero.photo", "image1.png")
    ]
    apply_import(plan)
    block = Block.objects.get(key="home.hero.photo")
    assert block.image.name.endswith(".png")
    assert block.image.url in render_to_string("review/home.html")


def plain_docx(paragraphs: list[tuple[str, str]]) -> bytes:
    """A document another tool wrote: no boxes, no record, a heading style per page."""
    body = "".join(
        f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr><w:r><w:t xml:space="preserve">'
        f"{text}</w:t></w:r></w:p>"
        if style
        else text_paragraph(text)
        for style, text in paragraphs
    )
    return zipped(
        {
            "[Content_Types].xml": "<Types/>",
            "word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>",
        }
    )


def test_a_review_document_without_boxes_is_read_by_its_key_lines() -> None:
    render_site()
    data = plain_docx(
        [
            ("Title", "Website copy, second round"),
            ("Heading1", "Home"),
            ("", "home.hero.title"),
            ("", "Food and friendship for every ==neighbour=="),
            ("", "home.hero.photo"),
            ("", "[Photo: use one of the market stall instead]"),
            ("Heading1", "About"),
            ("", "about.story.title"),
            ("", "How we started"),
            ("", "about.story.text"),
            ("", "Three neighbours and one garage."),
        ]
    )
    plan = plan_import(read_docx(data, set(Block.objects.values_list("key", flat=True))), "r.docx")
    assert not plan.has_record
    assert [c.key for c in plan.changes] == ["home.hero.title", "about.story.text"]
    assert plan.changes[0].html == "Food and friendship for every <mark>neighbour</mark>"
    assert plan.changes[1].lossy
    assert ("home.hero.photo", "[Photo: use one of the market stall instead]") in plan.notes
    printed = render_plan(plan, dry_run=True)
    assert "SITE044" in printed
    assert "about.story.text (SITE046: its other markup is dropped)" in printed


def test_unknown_and_missing_keys_are_reported() -> None:
    render_site()
    document = export_document()
    markdown = write_markdown(document)
    markdown = markdown.replace("<!-- block about.story.title", "<!-- block about.story.heading")
    markdown = re.sub(
        r"<!-- block home\.visit\.text[^\n]*\nSaturdays 9 to 12\.\nBring a bag\.\n", "", markdown
    )
    plan = plan_import(read_markdown(markdown), "review.md")
    assert plan.unknown == ["about.story.heading"]
    assert plan.missing == ["about.story.title", "home.visit.text"]
    assert "SITE041" in render_plan(plan, dry_run=True)


def test_html_in_the_file_is_text_and_links_keep_to_the_allowed_schemes() -> None:
    render_site()
    markdown = write_markdown(export_document()).replace(
        "How we started", "How <script>alert(1)</script> [we](javascript:alert(1)) started"
    )
    plan = plan_import(read_markdown(markdown), "review.md")
    apply_import(plan)
    html = Block.objects.get(key="about.story.title").html
    assert "<script>" not in html and "javascript:" not in html
    assert "&lt;script&gt;" in html


def test_a_block_edited_on_the_site_since_the_export_is_left_alone_unless_forced() -> None:
    render_site()
    markdown = write_markdown(export_document())
    staff = Block.objects.get(key="about.story.title")
    staff.html = "How the pantry started"
    staff.save()
    other = Block.objects.get(key="home.hero.title")
    other.html = "Food for all"
    other.save()
    edited = markdown.replace("How we started", "How it began")
    plan = plan_import(read_markdown(edited), "review.md")
    # The untouched block in the file does not undo the staff edit of home.hero.title.
    assert plan.changes == []
    assert [c.key for c in plan.conflicts] == ["about.story.title"]
    assert "! SITE042 about.story.title" in render_plan(plan, dry_run=True)
    forced = plan_import(read_markdown(edited), "review.md", force=True)
    apply_import(forced)
    assert Block.objects.get(key="about.story.title").html == "How it began"
    assert Block.objects.get(key="home.hero.title").html == "Food for all"


def test_taking_the_templates_own_text_makes_the_block_follow_the_template() -> None:
    render_site()
    block = Block.objects.get(key="about.story.title")
    block.html = "Our story"
    block.save()
    markdown = write_markdown(export_document()).replace("Our story", "How we started")
    apply_import(plan_import(read_markdown(markdown), "review.md"))
    assert not Block.objects.get(key="about.story.title").edited


# acceptance: export, edit three texts in the file, import: the site shows them


def test_export_edit_three_texts_import_and_the_site_shows_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], owner: Any
) -> None:
    before = render_site()
    assert "How we started" in before["about"]
    output = tmp_path / "review.docx"
    call_command("karni_site_content_export", "--docx", "--output", str(output))
    assert "9 block(s) of 3 page(s) (7 texts, 2 pictures)" in capsys.readouterr().out
    xml = parts_of(output.read_bytes())["word/document.xml"].decode()
    for old, new in (
        ("How we started", "How the pantry began"),
        ("Open to everyone, no questions asked.", "Open to everyone."),
        ("Bring a bag.", "Bring a bag if you can."),
    ):
        assert old in xml
        xml = xml.replace(old, new)
    parts: dict[str, bytes | str] = dict(parts_of(output.read_bytes()))
    parts["word/document.xml"] = xml
    output.write_bytes(zipped(parts))

    call_command("karni_site_content_import", str(output), "--dry-run")
    printed = capsys.readouterr().out
    assert "3 to change, 6 unchanged." in printed
    assert (
        "Bring a bag{+ if you can.+}" in printed or "Bring a [-bag.-]{+bag if you can.+}" in printed
    )
    assert render_site() == before
    assert not ChangeBatch.objects.filter(kind="content-review").exists()

    call_command("karni_site_content_import", str(output), "--as", owner.email)
    assert "Applied 3 change(s)" in capsys.readouterr().out
    after = render_site()
    assert "How the pantry began" in after["about"]
    assert "Open to everyone.</p>" in after["home"] and "Open to everyone.</p>" in after["about"]
    assert "Saturdays 9 to 12.<br>Bring a bag if you can." in after["home"]
    batch = ChangeBatch.objects.get(kind="content-review")
    assert (batch.label, batch.actor_id) == ("review.docx", owner.pk)
    entries = ChangeLog.objects.filter(
        batch=batch, content_type=ContentType.objects.get_for_model(Block)
    )
    assert entries.count() == 3


def test_the_commands_refuse_what_they_cannot_do(tmp_path: Path) -> None:
    with pytest.raises(KarniCommandError, match="SITE040: the site has no blocks"):
        call_command("karni_site_content_export", "--output", str(tmp_path / "a.docx"))
    render_site()
    taken = tmp_path / "taken.md"
    taken.write_text("mine")
    with pytest.raises(KarniCommandError, match="SITE040: .* is there already"):
        call_command("karni_site_content_export", "--md", "--output", str(taken))
    broken = tmp_path / "broken.docx"
    broken.write_bytes(b"not a zip")
    with pytest.raises(KarniCommandError, match="SITE040: .* not a review file"):
        call_command("karni_site_content_import", str(broken))


def test_the_import_prints_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import json

    render_site()
    path = tmp_path / "review.md"
    path.write_text(write_markdown(export_document()).replace("How we started", "How it began"))
    call_command("karni_site_content_import", str(path), "--dry-run", "--json")
    found = json.loads(capsys.readouterr().out)
    assert found["changes"][0]["key"] == "about.story.title"
    assert (found["dry_run"], found["applied"], found["unchanged"]) == (True, 0, 8)
