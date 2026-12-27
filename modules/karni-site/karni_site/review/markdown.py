"""A review file as Markdown: the same blocks as the ``.docx``, for an editor or a diff.

Each page is a ``##`` heading. Each block starts with a comment line that
holds its key, its kind and the digest of its exported text, and its text
follows, one line of the file per line of the block::

    ## Home

    <!-- block home.hero.title text 3f2a9c0d1e4b5a6c -->
    Fresh bread **every** morning, and [our cakes](/cakes/)

    <!-- block home.hero.image image 9b1c... picture="hero.jpg" -->
    Picture: hero.jpg
    Alt text: A baker at the oven

Bold is ``**words**``, italic ``*words*``, a link ``[words](address)`` and
the highlight its marker (``==words==``). A backslash keeps the next
character as typed (``\\*``). A line holding only a backslash is an empty
line inside a block. Comment lines are what tie the text to the site: keep
them. Text above the first block line is not read.
"""

from __future__ import annotations

import json
import re

from karni_site.review.document import (
    ALT_LABEL,
    IMAGE,
    PICTURE_LABEL,
    ReadBlock,
    ReadFile,
    Recorded,
    ReviewDocument,
    ReviewFileError,
)
from karni_site.review.inline import Run, normalize

__all__ = ["read_markdown", "write_markdown"]

_HEADER = "karni-content-review"
_BLOCK = re.compile(
    r"^<!--\s*block\s+(?P<key>\S+)\s+(?P<kind>text|image)(?:\s+(?P<base>[0-9a-f]+))?"
    r'(?:\s+picture=(?P<picture>"(?:[^"\\]|\\.)*"))?\s*-->\s*$'
)
_EXPORTED = re.compile(r"exported=(\S+)")
_SPECIAL = re.compile(r"([\\*\[\]<#`])")


def _escape(text: str) -> str:
    return _SPECIAL.sub(r"\\\1", text)


def _href(value: str) -> str:
    return value.replace(" ", "%20").replace("(", "%28").replace(")", "%29")


def _line(runs: list[Run]) -> str:
    parts: list[str] = []
    for run in runs:
        text = _escape(run.text)
        if run.italic:
            text = f"*{text}*"
        if run.bold:
            text = f"**{text}**"
        if run.href:
            text = f"[{text}]({_href(run.href)})"
        parts.append(text)
    written = "".join(parts)
    return written if written else "\\"


def write_markdown(document: ReviewDocument) -> str:
    """``document`` as Markdown (see the module)."""
    out = [f"# {document.title}", "", f"<!-- {_HEADER} exported={document.exported} -->"]
    out.extend(f"<!-- {line} -->" for line in document.intro)
    for page in document.pages:
        out += ["", f"## {page.title}"]
        for block in page.blocks:
            picture = f" picture={json.dumps(block.picture)}" if block.kind == IMAGE else ""
            out += ["", f"<!-- block {block.key} {block.kind} {block.base}{picture} -->"]
            if block.kind == IMAGE:
                out += [f"{PICTURE_LABEL} {block.picture}", f"{ALT_LABEL} {block.alt}"]
            else:
                out += [_line(line) for line in block.lines] or ["\\"]
    return "\n".join(out) + "\n"


def _inline(text: str) -> list[Run]:
    """One line of Markdown as runs: ``**``, ``*``, ``[text](address)`` and ``\\`` escapes."""
    runs: list[Run] = []
    bold = italic = False
    href = ""
    buffer = ""
    index = 0

    def flush() -> None:
        nonlocal buffer
        if buffer:
            runs.append(Run(buffer, bold, italic, href))
            buffer = ""

    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            buffer += text[index + 1]
            index += 2
            continue
        if text.startswith("**", index):
            flush()
            bold = not bold
            index += 2
            continue
        if char == "*":
            flush()
            italic = not italic
            index += 1
            continue
        if char == "[" and not href:
            close = _link_end(text, index)
            if close is not None:
                end, target = close
                flush()
                href = target
                inner = _inline(text[index + 1 : end])
                runs.extend(
                    Run(run.text, run.bold or bold, run.italic or italic, target) for run in inner
                )
                href = ""
                index = _after_link(text, end)
                continue
        buffer += char
        index += 1
    flush()
    return runs


def _link_end(text: str, start: int) -> tuple[int, str] | None:
    """Where ``[...]`` closes and the address in the ``(...)`` after it, or ``None``."""
    depth, index = 0, start
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                if text.startswith("(", index + 1):
                    close = text.find(")", index + 2)
                    if close != -1:
                        target = text[index + 2 : close].strip()
                        target = target.replace("%20", " ").replace("%28", "(").replace("%29", ")")
                        return index, target
                return None
        index += 1
    return None


def _after_link(text: str, end: int) -> int:
    return text.find(")", end + 2) + 1


def _picture_block(block: ReadBlock, lines: list[str]) -> None:
    for line in lines:
        text = " ".join(line.split())
        if text.startswith(PICTURE_LABEL):
            block.picture = text[len(PICTURE_LABEL) :].strip()
        elif text.startswith(ALT_LABEL):
            block.alt = text[len(ALT_LABEL) :].strip()
        elif text and text != "\\":
            block.notes.append(text)


def read_markdown(text: str) -> ReadFile:
    """The blocks of a Markdown review file (see the module)."""
    result = ReadFile()
    record: dict[str, Recorded] = {}
    current: tuple[ReadBlock, list[str]] | None = None
    seen_header = False

    def finish() -> None:
        if current is None:
            return
        block, lines = current
        while lines and not lines[-1].strip():
            lines.pop()
        if block.kind == IMAGE:
            _picture_block(block, lines)
        else:
            block.lines = normalize(
                [[] if line.strip() == "\\" else _inline(line.strip()) for line in lines]
            )
        result.blocks.append(block)

    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.rstrip()
        found = _BLOCK.match(line.strip())
        if found:
            finish()
            key, kind = found.group("key"), found.group("kind")
            current = (ReadBlock(key, kind), [])
            if found.group("base"):
                picture = json.loads(found.group("picture")) if found.group("picture") else ""
                record[key] = Recorded(kind, found.group("base"), picture)
            continue
        stripped = line.strip()
        if stripped.startswith("<!--") and stripped.endswith("-->"):
            if _HEADER in stripped:
                seen_header = True
                exported = _EXPORTED.search(stripped)
                result.exported = exported.group(1) if exported else ""
            continue
        if stripped.startswith("#") and not stripped.startswith("\\#"):
            finish()
            current = None
            continue
        if current is not None:
            if stripped or current[1]:
                current[1].append(line)
        elif stripped and seen_header:
            result.notes.append(stripped)
    finish()
    if not result.blocks and not seen_header:
        raise ReviewFileError("the file has no block lines (<!-- block KEY ... -->)")
    result.record = record or None
    return result
