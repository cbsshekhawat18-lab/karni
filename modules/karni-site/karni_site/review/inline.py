"""A block's text as lines of runs: what a review file holds, and the HTML it gives back.

A text block's HTML keeps a few inline elements (``KARNI_SITE_INLINE_TAGS``).
A review file carries the same text as *runs*: a stretch of text that is
bold, italic, a link, or plain. Line breaks part the lines. The highlight
element travels as its marker (``==words==``), the convention the admin's
text field uses (:func:`karni_site.sanitize.to_editing`), so a reviewer
sees and types the same thing in the file and in the admin.

:func:`lines_from_html` reads a block's HTML into lines, :func:`to_html`
writes lines back as HTML, and :func:`canonical` is the two together: the
form two texts are compared in, so a file read back unchanged equals the
site's text even when the site wrote ``<b>`` where the file says bold.

Everything else in the HTML (a ``<span class>``, a ``<sup>``) cannot travel
through the file. Its text does, and :attr:`Lines.lossy` says that the
markup would be lost when the block takes the file's text (``SITE046``).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser

from karni_site.sanitize import (
    DROP_CONTENT,
    allowed_tags,
    apply_highlight,
    escape_marks,
    highlight,
)

__all__ = [
    "Lines",
    "Run",
    "canonical",
    "digest",
    "lines_from_html",
    "normalize",
    "preferred_tags",
    "to_html",
]

#: HTML whitespace. Not ``\s``: a no-break space is text, and stays.
_SPACE = re.compile(r"[ \t\n\r\f]+")
_BOLD = ("strong", "b")
_ITALIC = ("em", "i")
#: The attributes of a link that travel through the file.
_LINK_KEPT = frozenset({"href", "title", "target", "rel"})


@dataclass(frozen=True)
class Run:
    """A stretch of text with one formatting: bold, italic, a link (``href``) or none."""

    text: str
    bold: bool = False
    italic: bool = False
    href: str = ""

    def same_format(self, other: Run) -> bool:
        return (self.bold, self.italic, self.href) == (other.bold, other.italic, other.href)


@dataclass
class Lines:
    """A block's text: its lines of runs, and whether reading it dropped markup."""

    lines: list[list[Run]] = field(default_factory=list)
    #: Markup the file cannot carry was in the HTML (its text was kept).
    lossy: bool = False

    @property
    def text(self) -> str:
        """The plain text, lines parted by new lines."""
        return "\n".join("".join(run.text for run in line) for line in self.lines)


def preferred_tags(html: str = "") -> tuple[str, str]:
    """The bold and italic elements a block's new HTML uses: the ones it used, else allowed ones."""
    allowed = allowed_tags()
    found = re.findall(r"<\s*(strong|b|em|i)\b", html or "", flags=re.I)
    bold = next((tag.lower() for tag in found if tag.lower() in _BOLD), "")
    italic = next((tag.lower() for tag in found if tag.lower() in _ITALIC), "")
    bold = bold or next((tag for tag in _BOLD if tag in allowed), "strong")
    italic = italic or next((tag for tag in _ITALIC if tag in allowed), "em")
    return bold, italic


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        mark = highlight()
        self.marker = mark.marker if mark.tag else ""
        self.mark_tag = mark.tag
        self.mark_class = mark.css_class
        self.lines: list[list[Run]] = [[]]
        self.bold = 0
        self.italic = 0
        self.links: list[str] = []
        self.open_marks: list[bool] = []
        self.skipping = ""
        self.depth = 0
        self.lossy = False

    def _add(self, text: str) -> None:
        if not text:
            return
        run = Run(text, self.bold > 0, self.italic > 0, self.links[-1] if self.links else "")
        self.lines[-1].append(run)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.skipping:
            self.depth += tag == self.skipping
            return
        if tag in DROP_CONTENT:
            self.skipping, self.depth, self.lossy = tag, 1, True
            return
        names = {name.lower(): value or "" for name, value in attrs}
        if tag == "br":
            self.lines.append([])
        elif tag in _BOLD:
            self.bold += 1
        elif tag in _ITALIC:
            self.italic += 1
        elif tag == "a":
            self.links.append(names.get("href", ""))
            self.lossy = self.lossy or bool(set(names) - _LINK_KEPT)
        elif self.marker and tag == self.mark_tag and self._is_mark(names):
            self.open_marks.append(True)
            self._add(self.marker)
        else:
            if self.marker and tag == self.mark_tag:
                self.open_marks.append(False)
            self.lossy = True

    def _is_mark(self, names: dict[str, str]) -> bool:
        if not self.mark_class:
            return "class" not in names
        return names.get("class", "").split() == [self.mark_class]

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br" and not self.skipping:
            self.lines.append([])
            return
        self.handle_starttag(tag, attrs)
        if tag not in ("br",):
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self.skipping:
            if tag == self.skipping:
                self.depth -= 1
                if self.depth == 0:
                    self.skipping = ""
            return
        if tag in _BOLD:
            self.bold = max(0, self.bold - 1)
        elif tag in _ITALIC:
            self.italic = max(0, self.italic - 1)
        elif tag == "a":
            if self.links:
                self.links.pop()
        elif self.marker and tag == self.mark_tag and self.open_marks:
            if self.open_marks.pop():
                self._add(self.marker)

    def handle_data(self, data: str) -> None:
        if not self.skipping:
            self._add(escape_marks(data, self.marker))


def _split_spaces(run: Run) -> list[Run]:
    """A formatted run with its outer spaces as plain runs: a bold space reads as a space."""
    text = _SPACE.sub(" ", run.text)
    if not (run.bold or run.italic or run.href):
        return [Run(text)]
    core = text.strip(" ")
    if not core:
        return [Run(text)]
    found = [Run(" ")] if text.startswith(" ") else []
    found.append(Run(core, run.bold, run.italic, run.href))
    if text.endswith(" "):
        found.append(Run(" "))
    return found


def _merge(line: list[Run]) -> list[Run]:
    """Neighbouring runs of one format joined, whitespace collapsed, the ends trimmed."""
    merged: list[Run] = []
    for piece in line:
        for run in _split_spaces(piece):
            text = run.text
            ends_in_space = bool(merged) and merged[-1].text.endswith(" ")
            if (not merged or ends_in_space) and text.startswith(" "):
                text = text[1:]
            if not text:
                continue
            if merged and merged[-1].same_format(run):
                last = merged.pop()
                merged.append(Run(last.text + text, run.bold, run.italic, run.href))
            else:
                merged.append(Run(text, run.bold, run.italic, run.href))
    if merged and merged[-1].text.endswith(" "):
        last = merged.pop()
        if last.text.rstrip(" "):
            merged.append(Run(last.text.rstrip(" "), last.bold, last.italic, last.href))
    return merged


def normalize(lines: list[list[Run]]) -> list[list[Run]]:
    """The one form of some lines: runs merged and trimmed, no empty lines at either end."""
    found = [_merge(line) for line in lines]
    while found and not found[0]:
        found.pop(0)
    while found and not found[-1]:
        found.pop()
    return found


def lines_from_html(html: str) -> Lines:
    """A block's HTML as lines of runs (see the module)."""
    reader = _Reader()
    reader.feed(str(html or ""))
    reader.close()
    return Lines(normalize(reader.lines), reader.lossy)


def _run_html(run: Run, bold: str, italic: str) -> str:
    text = escape(run.text, quote=False)
    if run.italic:
        text = f"<{italic}>{text}</{italic}>"
    if run.bold:
        text = f"<{bold}>{text}</{bold}>"
    return text


def to_html(lines: list[list[Run]], tags: tuple[str, str] | None = None) -> str:
    """Lines of runs as a block's HTML: ``<br>`` between lines, the marker as the highlight.

    ``tags`` are the bold and italic elements (:func:`preferred_tags`).
    """
    bold, italic = tags or preferred_tags()
    written: list[str] = []
    for line in normalize(lines):
        parts: list[str] = []
        index = 0
        while index < len(line):
            href = line[index].href
            group: list[Run] = []
            while index < len(line) and line[index].href == href:
                group.append(line[index])
                index += 1
            inner = "".join(_run_html(run, bold, italic) for run in group)
            parts.append(f'<a href="{escape(href, quote=True)}">{inner}</a>' if href else inner)
        written.append("".join(parts))
    return apply_highlight("<br>".join(written))


def canonical(html: str, tags: tuple[str, str] | None = None) -> str:
    """``html`` in the form review texts are compared in (see the module)."""
    return to_html(lines_from_html(html).lines, tags or preferred_tags(html))


def digest(value: str) -> str:
    """A short fingerprint of a text, to tell later whether it changed."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
