"""A review file as a Word document (``.docx``), written and read with the standard library.

A ``.docx`` is a zip of XML parts, so Karni writes and reads it with
:mod:`zipfile` and :mod:`xml.etree.ElementTree`: no document library is
needed, and none is installed for it.

How the key travels. Each block is a *content control* (``w:sdt``) whose
tag is the block's key, locked so that it cannot be deleted while its
content stays editable (``w:lock sdtLocked``). A reviewer types inside the
box and never sees or touches the key, and the word processor keeps the tag
through edits, tracked changes and saves. The key is also printed in grey
above each box, for the reviewer to know where the text is, and as a
second way back: when a tool drops the controls (some editors convert a
document and keep only its text), the grey line still names the block and
the paragraphs under it are its text. A picture's file name and alternative
text are small controls of their own inside the block's box (tagged
``picture`` and ``alt``), so a note written beside them is told apart and
reported, never taken as the alternative text.

The record of the export (per key, the digest of the text it gave) is a
custom XML part (``customXml/item1.xml``), which word processors keep
without showing it.

Reading is forgiving: tracked changes are read as accepted, deleted text is
left out, comments are reported with their block, Word's formatting is
reduced to bold, italic and links, and a picture pasted into a picture's
box is offered as its new image. Parts larger than :data:`MAX_PART` are
refused, so a crafted file cannot fill the memory.
"""

from __future__ import annotations

import io
import re
import uuid
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from importlib.resources import files
from posixpath import basename, dirname, join, normpath
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

from karni_site.review.document import (
    ALT_LABEL,
    IMAGE,
    PICTURE_LABEL,
    TEXT,
    ReadBlock,
    ReadFile,
    Recorded,
    ReviewDocument,
    ReviewFileError,
)
from karni_site.review.inline import Run, normalize

__all__ = ["MAX_PART", "read_docx", "write_docx"]

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CORE = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
RECORD_NS = "urn:karni:content-review:1"
#: The largest part read from a file, in bytes (uncompressed).
MAX_PART = 25 * 1024 * 1024
#: The style ids Karni's file uses for the key above each box and the instructions
#: (parts/styles.xml defines them).
KEY_STYLE, INTRO_STYLE = "KarniKey", "KarniIntro"
#: The tags of the small controls inside a picture's box.
PICTURE_TAG, ALT_TAG = "picture", "alt"

_KEY = re.compile(r"^[a-z0-9_][a-z0-9_-]*(\.[a-z0-9_][a-z0-9_-]*)+$")
_HYPERLINK_FIELD = re.compile(r'HYPERLINK\s+"([^"]*)"', re.I)


def _w(name: str) -> str:
    return f"{{{W}}}{name}"


# writing


def _part(name: str) -> str:
    """A part every file has the same, kept beside this module (``parts/``)."""
    return (files("karni_site.review") / "parts" / name).read_text(encoding="utf-8")


_ROOT_RELS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG}">
<Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="{CORE}" Target="docProps/core.xml"/>
</Relationships>"""

_SETTINGS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="{W}"><w:defaultTabStop w:val="720"/></w:settings>"""


def _text_run(text: str, *, bold: bool = False, italic: bool = False, link: bool = False) -> str:
    props = ""
    if link:
        props += '<w:rStyle w:val="Hyperlink"/>'
    if bold:
        props += "<w:b/>"
    if italic:
        props += "<w:i/>"
    rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
    return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _paragraph(inner: str, style: str = "") -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}{inner}</w:p>"


@dataclass
class _Writer:
    links: dict[str, str] = field(default_factory=dict)
    next_id: int = 1

    def control_id(self) -> int:
        self.next_id += 1
        return self.next_id

    def link(self, href: str) -> str:
        if href not in self.links:
            self.links[href] = f"rIdLink{len(self.links) + 1}"
        return self.links[href]

    def line(self, runs: list[Run]) -> str:
        parts: list[str] = []
        for run in runs:
            written = _text_run(run.text, bold=run.bold, italic=run.italic, link=bool(run.href))
            if run.href:
                written = f'<w:hyperlink r:id="{self.link(run.href)}">{written}</w:hyperlink>'
            parts.append(written)
        return _paragraph("".join(parts))

    def control(self, tag: str, content: str, alias: str = "") -> str:
        alias_xml = f"<w:alias w:val={quoteattr(alias)}/>" if alias else ""
        return (
            f"<w:sdt><w:sdtPr>{alias_xml}<w:tag w:val={quoteattr(tag)}/>"
            f'<w:id w:val="{self.control_id()}"/><w:lock w:val="sdtLocked"/></w:sdtPr>'
            f"<w:sdtContent>{content}</w:sdtContent></w:sdt>"
        )

    def labelled(self, label: str, tag: str, value: str) -> str:
        inner = _text_run(value)
        return _paragraph(_text_run(label + " ", bold=True) + self.control(tag, inner))


def _document_xml(document: ReviewDocument, writer: _Writer) -> str:
    body: list[str] = [_paragraph(_text_run(document.title), "Title")]
    body.extend(_paragraph(_text_run(line), INTRO_STYLE) for line in document.intro)
    for page in document.pages:
        body.append(_paragraph(_text_run(page.title), "Heading1"))
        for block in page.blocks:
            body.append(_paragraph(_text_run(block.key), KEY_STYLE))
            if block.kind == IMAGE:
                content = writer.labelled(
                    PICTURE_LABEL, PICTURE_TAG, block.picture
                ) + writer.labelled(ALT_LABEL, ALT_TAG, block.alt)
            else:
                content = "".join(writer.line(line) for line in block.lines) or _paragraph("")
            body.append(writer.control(block.key, content, alias=block.key))
    body.append(
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
        'w:header="709" w:footer="709" w:gutter="0"/></w:sectPr>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>{"".join(body)}</w:body></w:document>'
    )


def _document_rels(writer: _Writer) -> str:
    rels = [
        f'<Relationship Id="rIdStyles" Type="{REL}/styles" Target="styles.xml"/>',
        f'<Relationship Id="rIdSettings" Type="{REL}/settings" Target="settings.xml"/>',
        f'<Relationship Id="rIdRecord" Type="{REL}/customXml" Target="../customXml/item1.xml"/>',
    ]
    rels.extend(
        f'<Relationship Id="{rid}" Type="{REL}/hyperlink" Target={quoteattr(href)} '
        'TargetMode="External"/>'
        for href, rid in writer.links.items()
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<Relationships xmlns="{PKG}">{"".join(rels)}</Relationships>'
    )


def _record_xml(document: ReviewDocument) -> str:
    rows = "".join(
        f"<block key={quoteattr(block.key)} kind={quoteattr(block.kind)} "
        f"base={quoteattr(block.base)} picture={quoteattr(block.picture)}/>"
        for block in document.blocks()
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<review xmlns="{RECORD_NS}" exported={quoteattr(document.exported)}>{rows}</review>'
    )


def _core_xml(document: ReviewDocument) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
        'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{escape(document.title)}</dc:title>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{escape(document.exported)}</dcterms:created>'
        "</cp:coreProperties>"
    )


def write_docx(document: ReviewDocument) -> bytes:
    """``document`` as the bytes of a ``.docx`` file (see the module)."""
    writer = _Writer()
    body = _document_xml(document, writer)
    item_id = "{" + str(uuid.uuid4()).upper() + "}"
    parts = {
        "[Content_Types].xml": _part("content_types.xml"),
        "_rels/.rels": _ROOT_RELS,
        "docProps/core.xml": _core_xml(document),
        "word/document.xml": body,
        "word/_rels/document.xml.rels": _document_rels(writer),
        "word/styles.xml": _part("styles.xml"),
        "word/settings.xml": _SETTINGS,
        "customXml/item1.xml": _record_xml(document),
        "customXml/itemProps1.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n'
            f'<ds:datastoreItem ds:itemID="{item_id}" xmlns:ds="http://schemas.openxmlformats.org/'
            'officeDocument/2006/customXml"><ds:schemaRefs>'
            f'<ds:schemaRef ds:uri="{RECORD_NS}"/></ds:schemaRefs></ds:datastoreItem>'
        ),
        "customXml/_rels/item1.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" '
            f'Type="{REL}/customXmlProps" Target="itemProps1.xml"/></Relationships>'
        ),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0)), content)
    return buffer.getvalue()


# reading


def _on(element: ET.Element | None) -> bool:
    if element is None:
        return False
    return element.get(_w("val"), "true").lower() not in ("0", "false", "off", "none")


@dataclass
class _Piece:
    """What a paragraph holds, in order: runs, line breaks, pictures, comments."""

    kind: str  # "run", "break", "picture", "comment"
    run: Run | None = None
    inner: str = ""  # the tag of the small control it sits in, "" for none
    ref: str = ""


@dataclass
class _Field:
    instruction: str = ""
    result: bool = False
    href: str = ""


class _Package:
    """The parts of a ``.docx`` the reader needs, each read at most once and checked for size."""

    def __init__(self, data: bytes) -> None:
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise ReviewFileError("the file is not a .docx (it is not a zip archive)") from exc
        self.names = {info.filename: info for info in self.zip.infolist()}

    def read(self, name: str) -> bytes | None:
        info = self.names.get(name)
        if info is None:
            return None
        if info.file_size > MAX_PART:
            raise ReviewFileError(f"{name} is larger than {MAX_PART // (1024 * 1024)} MB")
        return self.zip.read(info)

    def xml(self, name: str) -> ET.Element | None:
        data = self.read(name)
        if data is None:
            return None
        try:
            return ET.fromstring(data)
        except ET.ParseError as exc:
            raise ReviewFileError(f"{name} is not well-formed XML ({exc})") from exc

    def relationships(self, part: str) -> dict[str, tuple[str, str]]:
        """``{id: (target, mode)}`` of a part, the target resolved against the part's folder."""
        rels = self.xml(join(dirname(part), "_rels", basename(part) + ".rels"))
        found: dict[str, tuple[str, str]] = {}
        for rel in rels if rels is not None else []:
            target, mode = rel.get("Target", ""), rel.get("TargetMode", "")
            if mode != "External":
                target = normpath(join(dirname(part), target))
            found[rel.get("Id", "")] = (target, mode)
        return found


class _Reader:
    def __init__(self, package: _Package, known: frozenset[str]) -> None:
        self.package = package
        self.known = known
        self.rels = package.relationships("word/document.xml")
        self.comments = self._comments()
        self.result = ReadFile()
        self.pending: ReadBlock | None = None
        self.pending_paragraphs: list[ET.Element] = []
        self.controls = 0

    def _comments(self) -> dict[str, str]:
        root = self.package.xml("word/comments.xml")
        found: dict[str, str] = {}
        for comment in root.iter(_w("comment")) if root is not None else []:
            text = " ".join(
                "".join(t.text or "" for t in paragraph.iter(_w("t")))
                for paragraph in comment.iter(_w("p"))
            ).strip()
            if text:
                found[comment.get(_w("id"), "")] = text
        return found

    # inline content

    def _pieces(self, element: ET.Element, inner: str = "", href: str = "") -> Iterator[_Piece]:
        fields: list[_Field] = []
        yield from self._walk(element, inner, href, fields)

    def _walk(
        self, element: ET.Element, inner: str, href: str, fields: list[_Field]
    ) -> Iterator[_Piece]:
        for child in element:
            tag = child.tag
            if tag == _w("r"):
                yield from self._run(child, inner, href, fields)
            elif tag == _w("hyperlink"):
                rid = child.get(f"{{{R}}}id", "")
                target = self.rels.get(rid, ("", ""))[0] if rid else ""
                yield from self._walk(child, inner, target, fields)
            elif tag == _w("fldSimple"):
                found = _HYPERLINK_FIELD.search(child.get(_w("instr"), ""))
                yield from self._walk(child, inner, found.group(1) if found else href, fields)
            elif tag == _w("sdt"):
                content = child.find(_w("sdtContent"))
                if content is not None:
                    yield from self._walk(content, _tag(child) or inner, href, fields)
            elif tag in (_w("ins"), _w("moveTo"), _w("smartTag"), _w("customXml"), _w("dir")):
                yield from self._walk(child, inner, href, fields)
            elif tag in (_w("commentRangeStart"), _w("commentReference")):
                yield _Piece("comment", ref=child.get(_w("id"), ""))

    def _run(
        self, run: ET.Element, inner: str, href: str, fields: list[_Field]
    ) -> Iterator[_Piece]:
        props = run.find(_w("rPr"))
        style = ""
        if props is not None and props.find(_w("rStyle")) is not None:
            style = props.find(_w("rStyle")).get(_w("val"), "")  # type: ignore[union-attr]  # checked on the line above
        bold = _on(props.find(_w("b")) if props is not None else None) or style == "Strong"
        italic = _on(props.find(_w("i")) if props is not None else None) or style == "Emphasis"
        for child in run:
            tag = child.tag
            if tag == _w("fldChar"):
                kind = child.get(_w("fldCharType"), "")
                if kind == "begin":
                    fields.append(_Field())
                elif kind == "separate" and fields:
                    fields[-1].result = True
                    found = _HYPERLINK_FIELD.search(fields[-1].instruction)
                    fields[-1].href = found.group(1) if found else ""
                elif kind == "end" and fields:
                    fields.pop()
                continue
            if fields and not fields[-1].result:
                if tag == _w("instrText"):
                    fields[-1].instruction += child.text or ""
                continue
            link = next((f.href for f in reversed(fields) if f.href), "") or href
            if tag == _w("t"):
                yield _Piece("run", Run(child.text or "", bold, italic, link), inner)
            elif tag == _w("tab"):
                yield _Piece("run", Run(" ", bold, italic, link), inner)
            elif tag == _w("noBreakHyphen"):
                yield _Piece("run", Run("-", bold, italic, link), inner)
            elif tag in (_w("br"), _w("cr")):
                yield _Piece("break", inner=inner)
            elif tag in (_w("drawing"), _w("pict"), _w("object")):
                for blip in child.iter():
                    ref = blip.get(f"{{{R}}}embed") or (
                        blip.get(f"{{{R}}}id") if blip.tag.endswith("}imagedata") else None
                    )
                    if ref:
                        yield _Piece("picture", ref=ref)
                        break
            elif tag == _w("commentReference"):
                yield _Piece("comment", ref=child.get(_w("id"), ""))

    # blocks

    def _paragraphs(self, elements: list[ET.Element]) -> list[ET.Element]:
        """Every paragraph in ``elements``, tables and nested controls opened, in order."""
        found: list[ET.Element] = []
        for element in elements:
            if element.tag == _w("p"):
                found.append(element)
            elif element.tag == _w("sdt"):
                content = element.find(_w("sdtContent"))
                found.extend(self._paragraphs(list(content) if content is not None else []))
            elif element.tag == _w("tbl"):
                found.extend(p for p in element.iter(_w("p")))
        return found

    def _block(self, key: str, elements: list[ET.Element]) -> ReadBlock:
        """A block from its content: text lines, or a picture's name, alt text and notes."""
        paragraphs = self._paragraphs(elements)
        pieces = [list(self._pieces(paragraph)) for paragraph in paragraphs]
        block = ReadBlock(key)
        flat = [piece for paragraph in pieces for piece in paragraph]
        texts = [_plain(paragraph) for paragraph in pieces]
        has_label = any(
            text.strip().startswith((PICTURE_LABEL, ALT_LABEL)) for text in texts
        ) or any(piece.inner in (PICTURE_TAG, ALT_TAG) for piece in flat)
        for piece in flat:
            if piece.kind == "comment" and piece.ref in self.comments:
                note = f"comment: {self.comments[piece.ref]}"
                if note not in block.notes:
                    block.notes.append(note)
        pictures = [piece.ref for piece in flat if piece.kind == "picture"]
        if has_label or (pictures and not any(text.strip() for text in texts)):
            block.kind = IMAGE
            self._picture(block, pieces, pictures)
            return block
        lines: list[list[Run]] = []
        for paragraph in pieces:
            lines.append([])
            for piece in paragraph:
                if piece.kind == "run" and piece.run is not None:
                    lines[-1].append(piece.run)
                elif piece.kind == "break":
                    lines.append([])
        block.lines = normalize(lines)
        if pictures:
            block.notes.append("a picture was pasted into a text block: it is not used")
        return block

    def _picture(self, block: ReadBlock, pieces: list[list[_Piece]], pictures: list[str]) -> None:
        for paragraph in pieces:
            inner: dict[str, str] = {}
            outside = ""
            for piece in paragraph:
                if piece.kind != "run" or piece.run is None:
                    continue
                if piece.inner in (PICTURE_TAG, ALT_TAG):
                    inner[piece.inner] = inner.get(piece.inner, "") + piece.run.text
                else:
                    outside += piece.run.text
            outside = " ".join(outside.split())
            for label, tag in ((PICTURE_LABEL, PICTURE_TAG), (ALT_LABEL, ALT_TAG)):
                if outside.startswith(label):
                    rest = outside[len(label) :].strip()
                    outside = ""
                    if tag not in inner:
                        inner[tag] = rest
                    elif rest:
                        block.notes.append(rest)
            if PICTURE_TAG in inner:
                block.picture = " ".join(inner[PICTURE_TAG].split())
            if ALT_TAG in inner:
                block.alt = " ".join(inner[ALT_TAG].split())
            if outside:
                block.notes.append(outside)
        if pictures:
            target = self.rels.get(pictures[0], ("", ""))
            data = self.package.read(target[0]) if target[1] != "External" else None
            if data:
                block.image = (basename(target[0]), data)

    # the body

    def _flush(self) -> None:
        if self.pending is not None:
            if self.pending_paragraphs:
                found = self._block(self.pending.key, self.pending_paragraphs)
                self.result.blocks.append(found)
            self.pending, self.pending_paragraphs = None, []

    def _note_outside(self, element: ET.Element) -> None:
        pieces = list(self._pieces(element))
        text = _plain(pieces).strip()
        if text:
            self.result.notes.append(text)
        for piece in pieces:
            if piece.kind == "comment" and piece.ref in self.comments:
                self.result.notes.append(f"comment: {self.comments[piece.ref]}")

    def _key_line(self, paragraph: ET.Element, style: str) -> str:
        text = _plain(list(self._pieces(paragraph))).strip()
        if _KEY.match(text) and (style == KEY_STYLE or text in self.known):
            return text
        return ""

    def body(self, elements: list[ET.Element]) -> None:
        for element in elements:
            if element.tag == _w("sdt"):
                key = _tag(element)
                content = element.find(_w("sdtContent"))
                children = list(content) if content is not None else []
                if key and _KEY.match(key):
                    self._flush()
                    self.controls += 1
                    self.result.blocks.append(self._block(key, children))
                else:
                    self.body(children)
            elif element.tag == _w("tbl"):
                self.body(self._paragraphs([element]))
            elif element.tag == _w("p"):
                self._paragraph(element)

    def _paragraph(self, paragraph: ET.Element) -> None:
        props = paragraph.find(_w("pPr"))
        style_element = props.find(_w("pStyle")) if props is not None else None
        style = style_element.get(_w("val"), "") if style_element is not None else ""
        heading = style.startswith(("Heading", "Title")) or (
            props is not None and props.find(_w("outlineLvl")) is not None
        )
        if style == INTRO_STYLE:
            return
        if heading:
            self._flush()
            return
        key = self._key_line(paragraph, style)
        if key:
            self._flush()
            self.pending = ReadBlock(key)
            return
        if self.pending is not None:
            self.pending_paragraphs.append(paragraph)
            return
        self._note_outside(paragraph)

    def record(self) -> None:
        for name in sorted(self.package.names):
            if not re.fullmatch(r"customXml/item\d+\.xml", name):
                continue
            root = self.package.xml(name)
            if root is None or root.tag != f"{{{RECORD_NS}}}review":
                continue
            self.result.exported = root.get("exported", "")
            self.result.record = {
                row.get("key", ""): Recorded(
                    row.get("kind", TEXT), row.get("base", ""), row.get("picture", "")
                )
                for row in root.iter(f"{{{RECORD_NS}}}block")
            }
            self.result.exported_keys = list(self.result.record)
            return


def _tag(sdt: ET.Element) -> str:
    props = sdt.find(_w("sdtPr"))
    tag = props.find(_w("tag")) if props is not None else None
    return tag.get(_w("val"), "") if tag is not None else ""


def _plain(pieces: list[_Piece]) -> str:
    return "".join(piece.run.text for piece in pieces if piece.kind == "run" and piece.run)


def read_docx(data: bytes, known: frozenset[str] | set[str] = frozenset()) -> ReadFile:
    """The blocks of a ``.docx`` review file. ``known`` are the site's keys, which let a grey
    key line written in plain text (the controls dropped) still start its block."""
    package = _Package(data)
    root = package.xml("word/document.xml")
    if root is None:
        raise ReviewFileError("the file has no word/document.xml: it is not a Word document")
    body = root.find(_w("body"))
    reader = _Reader(package, frozenset(known))
    reader.body(list(body) if body is not None else [])
    reader._flush()
    reader.record()
    return reader.result
