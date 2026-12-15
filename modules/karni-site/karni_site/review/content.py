"""The site's blocks out to a review file, and the reviewed file back as a change per block.

:func:`export_document` collects every block a page shows (orphans left out,
:mod:`karni_site.orphans`), page by page in :func:`page_order`, each page's
blocks in the order the page shows them. :func:`plan_import` compares a read
file (:class:`~karni_site.review.document.ReadFile`) with the site:

* a block counts as changed by the reviewer when the file's text differs
  from the text the export gave it (the record's digest). Without a record
  (a tool dropped it) it is compared with the site's text, and the plan
  says so (``SITE044``);
* a block changed in the file *and* on the site since the export is a
  conflict (``SITE042``): it is left alone unless ``force``;
* keys the file has and the site does not, and exported blocks the file no
  longer has, are listed (``SITE041``);
* a note beside a picture, text outside the boxes and comments are for a
  person (``SITE043``), never applied;
* a block whose HTML has markup the file cannot carry says so (``SITE046``).

:func:`apply_import` writes the plan in one transaction, as one change
batch named after the file, each block saved once: one history entry per
block, its page's cache cleared by the save. A text the reviewer set back to
the template's own text makes the block follow the template again.

Override / escape hatch: every function here is importable. Call
:func:`export_document` with ``order=`` (a function from the pages' names to
their order) or ``pages=``, and :func:`plan_import` / :func:`apply_import`
from code of your own (a view that takes an upload, for example).
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from posixpath import basename
from typing import Any
from urllib.parse import urlsplit

from django.db import transaction

from karni_site.review.document import (
    IMAGE,
    TEXT,
    ExportBlock,
    ExportPage,
    ReadFile,
    ReviewDocument,
)
from karni_site.review.inline import (
    canonical,
    digest,
    lines_from_html,
    preferred_tags,
    to_html,
)

__all__ = [
    "Change",
    "Plan",
    "apply_import",
    "diff_parts",
    "export_document",
    "page_order",
    "page_title",
    "plan_import",
]

UNREADABLE, KEYS, CONFLICT, PERSON, NO_RECORD, NEWER, LOSSY = (
    "SITE040",
    "SITE041",
    "SITE042",
    "SITE043",
    "SITE044",
    "SITE045",
    "SITE046",
)


def page_title(page: str) -> str:
    """A page's name as a heading: ``get_involved`` reads "Get involved"."""
    words = re.sub(r"[_\-]+", " ", page).strip()
    return words[:1].upper() + words[1:] if words else page


def page_order(blocks: Iterable[Any]) -> list[str]:
    """The pages, in the order their first block was stored.

    Pages store their blocks on their first render, and ``karni_site_seed``
    renders the home page first and then follows the site's links, so this is
    the order a visitor meets the pages. Blocks loaded from a file follow the
    file's order.
    """
    first: dict[str, Any] = {}
    for block in blocks:
        known = first.get(block.page)
        if known is None or block.created_at < known:
            first[block.page] = block.created_at
    return sorted(first, key=lambda page: (first[page], page))


def picture_name(block: Any) -> str:
    """The file name of the picture a block shows: the upload's, else the design's."""
    if block.image:
        return basename(str(block.image.name))
    return basename(urlsplit(block.default_src or "").path) or block.default_src or ""


def _live_blocks(pages: Iterable[str] | None = None) -> list[Any]:
    from karni_site.models import Block
    from karni_site.orphans import classify

    queryset = Block.objects.order_by("page", "position", "key")
    if pages:
        queryset = queryset.filter(page__in=list(pages))
    rows = list(queryset)
    statuses = classify(row.key for row in rows)
    return [row for row in rows if statuses.get(row.key) is not False]


def _intro() -> list[str]:
    from karni_site.sanitize import highlight

    mark = highlight()
    lines = [
        "Change the text inside the boxes. Each box is one piece of a page, and the grey line "
        "above it says which.",
        "Bold, italic and links are kept. Other formatting is not.",
    ]
    if mark.marker and mark.tag:
        lines.append(
            f"Put {mark.marker} around words to highlight them: {mark.marker}words{mark.marker}."
        )
    lines += [
        "To change a picture, paste the new picture into its box, or write what you want "
        "under it. The alt text says what the picture shows, for people who cannot see it.",
        "Comments and text outside the boxes are read by a person. They change nothing.",
    ]
    return lines


def _site_name() -> str:
    from karni_site.sitesettings import settings_model

    try:
        row = settings_model()._default_manager.first()
    except Exception:  # noqa: BLE001 - a name is a nicety: no settings table, no name
        return ""
    return str(getattr(row, "name", "") or "")


def export_block(block: Any) -> ExportBlock:
    """One block as the file holds it, with the digest of its text."""
    if block.kind == IMAGE:
        return ExportBlock(
            block.key, IMAGE, picture=picture_name(block), alt=block.alt, base=digest(block.alt)
        )
    found = lines_from_html(block.html)
    return ExportBlock(block.key, TEXT, lines=found.lines, base=digest(canonical(block.html)))


def export_document(
    pages: Iterable[str] | None = None,
    *,
    order: Callable[[list[Any]], list[str]] = page_order,
    now: datetime | None = None,
) -> ReviewDocument:
    """Every block a page shows, page by page (see the module)."""
    rows = _live_blocks(pages)
    name = _site_name()
    document = ReviewDocument(
        title=f"{name}: the text of every page" if name else "The text of every page",
        exported=(now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        intro=_intro(),
    )
    by_page: dict[str, list[Any]] = {}
    for row in rows:
        by_page.setdefault(row.page, []).append(row)
    for page in order(rows):
        if page in by_page:
            document.pages.append(
                ExportPage(page, page_title(page), [export_block(b) for b in by_page[page]])
            )
    return document


# import


@dataclass
class Change:
    """What the file changes in one block."""

    key: str
    kind: str
    before: str = ""
    after: str = ""
    #: The new HTML of a text block.
    html: str | None = None
    #: The new alternative text of a picture.
    alt: str | None = None
    #: A new picture: ``(file name, bytes)``.
    image: tuple[str, bytes] | None = None
    #: The block's markup that the new text loses (SITE046).
    lossy: bool = False

    def word_diff(self) -> str:
        """The change as words: ``[-old-]{+new+}`` around what differs."""
        return word_diff(self.before, self.after)


@dataclass
class Plan:
    file: str
    changes: list[Change] = field(default_factory=list)
    conflicts: list[Change] = field(default_factory=list)
    unchanged: int = 0
    unknown: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    #: ``(key, note)``: for a person. ``key`` is ``""`` for text outside every block.
    notes: list[tuple[str, str]] = field(default_factory=list)
    has_record: bool = True
    forced: bool = False

    def to_dict(self) -> dict[str, Any]:
        def change(found: Change) -> dict[str, Any]:
            return {
                "key": found.key,
                "kind": found.kind,
                "before": found.before,
                "after": found.after,
                "picture": found.image[0] if found.image else None,
                "lossy": found.lossy,
            }

        return {
            "file": self.file,
            "changes": [change(found) for found in self.changes],
            "conflicts": [change(found) for found in self.conflicts],
            "unchanged": self.unchanged,
            "unknown": self.unknown,
            "missing": self.missing,
            "notes": [{"key": key, "note": note} for key, note in self.notes],
            "record": self.has_record,
        }


_WORD = re.compile(r"\s+|[^\s]+")


def diff_parts(before: str, after: str) -> list[tuple[str, str]]:
    """The words of both texts as ``(kind, text)``, kind ``"same"``, ``"old"`` or ``"new"``."""
    old, new = _WORD.findall(before), _WORD.findall(after)
    parts: list[tuple[str, str]] = []
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            parts.append(("same", "".join(old[i1:i2])))
            continue
        if i2 > i1:
            parts.append(("old", "".join(old[i1:i2])))
        if j2 > j1:
            parts.append(("new", "".join(new[j1:j2])))
    return parts


def word_diff(before: str, after: str) -> str:
    """``after`` with the words that differ from ``before`` marked ``[-old-]{+new+}``."""
    marks = {"same": ("", ""), "old": ("[-", "-]"), "new": ("{+", "+}")}
    return "".join(
        marks[kind][0] + text + marks[kind][1] for kind, text in diff_parts(before, after)
    )


class _LinkAttributes(HTMLParser):
    """The attributes of each link of a block, by address: kept when the reviewer kept the link."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: dict[str, list[tuple[str, str]]] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        names = {name: value or "" for name, value in attrs}
        href = names.pop("href", "")
        kept = [(name, value) for name, value in names.items() if name in ("title", "target")]
        if href and kept and href not in self.found:
            self.found[href] = kept


def keep_link_attributes(html: str, old_html: str) -> str:
    """``html`` with the ``title`` and ``target`` the old text's link to the same address had."""
    reader = _LinkAttributes()
    reader.feed(old_html or "")
    if not reader.found:
        return html
    from html import escape, unescape

    def add(match: re.Match[str]) -> str:
        extra = reader.found.get(unescape(match.group(1)))
        if not extra:
            return match.group(0)
        attrs = "".join(f' {name}="{escape(value, quote=True)}"' for name, value in extra)
        return f'<a href="{match.group(1)}"{attrs}>'

    return re.sub(r'<a href="([^"]*)">', add, html)


def _site_href(lines: list[list[Any]]) -> list[list[Any]]:
    """Links to the site's own address made relative, ``file:///x`` read back as ``/x``."""
    from django.conf import settings

    from karni_site.review.inline import Run

    origin = str(getattr(settings, "KARNI_SITE_URL", "") or "").rstrip("/")

    def fix(href: str) -> str:
        if href.startswith("file:///"):
            return "/" + href[len("file:///") :]
        if origin and (href == origin or href.startswith(origin + "/")):
            return href[len(origin) :] or "/"
        return href

    return [[Run(r.text, r.bold, r.italic, fix(r.href)) for r in line] for line in lines]


def _editing(html: str) -> str:
    from karni_site.sanitize import to_editing

    return to_editing(html)


def plan_import(read: ReadFile, file: str, *, force: bool = False) -> Plan:
    """What applying ``read`` would change on the site (see the module)."""
    from karni_site.models import Block

    plan = Plan(file, has_record=read.record is not None, forced=force)
    record = read.record or {}
    rows = {row.key: row for row in Block.objects.all()}
    seen: set[str] = set()
    for found in read.blocks:
        if found.key in seen:
            plan.notes.append((found.key, "the file has this block twice: the first is read"))
            continue
        seen.add(found.key)
        for note in found.notes:
            plan.notes.append((found.key, note))
        row = rows.get(found.key)
        if row is None:
            plan.unknown.append(found.key)
            continue
        if row.kind == IMAGE and found.kind == TEXT:
            # The picture's box holds only words: a note for a person ("use the team photo").
            text = "\n".join("".join(run.text for run in line) for line in found.lines).strip()
            if text:
                plan.notes.append((found.key, text))
            else:
                plan.unchanged += 1
            continue
        if row.kind != found.kind:
            what = "a picture" if row.kind == IMAGE else "text"
            plan.notes.append(
                (found.key, f"the site has {what} here and the file does not: it is not read")
            )
            continue
        recorded = record.get(found.key)
        base = recorded.base if recorded else ""
        if row.kind == IMAGE:
            _plan_picture(plan, row, found, recorded, force)
            continue
        tags = preferred_tags(row.html)
        new = to_html(_site_href(found.lines), tags)
        site = canonical(row.html, tags)
        changed_in_file = digest(new) != base if base else new != site
        if not changed_in_file or new == site:
            plan.unchanged += 1
            continue
        html = row.default_html if new == canonical(row.default_html, tags) else new
        change = Change(
            found.key,
            TEXT,
            before=_editing(site),
            after=_editing(new),
            html=keep_link_attributes(html, row.html) if html is new else html,
            lossy=lines_from_html(row.html).lossy,
        )
        if base and digest(site) != base and not force:
            plan.conflicts.append(change)
        else:
            plan.changes.append(change)
    if read.exported_keys is not None:
        plan.missing = [key for key in read.exported_keys if key not in seen and key in rows]
    else:
        pages = {Block.page_of(key) for key in seen}
        plan.missing = [
            key
            for key, row in sorted(rows.items(), key=lambda item: (item[1].page, item[1].position))
            if row.page in pages and key not in seen
        ]
    plan.notes.extend(("", note) for note in read.notes)
    return plan


def _plan_picture(plan: Plan, row: Any, found: Any, recorded: Any, force: bool) -> None:
    from django.core.exceptions import ValidationError
    from django.core.files.base import ContentFile

    from karni_site.images import validate_image

    current = picture_name(row)
    exported = recorded.picture if recorded else current
    site_changed = bool(recorded) and (
        current != recorded.picture or digest(row.alt) != recorded.base
    )
    change = Change(row.key, IMAGE, before=row.alt, after=row.alt)
    if found.alt is not None:
        alt = " ".join(found.alt.split())
        base = recorded.base if recorded else ""
        if (digest(alt) != base if base else alt != row.alt) and alt != row.alt:
            change.alt, change.after = alt, alt
    if found.image is not None:
        name, data = found.image
        try:
            validate_image(ContentFile(data, name=name))
        except ValidationError as exc:
            plan.notes.append(
                (row.key, f"the pasted picture is not used: {' '.join(exc.messages)}")
            )
        else:
            change.image = (name, data)
    elif found.picture is not None and found.picture != exported:
        plan.notes.append(
            (
                row.key,
                f'the picture\'s name was changed to "{found.picture}": upload that picture '
                "in the admin",
            )
        )
    if change.alt is None and change.image is None:
        plan.unchanged += 1
        return
    if site_changed and not force:
        plan.conflicts.append(change)
    else:
        plan.changes.append(change)


def apply_import(plan: Plan, *, actor: Any = None) -> int:
    """Write ``plan``'s changes: one transaction, one change batch, one save per block."""
    from django.core.files.base import ContentFile
    from karni.audit.capture import change_batch
    from karni.middleware import current_user

    from karni_site.models import Block

    if not plan.changes:
        return 0
    with (
        transaction.atomic(),
        current_user(actor),
        change_batch("content-review", basename(plan.file), {"file": plan.file}),
    ):
        for change in plan.changes:
            block = Block.objects.select_for_update().get(key=change.key)
            if change.html is not None:
                block.html = change.html
            if change.alt is not None:
                block.alt = change.alt
            if change.image is not None:
                name, data = change.image
                block.image.save(name, ContentFile(data), save=False)
            block.save()
    return len(plan.changes)


def _shown(keys: list[str], limit: int = 8) -> str:
    return ", ".join(keys[:limit]) + (f" and {len(keys) - limit} more" if len(keys) > limit else "")


def _change_lines(change: Change, mark: str) -> list[str]:
    if change.kind == IMAGE:
        parts = []
        if change.alt is not None:
            parts.append(f"alt text: {word_diff(change.before, change.after)}")
        if change.image is not None:
            parts.append(f"new picture {change.image[0]}")
        return [f"{mark} {change.key}: {'; '.join(parts)}"]
    lossy = f" ({LOSSY}: its other markup is dropped)" if change.lossy else ""
    return [f"{mark} {change.key}{lossy}", f"  {change.word_diff()}".replace("\n", "\n  ")]


def render_plan(plan: Plan, *, dry_run: bool, applied: int = 0) -> str:
    """The plan as the command prints it: a summary line, then one entry per block."""
    people = len(plan.notes)
    summary = [f"{len(plan.changes)} to change", f"{plan.unchanged} unchanged"]
    if plan.conflicts:
        summary.append(f"{len(plan.conflicts)} changed on the site too")
    if people:
        summary.append(f"{people} for a person")
    lines = [f"content import {basename(plan.file)}: {', '.join(summary)}."]
    for change in plan.changes:
        lines += _change_lines(change, "~")
    for change in plan.conflicts:
        lines += _change_lines(change, f"! {CONFLICT}")
    if plan.conflicts:
        lines.append(
            f"{CONFLICT}: the blocks marked ! changed on the site after the export, so the file "
            "would undo that edit. They are left alone. Compare them in the admin, or run again "
            "with --force to take the file's text."
        )
    for key, note in plan.notes:
        lines.append(f"? {PERSON} {key or '(outside the boxes)'}: {note}")
    if plan.unknown or plan.missing:
        parts = []
        if plan.unknown:
            parts.append(f"the site has no block {_shown(plan.unknown)} (not read)")
        if plan.missing:
            parts.append(f"the file no longer has {_shown(plan.missing)} (left as they are)")
        lines.append(f"{KEYS}: " + "; ".join(parts) + ".")
    if not plan.has_record:
        lines.append(
            f"{NO_RECORD}: the file lost the record of the export, so a text that differs from "
            "the site counts as the reviewer's, even where the site changed after the export."
        )
    if dry_run:
        lines.append("Dry run: nothing written. Run it without --dry-run to apply the changes.")
    elif plan.changes:
        lines.append(f"Applied {applied} change(s), one history entry each.")
    return "\n".join(lines)
