"""A designer's single-file site, split into the folder of pages ``karni import design`` reads.

Some designs arrive as one HTML file: every page is a ``<section
class="page" id="about">`` that a script shows when the address ends in
``#about``, and the photos are inside the file as ``data:`` URIs, either
in the markup (``<img src="data:image/jpeg;base64,...">``) or in a script's
map (``var IMGS = {team: "data:..."}`` with ``<img data-img="team">``).
:func:`split` writes the folder a multi-file design would be:

* ``index.html`` for the page shown first, and ``<id>.html`` for each other
  page, each the whole file with only its own page section, shown (the
  class the design shows a page with, ``active``), and the links of the
  menus that point to it marked current, as the design's script marked them;
* links to a page (``href="#about"``) as links to its file, and a link to
  an element of another page (``#team``) as ``about.html#team``;
* each page's ``<title>`` and ``<meta name="description">`` from the maps
  the design's script sets them from (``document.title = "Name | " +
  titles[id]``), else the menu's link text and the page's first paragraph;
* the photos as files under ``img/`` (one file per distinct image), named
  from the script's key or the image's ``alt`` text;
* every ``<style>`` as ``css/site.css``, and the inline scripts as
  ``js/site.js`` without the part that switched pages on the ``#hash``,
  and with each top-level statement that reaches for an element of one
  page guarded, so it runs on the page that has the element.

The split is written to the project's ``design/`` folder, with a record
(``design/.karni-split.json``) of the files it wrote, so the next split of
a new version of the file replaces them. The rest of the import reads that
folder as any other design.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from html import escape, unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

from karni_cli.design import script
from karni_cli.design.parse import Document, Node, attributes, collapse, parse
from karni_cli.design.rewrite import page_route

__all__ = [
    "RECORD",
    "Split",
    "SplitError",
    "folder_for",
    "is_single_file",
    "split",
    "split_into",
]

#: The record of a split, inside the folder it wrote (a hidden file: never a design file).
RECORD: Final = ".karni-split.json"
_DATA_URI = re.compile(
    r"data:(?P<mime>image/[\w.+-]+);base64,(?P<data>[A-Za-z0-9+/=\s]+)", re.IGNORECASE
)
_CSS_DATA_URL = re.compile(
    r"""url\(\s*(?P<q>["']?)(?P<uri>data:image/[\w.+-]+;base64,[A-Za-z0-9+/=\s]+)(?P=q)\s*\)""",
    re.IGNORECASE,
)
_EXTENSIONS: Final = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/pjpeg": "jpg",
    "image/png": "png",
    "image/gif": "gif",
    "image/webp": "webp",
    "image/avif": "avif",
    "image/svg+xml": "svg",
    "image/x-icon": "ico",
    "image/vnd.microsoft.icon": "ico",
}
_SCRIPT_TYPES: Final = frozenset({"", "text/javascript", "application/javascript"})
_LOOKUP = re.compile(r"getElementById|querySelector")
_NAME = re.compile(r"[^a-z0-9]+")


class SplitError(ValueError):
    """The file is not a single-file site the split can read."""


@dataclass
class Split:
    """What :func:`split` wrote."""

    folder: Path
    #: (section id, file) for every page, the first page first.
    pages: list[tuple[str, str]] = field(default_factory=list)
    #: The image files written under ``img/``.
    images: list[str] = field(default_factory=list)
    #: Every file written, relative to the folder.
    files: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def summary(self, label: str) -> str:
        """One line for the command's output."""
        parts = [f"{len(self.pages)} pages", f"{len(self.images)} images"]
        if "css/site.css" in self.files:
            parts.append("css/site.css")
        if "js/site.js" in self.files:
            parts.append("js/site.js")
        return f"split    the single-file design into {label}/ ({', '.join(parts)})"


@dataclass
class _Page:
    node: Node
    id: str
    file: str = ""
    title: str = ""
    description: str = ""


def _page_sections(doc: Document, text: str) -> list[_Page]:
    """The elements the design's pages are: two or more siblings with class ``page`` and an id."""
    by_parent: dict[int, list[Node]] = {}
    for node in doc.root.iter_elements():
        if "page" in node.classes(text) and node.attr(text, "id"):
            parent = node.parent
            by_parent.setdefault(parent.start if parent is not None else -1, []).append(node)
    best = max(by_parent.values(), key=len, default=[])
    if len(best) < 2:
        return []
    return [_Page(node, str(node.attr(text, "id"))) for node in best]


def is_single_file(path: Path) -> bool:
    """Whether ``path`` is an HTML file whose pages are sections switched by the ``#hash``."""
    if not path.is_file() or path.suffix.lower() not in (".html", ".htm"):
        return False
    text = _read(path)
    return bool(_page_sections(parse(text), text)) and _has_router(text)


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8-sig", errors="surrogateescape")


def _has_router(text: str) -> bool:
    return "location.hash" in text or "hashchange" in text


# the scripts


@dataclass
class _Scripts:
    """The design's inline scripts, read once."""

    nodes: list[Node] = field(default_factory=list)
    #: The script's text, per node start.
    texts: dict[int, str] = field(default_factory=dict)
    tokens: dict[int, list[script.Token]] = field(default_factory=dict)
    #: key -> (mime, bytes) of the images a script holds in a map.
    image_map: dict[str, tuple[str, bytes]] = field(default_factory=dict)
    #: The scripts that only load those images (dropped).
    loaders: set[int] = field(default_factory=set)
    #: The attributes an ``<img>`` names its image's key in (``data-img``).
    key_attributes: set[str] = field(default_factory=set)


def _read_scripts(doc: Document, text: str) -> _Scripts:
    found = _Scripts()
    for node in doc.root.find_all("script"):
        kind = (node.attr(text, "type") or "").strip().lower()
        if node.attr(text, "src") is not None or kind not in _SCRIPT_TYPES:
            continue
        start, end = node.inner
        body = text[start:end]
        found.nodes.append(node)
        found.texts[node.start] = body
        tokens = script.tokenize(body)
        found.tokens[node.start] = tokens
        images = _image_map(body, tokens)
        if images:
            found.image_map.update(images)
            found.loaders.add(node.start)
            found.key_attributes.update(re.findall(r"getAttribute\(\s*['\"]([\w-]+)['\"]", body))
            found.key_attributes.update(re.findall(r"\[\s*([\w-]+)\s*\]", body))
    return found


def _image_map(body: str, tokens: list[script.Token]) -> dict[str, tuple[str, bytes]]:
    images: dict[str, tuple[str, bytes]] = {}
    for _start, _end, values, _variable in script.string_maps(tokens):
        decoded = {key: _decode(value) for key, value in values.items()}
        if decoded and all(item is not None for item in decoded.values()):
            images.update({key: item for key, item in decoded.items() if item is not None})
    return images


def _decode(value: str) -> tuple[str, bytes] | None:
    match = _DATA_URI.fullmatch(value.strip())
    if match is None:
        return None
    try:
        data = base64.b64decode(re.sub(r"\s+", "", match.group("data")), validate=True)
    except (binascii.Error, ValueError):
        return None
    return match.group("mime").lower(), data


class _Images:
    """The image files of the split: one per distinct content, named once."""

    def __init__(self) -> None:
        self.by_hash: dict[str, str] = {}
        self.files: dict[str, bytes] = {}

    def add(self, mime: str, data: bytes, name: str) -> str:
        digest = hashlib.sha256(data).hexdigest()
        if digest in self.by_hash:
            return self.by_hash[digest]
        extension = _EXTENSIONS.get(mime, mime.rsplit("/", 1)[-1].split("+")[0] or "img")
        base = _NAME.sub("-", name.lower()).strip("-")[:40].strip("-") or "image"
        path, counter = f"img/{base}.{extension}", 2
        while path in self.files:
            path = f"img/{base}-{counter}.{extension}"
            counter += 1
        self.by_hash[digest] = path
        self.files[path] = data
        return path

    def uri(self, value: str, name: str) -> str | None:
        decoded = _decode(value)
        return self.add(*decoded, name) if decoded is not None else None


# the router's maps


def _router_maps(scripts: _Scripts, ids: set[str]) -> tuple[dict[str, str], dict[str, str]]:
    """The titles and descriptions the design's script gives each page, by page id."""
    titles: dict[str, str] = {}
    descriptions: dict[str, str] = {}
    for start, body in scripts.texts.items():
        tokens = scripts.tokens[start]
        maps = [
            entry
            for entry in script.string_maps(tokens)
            if len(set(entry[2]) & ids) >= 2 and start not in scripts.loaders
        ]
        if not maps:
            continue
        by_variable = {variable: values for _s, _e, values, variable in maps if variable}
        used: list[dict[str, str]] = []
        for statement in script.statements(tokens):
            used += _read_title_statement(body, statement, maps, by_variable, titles)
        others = [entry for entry in maps if not any(entry[2] is table for table in used)]
        named = [entry for entry in others if "desc" in entry[3].lower()]
        for _start, _end, values, _variable in named or [
            entry
            for entry in others
            if _statement_mentions(body, tokens, entry[0], entry[1], "description")
        ]:
            for key, value in values.items():
                descriptions.setdefault(key, value)
    return titles, descriptions


def _read_title_statement(
    body: str,
    statement: script.Statement,
    maps: list[tuple[int, int, dict[str, str], str]],
    by_variable: dict[str, dict[str, str]],
    titles: dict[str, str],
) -> list[dict[str, str]]:
    """``document.title = "Name | " + titles[id]`` anywhere in a statement: each page's title.

    Returns the maps the titles came from.
    """
    used: list[dict[str, str]] = []
    source = body[statement.start : statement.end]
    for match in re.finditer(r"document\.title\s*=", source):
        expression_start = statement.start + match.end()
        parts: list[str | dict[str, str]] = []
        depth = 0
        current: list[script.Token] = []
        for token in script.tokenize(body[expression_start : statement.end]):
            if not token.significant:
                continue
            if token.text in ("(", "[", "{"):
                depth += 1
            elif token.text in (")", "]", "}"):
                depth -= 1
            if depth < 0 or (depth == 0 and token.text in (";", ",")):
                break
            if depth == 0 and token.text == "+":
                parts.append(_title_part(current, expression_start, maps, by_variable))
                current = []
                continue
            current.append(token)
        parts.append(_title_part(current, expression_start, maps, by_variable))
        tables = [part for part in parts if isinstance(part, dict)]
        if len(tables) != 1 or any(part == "" for part in parts):
            continue
        table = tables[0]
        used.append(table)
        for key, value in table.items():
            titles.setdefault(
                key, "".join(value if isinstance(part, dict) else part for part in parts)
            )
    return used


def _title_part(
    tokens: list[script.Token],
    offset: int,
    maps: list[tuple[int, int, dict[str, str], str]],
    by_variable: dict[str, dict[str, str]],
) -> str | dict[str, str]:
    """One ``+`` operand: a string's value, or the map it looks the page up in (``""``: unknown)."""
    if len(tokens) == 1 and tokens[0].kind == "string":
        return script.string_value(tokens[0].text) or ""
    names = [token.text for token in tokens if token.kind == "ident"]
    if names and names[0] in by_variable:
        return by_variable[names[0]]
    if tokens:
        start, end = offset + tokens[0].start, offset + tokens[-1].end
        for map_start, map_end, values, _variable in maps:
            if start <= map_start and map_end <= end:
                return values
    return ""


def _statement_mentions(
    body: str, tokens: list[script.Token], start: int, end: int, word: str
) -> bool:
    for statement in script.statements(tokens):
        if statement.start <= start and end <= statement.end:
            return word in body[statement.start : statement.end]
    return False


# the site's script


def _site_script(scripts: _Scripts, shared_ids: set[str], pages: dict[str, str]) -> tuple[str, int]:
    """The inline scripts as one file: no page switching, guarded lookups. And the guards made."""
    pieces: list[str] = []
    guarded = 0
    for node in scripts.nodes:
        if node.start in scripts.loaders:
            continue
        body = scripts.texts[node.start]
        tokens = scripts.tokens[node.start]
        routers = _routers(body, tokens)
        edits: list[tuple[int, int, str]] = []
        for statement in script.statements(tokens):
            source = body[statement.start : statement.end]
            if _registers_router(source, routers) or _calls_router(statement, routers):
                edits.append((statement.start, statement.end, ""))
                continue
            guard = _guard(statement, shared_ids)
            if guard:
                edits.append((statement.start, statement.start, f"if ({guard}) "))
                guarded += 1
        out = body
        for start, end, value in sorted(edits, reverse=True):
            out = out[:start] + value + out[end:]
        out = _script_links(out, pages)
        if out.strip():
            pieces.append(out.strip("\n"))
    return ("\n\n".join(pieces) + "\n") if pieces else "", guarded


def _routers(body: str, tokens: list[script.Token]) -> set[str]:
    """The functions the design switches pages with: registered for ``hashchange``."""
    names = set(
        re.findall(r"addEventListener\(\s*['\"]hashchange['\"]\s*,\s*([A-Za-z_$][\w$]*)", body)
    )
    names |= set(re.findall(r"onhashchange\s*=\s*([A-Za-z_$][\w$]*)", body))
    return names


def _registers_router(source: str, routers: set[str]) -> bool:
    if re.match(r"\s*(?:window\.)?onhashchange\s*=", source):
        return True
    return bool(re.match(r"\s*(?:window\.)?addEventListener\(\s*['\"]hashchange['\"]", source))


def _calls_router(statement: script.Statement, routers: set[str]) -> bool:
    texts = [token.text for token in statement.tokens]
    if texts and texts[-1] == ";":
        texts = texts[:-1]
    return len(texts) == 3 and texts[0] in routers and texts[1:] == ["(", ")"]


def _guard(statement: script.Statement, shared_ids: set[str]) -> str:
    """The condition a top-level statement needs: the elements it reaches for directly exist.

    On one page of a single-file site every element exists. Split, a
    statement such as ``document.querySelector("[role=tablist]").addEventListener(...)``
    would stop the script on the pages without the element. An element of
    the shared header or footer is on every page and needs no guard.
    """
    if statement.first in ("function", "class", "let", "const", "if", "async"):
        return ""
    tokens = statement.tokens
    conditions: list[str] = []
    depth = 0
    for index, token in enumerate(tokens):
        if token.text == "{":
            depth += 1
        elif token.text == "}":
            depth -= 1
        if depth or token.text != "document" or index + 5 >= len(tokens):
            continue
        dot, method, open_, argument, close, after = tokens[index + 1 : index + 7]
        if (
            dot.text != "."
            or not _LOOKUP.fullmatch(method.text)
            or open_.text != "("
            or argument.kind != "string"
            or close.text != ")"
            or after.text not in (".", "[")
        ):
            continue
        value = script.string_value(argument.text) or ""
        if method.text == "getElementById" and value in shared_ids:
            continue
        condition = f"document.{method.text}({argument.text})"
        if condition not in conditions:
            conditions.append(condition)
    return " && ".join(conditions)


def _script_links(body: str, pages: dict[str, str]) -> str:
    """``href="#about"`` inside a script's strings: the page's address on the site."""

    def replace(match: re.Match[str]) -> str:
        target = pages.get(match.group("id"))
        if target is None:
            return match.group(0)
        route = page_route(target)
        return f"href={match.group('q')}/{route}{match.group('q')}"

    return re.sub(r"href=(?P<q>\\?[\"'])#(?P<id>[\w-]+)(?P=q)", replace, body)


# the markup


def _shown_class(pages: list[_Page], text: str, css: str) -> str:
    """The class that shows a page: the first page's other class, else the CSS's ``.page.x``."""
    for page in pages:
        extra = [name for name in page.node.classes(text) if name != "page"]
        if extra:
            return extra[0]
    match = re.search(r"\.page\.([\w-]+)\s*\{[^}]*display\s*:\s*(?!none)", css)
    return match.group(1) if match else ""


def _first_page(pages: list[_Page], text: str, shown: str) -> _Page:
    for page in pages:
        if shown and shown in page.node.classes(text):
            return page
    for page in pages:
        if page.id == "home":
            return page
    return pages[0]


def _file_names(pages: list[_Page], first: _Page) -> None:
    taken = {"index"}
    first.file = "index.html"
    for page in pages:
        if page is first:
            continue
        base = _NAME.sub("-", page.id.lower()).strip("-") or "page"
        name, counter = base, 2
        while name in taken:
            name = f"{base}-{counter}"
            counter += 1
        taken.add(name)
        page.file = f"{name}.html"


def _inside(node: Node, spans: Iterable[Node]) -> Node | None:
    for span in spans:
        if span.start <= node.start and node.end <= span.end:
            return span
    return None


def _set_attribute(tag: str, name: str, value: str | None) -> str:
    """The start tag ``tag`` with ``name`` set to ``value`` (``None`` removes it)."""
    for attr in attributes(tag):
        if attr.name != name:
            continue
        if attr.value_end is not None:
            stop = attr.value_end + (1 if attr.quote else 0)
        else:
            stop = attr.name_end
        if value is None:
            return tag[: attr.name_start].rstrip() + tag[stop:]
        return tag[: attr.name_start] + f'{name}="{escape(value)}"' + tag[stop:]
    if value is None:
        return tag
    point = len(tag) - (2 if tag.endswith("/>") else 1)
    return tag[:point].rstrip() + f' {name}="{escape(value)}"' + tag[point:]


def _classes(tag: str) -> list[str]:
    for attr in attributes(tag):
        if attr.name == "class":
            return (unescape(attr.value or "")).split()
    return []


def _site_name(title: str) -> tuple[str, str]:
    """``("Name", " | ")`` from a title like ``Name | Welcome``, or ``(title, "")``."""
    for separator in (" | ", " – ", " — ", " - ", " · "):
        if separator in title:
            return title.split(separator, 1)[0].strip(), separator
    return title.strip(), ""


def _first_paragraph(node: Node, text: str) -> str:
    for p in node.find_all("p"):
        words = collapse(unescape(p.plain_text(text)))
        if len(words) >= 40:
            return _shorten(words, 160)
    return ""


def _shorten(words: str, limit: int) -> str:
    if len(words) <= limit:
        return words
    sentences = re.split(r"(?<=[.!?])\s+", words)
    kept = ""
    for sentence in sentences:
        if len(kept) + len(sentence) + 1 > limit:
            break
        kept = f"{kept} {sentence}".strip()
    if kept:
        return kept
    cut = words[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


def _nav_texts(doc: Document, text: str, pages: dict[str, _Page]) -> dict[str, str]:
    """The text of the first menu link to each page (``About us`` for ``#about``)."""
    found: dict[str, str] = {}
    for nav in doc.root.find_all("nav"):
        for a in nav.find_all("a"):
            href = (a.attr(text, "href") or "").strip()
            label = collapse(unescape(a.plain_text(text)))
            if href.startswith("#") and href[1:] in pages and label:
                found.setdefault(href[1:], label)
    return found


def split(source: Path, target: Path) -> Split:
    """Split the single-file design ``source`` into the folder ``target`` (see the module).

    Replaces the files an earlier split wrote there, and nothing else.

    :raises SplitError: ``source`` has no page sections, or ``target`` holds
        files an earlier split did not write.
    """
    text = _read(source)
    doc = parse(text)
    pages = _page_sections(doc, text)
    if not pages:
        raise SplitError(
            f"{source.name} has no pages to split: a single-file design has two or more "
            'sibling elements with class "page" and an id (<section class="page" id="about">). '
            "Pass the folder of a multi-page design instead."
        )
    files, result = _plan(source, text, doc, pages)
    _write(target, files, source)
    result.folder = target
    result.files = sorted(files)
    result.images = sorted(path for path in files if path.startswith("img/"))
    return result


def _plan(
    source: Path, text: str, doc: Document, pages: list[_Page]
) -> tuple[dict[str, bytes], Split]:
    result = Split(Path())
    scripts = _read_scripts(doc, text)
    images = _Images()
    style_nodes = [
        node
        for node in doc.root.find_all("style")
        if not any(parent.tag == "noscript" for parent in _ancestors(node))
    ]
    css = "\n".join(text[n.inner[0] : n.inner[1]].strip("\n") for n in style_nodes)
    shown = _shown_class(pages, text, css)
    first = _first_page(pages, text, shown)
    pages = [first, *[page for page in pages if page is not first]]
    _file_names(pages, first)
    by_id = {page.id: page for page in pages}
    sections = [page.node for page in pages]
    # Where each element id lives: a page's section, or the shared header and footer.
    owner: dict[str, str] = {}
    shared_ids: set[str] = set()
    for node in doc.root.iter_elements():
        element_id = node.attr(text, "id")
        if not element_id:
            continue
        section = _inside(node, sections)
        if section is None:
            shared_ids.add(element_id)
        else:
            owner[element_id] = str(section.attr(text, "id"))
    for page in pages:
        owner[page.id] = page.id
    targets = {page.id: page.file for page in pages}

    # titles and descriptions
    titles, descriptions = _router_maps(scripts, set(by_id))
    head_title = doc.root.find("title")
    file_title = collapse(unescape(head_title.inner_text(text))) if head_title is not None else ""
    site, separator = _site_name(file_title)
    labels = _nav_texts(doc, text, by_id)
    description_meta = next(
        (
            meta
            for meta in doc.root.find_all("meta")
            if (meta.attr(text, "name") or "").strip().lower() == "description"
        ),
        None,
    )
    file_description = (
        collapse(unescape(description_meta.attr(text, "content") or ""))
        if description_meta is not None
        else ""
    )
    derived: list[str] = []
    for page in pages:
        page.title = titles.get(page.id) or (
            file_title
            if page is first
            else f"{site}{separator or ' | '}{labels.get(page.id) or page.id.replace('-', ' ').title()}"
        )
        page.description = descriptions.get(page.id) or (
            file_description if page is first and file_description else ""
        )
        if not page.description:
            page.description = _first_paragraph(page.node, text)
            if page.description:
                derived.append(page.file)
    if not titles:
        result.notes.append(
            "titles: the design's script names none, so each page's title is the site's name "
            "and the menu's link to it"
        )
    if derived:
        result.notes.append(
            "descriptions: from the first paragraph of " + ", ".join(derived) + " (the design "
            "gives none)"
        )

    # the edits every page shares
    common: list[tuple[int, int, str]] = []
    stylesheet_at = style_nodes[0] if style_nodes else None
    for node in style_nodes:
        replacement = '<link rel="stylesheet" href="css/site.css">' if node is stylesheet_at else ""
        common.append((node.start, node.end, replacement))
    for node in doc.root.find_all("noscript"):
        inner = text[node.inner[0] : node.inner[1]]
        if re.search(r"\.page\b", inner):
            common.append((node.start, node.end, ""))  # it showed every page without the script
    site_js, guarded = _site_script(scripts, shared_ids, targets)
    kept_scripts = list(scripts.nodes)
    last_script = kept_scripts[-1] if kept_scripts else None
    for node in kept_scripts:
        replacement = (
            '<script src="js/site.js"></script>' if node is last_script and site_js else ""
        )
        common.append((node.start, node.end, replacement))
    if guarded:
        result.notes.append(
            f"js/site.js: {guarded} statement(s) that reach for an element of one page run "
            "only where the element is"
        )
    script_spans = [*kept_scripts, *style_nodes]
    tag_edits: dict[int, str] = {}
    alt_counter = 0
    for node in doc.root.iter_elements():
        if node.tag in ("script", "style") or _inside(node, script_spans) is not None:
            continue
        tag = node.tag_text(text)
        new = tag
        for attr in attributes(tag):
            value = unescape(attr.value or "") if attr.value is not None else None
            if value is None:
                continue
            if attr.name in scripts.key_attributes and value in scripts.image_map:
                mime, data = scripts.image_map[value]
                new = _set_attribute(new, attr.name, None)
                new = _set_attribute(new, "src", images.add(mime, data, value))
            elif value.lower().startswith("data:image/") and attr.name in (
                "src",
                "href",
                "poster",
                "content",
            ):
                alt_counter += 1
                name = node.attr(text, "alt") or f"image-{alt_counter}"
                path = images.uri(value, " ".join(name.split()[:4]))
                if path is not None:
                    new = _set_attribute(new, attr.name, path)
            elif attr.name == "style" and "data:image/" in value:
                styled = _css_images(value, images, "")
                if styled != value:
                    new = _set_attribute(new, "style", styled)
        if new != tag:
            tag_edits[node.start] = new
    if not scripts.key_attributes and scripts.image_map:
        # The loader names no attribute: any data-* attribute of an <img> holding a key.
        for node in doc.root.find_all("img"):
            tag = tag_edits.get(node.start, node.tag_text(text))
            for attr in attributes(tag):
                value = unescape(attr.value or "")
                if attr.name.startswith("data-") and value in scripts.image_map:
                    mime, data = scripts.image_map[value]
                    tag = _set_attribute(tag, attr.name, None)
                    tag = _set_attribute(tag, "src", images.add(mime, data, value))
                    tag_edits[node.start] = tag
                    break
    css = _css_images(css, images, "../")

    files: dict[str, bytes] = {}
    if style_nodes:
        files["css/site.css"] = (css.strip("\n") + "\n").encode("utf-8")
    if site_js:
        files["js/site.js"] = site_js.encode("utf-8")
    for page in pages:
        files[page.file] = _page_text(
            text, doc, page, pages, common, tag_edits, targets, owner, shown, scripts
        ).encode("utf-8", errors="surrogateescape")
    for path, data in images.files.items():
        files[path] = data
    result.pages = [(page.id, page.file) for page in pages]
    if scripts.loaders:
        result.notes.append(
            f"images: {len(scripts.image_map)} from the script's map, written under img/, and "
            "the script that loaded them is gone"
        )
    return files, result


def _ancestors(node: Node) -> Iterable[Node]:
    parent = node.parent
    while parent is not None:
        yield parent
        parent = parent.parent


def _css_images(css: str, images: _Images, prefix: str) -> str:
    """``url(data:image/...;base64,...)`` in CSS as ``url(<prefix>img/<file>)``."""

    def replace(match: re.Match[str]) -> str:
        path = images.uri(match.group("uri"), "background")
        if path is None:
            return match.group(0)
        return f"url({prefix}{path})"

    return _CSS_DATA_URL.sub(replace, css)


def _page_text(
    text: str,
    doc: Document,
    page: _Page,
    pages: list[_Page],
    common: list[tuple[int, int, str]],
    tag_edits: dict[int, str],
    targets: dict[str, str],
    owner: dict[str, str],
    shown: str,
    scripts: _Scripts,
) -> str:
    """One page's file: the shared edits, the other pages gone, links and markers for this page."""
    removed = [other.node for other in pages if other is not page]
    edits: list[tuple[int, int, str]] = [(n.start, n.end, "") for n in removed]
    edits += [edit for edit in common if _inside_span(edit, removed) is None]
    sections = [other.node for other in pages]
    for node in doc.root.iter_elements():
        if _inside(node, removed) is not None or node.tag in ("script", "style"):
            continue
        tag = tag_edits.get(node.start, node.tag_text(text))
        new = tag
        href = node.attr(text, "href")
        if node.tag in ("a", "area") and href is not None:
            new = _link(new, unescape(href).strip(), page, targets, owner)
            in_nav = any(parent.tag == "nav" for parent in _ancestors(node))
            if in_nav and _inside(node, sections) is None:
                new = _current(new, unescape(href).strip(), page, shown)
        if node is page.node and shown:
            classes = _classes(new)
            if shown not in classes:
                new = _set_attribute(new, "class", " ".join([*classes, shown]))
        if node.tag == "title":
            edits.append((node.inner[0], node.inner[1], escape(page.title, quote=False)))
        if node.tag == "meta" and (node.attr(text, "name") or "").strip().lower() == "description":
            new = _set_attribute(new, "content", page.description)
        if new != node.tag_text(text):
            edits.append((node.start, node.start + len(node.tag_text(text)), new))
    if (
        doc.root.find("title") is not None
        and not any(
            (m.attr(text, "name") or "").strip().lower() == "description"
            for m in doc.root.find_all("meta")
        )
        and page.description
    ):
        title = doc.root.find("title")
        assert title is not None
        edits.append(
            (
                title.end,
                title.end,
                f'\n<meta name="description" content="{escape(page.description)}">',
            )
        )
    out = text
    for start, end, value in sorted(edits, key=lambda edit: (edit[0], edit[1]), reverse=True):
        out = out[:start] + value + out[end:]
    return out


def _inside_span(edit: tuple[int, int, str], spans: list[Node]) -> Node | None:
    for span in spans:
        if span.start <= edit[0] and edit[1] <= span.end:
            return span
    return None


def _link(tag: str, href: str, page: _Page, targets: dict[str, str], owner: dict[str, str]) -> str:
    """A ``#hash`` link as the page that has it: ``about.html``, ``about.html#team``, ``#team``."""
    if not href.startswith("#") or len(href) < 2:
        return tag
    target = href[1:]
    if target in targets:
        return _set_attribute(tag, "href", targets[target])
    holder = owner.get(target)
    if holder is None or holder == page.id:
        return tag
    return _set_attribute(tag, "href", f"{targets[holder]}#{target}")


def _current(tag: str, href: str, page: _Page, shown: str) -> str:
    """A menu link marked current on the page it links to, as the design's script marked it."""
    linked = href[1:] if href.startswith("#") else ""
    is_current = linked == page.id
    if shown:
        classes = [name for name in _classes(tag) if name != shown]
        if is_current:
            classes.append(shown)
        current = _classes(tag)
        if classes != current:
            tag = _set_attribute(tag, "class", " ".join(classes) if classes else None)
    return _set_attribute(tag, "aria-current", "page" if is_current else None)


def _write(target: Path, files: dict[str, bytes], source: Path) -> None:
    record_path = target / RECORD
    previous: list[str] = []
    if record_path.is_file():
        try:
            previous = list(json.loads(record_path.read_text(encoding="utf-8")).get("files", []))
        except (OSError, json.JSONDecodeError, AttributeError):
            previous = []
    elif target.exists() and any(not path.name.startswith(".") for path in target.iterdir()):
        raise SplitError(
            f"{target} holds files of its own, and the split of {source.name} would mix with "
            f"them. Move them away, or import the single file from another project folder."
        )
    for rel in previous:
        old = target / rel
        if rel not in files and old.is_file() and old.resolve().is_relative_to(target.resolve()):
            old.unlink()
    for rel, data in files.items():
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.is_file() or path.read_bytes() != data:
            path.write_bytes(data)
    record = {
        "source": source.name,
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "files": sorted(files),
    }
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def split_into(source: Path, project: Path) -> Split:
    """Split ``source`` into ``<project>/design`` (the folder ``karni import design`` reads)."""
    folder = project / "design"
    if source.resolve().is_relative_to(folder.resolve()):
        raise SplitError(
            f"{source} is inside {folder}, where its pages would be written. Move the file "
            "out of design/ first."
        )
    return split(source, folder)


@contextmanager
def folder_for(
    path: Path, project: Path, *, write: bool = True
) -> Iterator[tuple[Path, Split | None]]:
    """The design folder for ``path``: the folder itself, or a single file split.

    A single file is split into ``<project>/design``, or into a temporary
    folder with ``write=False`` (``--diff`` and ``--dry-run`` write nothing).

    :raises SplitError: ``path`` is a file that is not a single-file site.
    """
    if not path.is_file():
        yield path, None
        return
    if not is_single_file(path):
        raise SplitError(
            f"{path} is a single page, not a single-file site (pages as sibling elements with "
            'class "page" and an id, shown by a script that reads location.hash). Pass the '
            "folder that holds the design's pages."
        )
    if write:
        yield project / "design", split_into(path, project)
        return
    with TemporaryDirectory(prefix="karni-split-") as folder:
        yield Path(folder), split(path, Path(folder))
