"""Experimental. The content review loop: every block out to a file a client edits, and back.

``manage.py karni_site_content_export`` (``karni content export --docx`` or
``--md``) writes the file, ``manage.py karni_site_content_import``
(``karni content import FILE --dry-run``) reads it back. See
:mod:`karni_site.review.content` for the comparison, :mod:`karni_site.review.docx`
for how a block's key travels through a word processor, and
:mod:`karni_site.review.markdown` for the Markdown form.
"""

from __future__ import annotations

from karni_site.review.content import apply_import, export_document, plan_import, render_plan
from karni_site.review.document import ReadFile, ReviewFileError
from karni_site.review.docx import read_docx, write_docx
from karni_site.review.markdown import read_markdown, write_markdown

__all__ = [
    "ReviewFileError",
    "apply_import",
    "export_document",
    "plan_import",
    "read_docx",
    "read_file",
    "read_markdown",
    "render_plan",
    "write_docx",
    "write_markdown",
]


def read_file(name: str, data: bytes, known: set[str] | frozenset[str] = frozenset()) -> ReadFile:
    """A review file by its name: ``.docx`` (or a zip's first bytes) or Markdown (``.md``)."""
    if name.lower().endswith(".docx") or data[:4] == b"PK\x03\x04":
        return read_docx(data, known)
    if name.lower().endswith((".md", ".markdown", ".txt")):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ReviewFileError("the Markdown file is not UTF-8 text") from exc
        return read_markdown(text)
    raise ReviewFileError("a review file is a .docx or a .md file")
