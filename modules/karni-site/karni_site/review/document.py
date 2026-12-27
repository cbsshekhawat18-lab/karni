"""What a review file holds, written and read: pages of blocks, and the record of the export.

The writers (:mod:`karni_site.review.docx`, :mod:`karni_site.review.markdown`)
take a :class:`ReviewDocument` and the readers give a :class:`ReadFile`. Both
formats carry the same things:

* a heading per page, then each block of the page in the order the page
  shows them, with its key;
* a text block as lines of runs (:mod:`karni_site.review.inline`);
* a picture as its file name and its alternative text, on two labelled lines
  (:data:`PICTURE_LABEL`, :data:`ALT_LABEL`);
* the record of the export: per key, a digest of the text the file was
  given, so the import tells the reviewer's change from a change made on the
  site since (``SITE042``).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from karni_site.review.inline import Run

__all__ = [
    "ALT_LABEL",
    "PICTURE_LABEL",
    "ExportBlock",
    "ExportPage",
    "ReadBlock",
    "ReadFile",
    "Recorded",
    "ReviewDocument",
    "ReviewFileError",
]

PICTURE_LABEL = "Picture:"
ALT_LABEL = "Alt text:"
#: The kinds of block a file holds.
TEXT, IMAGE = "text", "image"


class ReviewFileError(Exception):
    """The file is not a review file Karni can read (``SITE040``)."""


@dataclass(frozen=True)
class Recorded:
    """What the export gave a block: its kind, the digest of its text, its picture's name."""

    kind: str
    base: str
    picture: str = ""


@dataclass
class ExportBlock:
    key: str
    kind: str
    lines: list[list[Run]] = field(default_factory=list)
    picture: str = ""
    alt: str = ""
    base: str = ""

    def recorded(self) -> Recorded:
        return Recorded(self.kind, self.base, self.picture)


@dataclass
class ExportPage:
    name: str
    title: str
    blocks: list[ExportBlock] = field(default_factory=list)


@dataclass
class ReviewDocument:
    title: str
    exported: str
    intro: list[str]
    pages: list[ExportPage] = field(default_factory=list)

    def blocks(self) -> list[ExportBlock]:
        return [block for page in self.pages for block in page.blocks]


@dataclass
class ReadBlock:
    """One block as the file has it now."""

    key: str
    kind: str = TEXT
    lines: list[list[Run]] = field(default_factory=list)
    picture: str | None = None
    alt: str | None = None
    #: A picture pasted into the block: ``(file name, bytes)``.
    image: tuple[str, bytes] | None = None
    #: What a person reads: text beside a picture, a comment.
    notes: list[str] = field(default_factory=list)


@dataclass
class ReadFile:
    blocks: list[ReadBlock] = field(default_factory=list)
    #: Text outside every block, and comments on it.
    notes: list[str] = field(default_factory=list)
    #: The export's record by key, or ``None`` when the file lost it.
    record: dict[str, Recorded] | None = None
    #: Every key the export wrote, when the file keeps that list apart from its blocks.
    exported_keys: list[str] | None = None
    exported: str = ""
