"""Editable blocks at render time: what ``{% editable %}`` and ``{% editable_image %}`` show.

A block is looked up by key. Its page's blocks are one cache entry
(``karni_site:blocks:<page>``), read once per request, so a page with fifty
blocks costs one cache read. A key the database does not hold yet is
stored from the template's default on its first render. A block nobody
changed follows the template: when the template's default changes, the
stored default changes with it. A block someone changed keeps their text,
and a new template text waits beside it (``Block.newer_html``) for staff to
compare and take in the admin ("the design has newer text", ``SITE045``).

Rendering never fails because of the database: when it cannot be read, the
template's default is shown and the error logged (logger ``karni_site``).

Storing a default, and following a new one, is not anyone's edit, so it
leaves no change-history entry (:func:`karni.audit.capture.unrecorded`) and is
written as nobody (``current_user(None)``): a staff member who opens a page
stores its defaults, and that is neither their change nor one that waits for
a confirmation. A person's edit in the admin is recorded as every other save.

``role=`` on the tag is the template's word on who changes the block: it is
stored with the block and followed whenever the template changes it, edited
or not (:mod:`karni_site.guard`).

Preview: inside :func:`previewing` a text block shows the HTML it is given
instead of the stored text, so the admin renders a page with an unsaved
change and saves nothing (:mod:`karni_site.preview`). Each page a request
renders blocks for is remembered as where that page's blocks show
(:func:`seen_at`), so the preview knows which address to render.

Override / escape hatch: ``KARNI_SITE_SEED_ON_RENDER = False`` stores
nothing while a page renders (load blocks with ``karni load`` instead), and
``KARNI_SITE_CACHE`` / ``KARNI_SITE_CACHE_TIMEOUT`` choose the cache.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from html import escape
from typing import Any

from django.db import DatabaseError, IntegrityError, transaction
from karni.audit.capture import unrecorded
from karni.middleware import current_user

from karni_site import caching, conf
from karni_site.images import img_attributes, replace_image

__all__ = [
    "SEEDING",
    "Stored",
    "forget",
    "image",
    "load_page",
    "previewing",
    "seen_at",
    "text",
]

logger = logging.getLogger("karni_site")
_MEMO = "_karni_site_blocks"
#: Why storing a template's defaults leaves no change-history entry (karni_site's seeding).
SEEDING = "a template's default stored or followed: nobody's edit"


@dataclass(frozen=True)
class Stored:
    """What the cache keeps of one block."""

    kind: str
    html: str
    default_html: str
    image_url: str
    alt: str
    default_alt: str
    default_src: str
    #: The uploaded file's name in its storage: its smaller copies are found by it.
    image_name: str = ""
    #: The template's text when it changed after an edit (``Block.newer_html``).
    newer_html: str = ""
    #: The role the template keeps the block for (``role=``), ``""`` for none.
    role: str = ""

    @property
    def text_edited(self) -> bool:
        return self.html != self.default_html

    @property
    def alt_edited(self) -> bool:
        return self.alt != self.default_alt


_PREVIEW: ContextVar[dict[str, str] | None] = ContextVar("karni_site_preview", default=None)


@contextmanager
def previewing(texts: dict[str, str]) -> Iterator[None]:
    """Text blocks show these HTML values (by key) inside the block: nothing is stored."""
    token = _PREVIEW.set(dict(texts))
    try:
        yield
    finally:
        _PREVIEW.reset(token)


def seen_at(page: str) -> str | None:
    """The last address that showed ``page``'s blocks, ``None`` when none did yet."""
    found = caching.cache().get(caching.key("seen", page))
    return str(found) if found else None


def _remember(page: str, request: Any) -> None:
    """Keep the address of a page view that shows ``page``'s blocks (one cache write)."""
    path = getattr(request, "path", None)
    if getattr(request, "method", None) != "GET" or not isinstance(path, str):
        return
    if _PREVIEW.get() is not None or path.startswith(_admin_prefix()):
        return
    caching.cache().set(caching.key("seen", page), path, None)


def _admin_prefix() -> str:
    from django.urls import NoReverseMatch, reverse

    try:
        return reverse("admin:index")
    except NoReverseMatch:
        return "/admin/"


def _page_key(page: str) -> str:
    return caching.key("blocks", page)


def _stored(block: Any) -> Stored:
    try:
        url = block.image.url if block.image else ""
    except ValueError:
        url = ""
    return Stored(
        kind=block.kind,
        html=block.html,
        default_html=block.default_html,
        image_url=url,
        alt=block.alt,
        default_alt=block.default_alt,
        default_src=block.default_src,
        image_name=str(block.image.name or "") if block.image else "",
        newer_html=block.newer_html,
        role=block.role,
    )


def load_page(page: str) -> dict[str, Stored]:
    """Every block of ``page`` by key, from the cache or one query."""
    store = caching.cache()
    found: dict[str, Stored] | None = store.get(_page_key(page))
    if found is None:
        from karni_site.models import Block

        found = {block.key: _stored(block) for block in Block.objects.filter(page=page)}
        store.set(_page_key(page), found, caching.timeout())
    return found


def forget(page: str) -> None:
    """Drop ``page``'s cached blocks (a block of it was saved or deleted)."""
    caching.cache().delete(_page_key(page))


def _blocks(page: str, request: Any) -> dict[str, Stored]:
    if request is None:
        return dict(load_page(page))
    memo: dict[str, dict[str, Stored]] | None = getattr(request, _MEMO, None)
    if memo is None:
        memo = {}
        try:
            setattr(request, _MEMO, memo)
        except AttributeError:
            return dict(load_page(page))
    if page not in memo:
        memo[page] = dict(load_page(page))
        _remember(page, request)
    return memo[page]


def _seeding() -> bool:
    return bool(conf.get("KARNI_SITE_SEED_ON_RENDER"))


def _create(key: str, page: str, position: int, **values: Any) -> Any:
    """Store a new block from the template's default. ``None`` when another request won.

    ``position`` is its place among the page's blocks: how many the page has already.
    """
    from karni_site.models import Block

    try:
        with transaction.atomic(), unrecorded(SEEDING), current_user(None):
            return Block.objects.create(key=key, position=position, **values)
    except IntegrityError:
        return None


def _follow(key: str, **values: Any) -> Any:
    """The template's default changed and nobody edited the block: store the new default."""
    from karni_site.models import Block

    block = Block.objects.filter(key=key).first()
    if block is None:
        return None
    for name, value in values.items():
        setattr(block, name, value)
    with unrecorded(SEEDING), current_user(None):
        block.save(update_fields=[*values, "updated_at"])
    return block


def _newer(stored: Stored, default: str) -> dict[str, str] | None:
    """What an edited block stores when the template's text is ``default``, or ``None``.

    The edit stays. A template text other than the one the edit was made on
    waits in ``newer_html`` (the admin's "the design has newer text"); the
    template back at that text clears it; an edit that equals the template's
    new text makes the block follow the template again.
    """
    if default == stored.default_html:
        return {"newer_html": ""} if stored.newer_html else None
    if default == stored.html:
        return {"default_html": default, "newer_html": ""}
    if default != stored.newer_html:
        return {"newer_html": default}
    return None


def _follow_role(key: str, stored: Stored, role: str, blocks: dict[str, Stored]) -> Stored:
    """The template names another role for the block (or none): store it, edited or not."""
    if stored.role == role or not _seeding():
        return stored
    followed = _follow(key, role=role)
    if followed is None:
        return stored
    blocks[key] = _stored(followed)
    return blocks[key]


def text(key: str, default: str, request: Any = None, *, role: str = "") -> str:
    """The HTML a text block shows: the edited text, else the template's ``default``.

    ``role`` is the tag's ``role=``: the role the template keeps the block for.
    """
    from karni_site.models import Block

    preview = _PREVIEW.get()
    if preview is not None and key in preview:
        return preview[key]
    page = Block.page_of(key)
    try:
        blocks = _blocks(page, request)
        stored = blocks.get(key)
        if stored is None:
            if _seeding():
                created = _create(
                    key,
                    page,
                    len(blocks),
                    kind=Block.Kind.TEXT,
                    html=default,
                    default_html=default,
                    role=role,
                )
                if created is not None:
                    blocks[key] = _stored(created)
            return default
        if stored.kind != Block.Kind.TEXT:
            logger.warning("karni_site: block %s is an image, used as text", key)
            return default
        stored = _follow_role(key, stored, role, blocks)
        if not stored.text_edited:
            if default != stored.default_html and _seeding():
                followed = _follow(key, html=default, default_html=default, newer_html="")
                if followed is not None:
                    blocks[key] = _stored(followed)
            return default
        newer = _newer(stored, default)
        if newer is not None and _seeding():
            followed = _follow(key, **newer)
            if followed is not None:
                blocks[key] = _stored(followed)
                if not followed.edited:
                    return default
        return stored.html
    except DatabaseError:
        logger.exception("karni_site: block %s could not be read, the default is shown", key)
        return default


def image(key: str, default: str, request: Any = None, *, url: bool = False, role: str = "") -> str:
    """The design's image markup (or bare address, ``url=True``) with the uploaded picture.

    ``role`` is the tag's ``role=``, as for :func:`text`.
    """
    from karni_site.models import Block

    page = Block.page_of(key)
    if url:
        src, alt = default.strip(), ""
    else:
        attrs = img_attributes(default)
        src, alt = attrs.get("src", ""), attrs.get("alt", "")
    try:
        blocks = _blocks(page, request)
        stored = blocks.get(key)
        if stored is None:
            if _seeding():
                created = _create(
                    key,
                    page,
                    len(blocks),
                    kind=Block.Kind.IMAGE,
                    alt=alt,
                    default_alt=alt,
                    default_src=src[:500],
                    role=role,
                )
                if created is not None:
                    blocks[key] = _stored(created)
            return default
        if stored.kind != Block.Kind.IMAGE:
            logger.warning("karni_site: block %s is text, used as an image", key)
            return default
        stored = _follow_role(key, stored, role, blocks)
        changes: dict[str, str] = {}
        if not stored.alt_edited and alt != stored.default_alt:
            changes.update(alt=alt, default_alt=alt)
        if src[:500] != stored.default_src:
            changes["default_src"] = src[:500]
        if changes and _seeding():
            followed = _follow(key, **changes)
            if followed is not None:
                stored = blocks[key] = _stored(followed)
        new_src = stored.image_url or None
        new_alt = stored.alt if stored.alt_edited else None
        if url:
            return escape(new_src) if new_src else default
        if new_src is None and new_alt is None:
            return default
        return replace_image(default, new_src, new_alt, _uploaded(stored, default))
    except DatabaseError:
        logger.exception("karni_site: block %s could not be read, the default is shown", key)
        return default


def _uploaded(stored: Stored, default: str) -> dict[str, str | None] | None:
    """The uploaded picture's srcset, sizes, width and height for the design's tag."""
    if not stored.image_url or not stored.image_name:
        return None
    from karni_site.models import Block
    from karni_site.renditions import Source, replacement

    storage = Block._meta.get_field("image").storage
    source = Source(stored.image_name, storage, "karni_site.Block.image", stored.image_url)
    return replacement(source, img_attributes(default))
