"""Experimental. The design folder a project keeps: ``<project>/design/``, copied from where
it was given.

``karni new --design`` and ``karni import design`` used to record the path
they were given, relative to the project. A design given from a temporary
folder (``/tmp/x``) left ``../../../../tmp/x`` in ``.karni/design.json`` and in
the content map, and a later import broke once that folder was gone. Now the
design is copied into the project's ``design/`` folder first, and the project
records ``design``: a re-import runs from the copy, and the copy is committed
with the project.

What is copied: every file of the folder, as it is, except the ``.git``,
``.hg``, ``.svn`` and ``node_modules`` folders (tools, not the design),
``.DS_Store`` and ``Thumbs.db``, and any file over :data:`MAX_FILE_BYTES`
(20 MB: a video or an archive, which a site does not serve from its
design). The report names what was left out. A file already in ``design/``
with the same bytes is not written again, and a file ``design/`` holds that
the new version no longer has is left there and named.

Nothing is copied when the folder given already is ``<project>/design``.

Override / escape hatch: ``--no-copy-design`` keeps the folder where it is
and records its absolute path, which stays right wherever the project moves.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

__all__ = ["DESIGN_DIR", "MAX_FILE_BYTES", "Copied", "copy_design", "design_label"]

#: Where a project keeps its design, relative to the project.
DESIGN_DIR: Final = "design"
#: A file larger than this is not copied (a video, an archive): 20 MB.
MAX_FILE_BYTES: Final = 20 * 1024 * 1024
#: Folders that hold tools or history, never the design.
_SKIP_DIRS: Final = frozenset({".git", ".hg", ".svn", "node_modules", "__pycache__"})
#: Files an operating system leaves behind.
_SKIP_FILES: Final = frozenset({".DS_Store", "Thumbs.db"})


@dataclass
class Copied:
    """What :func:`copy_design` did: the folder to read now, and the counts for the report."""

    folder: Path
    copied: int = 0
    unchanged: int = 0
    size: int = 0
    skipped_dirs: list[str] = field(default_factory=list)
    too_large: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)
    already_there: bool = False

    def lines(self) -> list[str]:
        """The report: one line, and one more for what was left out, if anything was."""
        if self.already_there:
            return [f"the design is the project's {DESIGN_DIR}/ already: nothing copied."]
        megabytes = self.size / (1024 * 1024)
        found = [
            (
                f"copied the design to {DESIGN_DIR}/: {self.copied} file(s) written, "
                f"{self.unchanged} unchanged, {megabytes:.1f} MB (re-import from there; "
                "--no-copy-design keeps it where it is)."
            )
        ]
        left: list[str] = []
        if self.skipped_dirs:
            left.append(", ".join(sorted(set(self.skipped_dirs))))
        if self.too_large:
            limit = (
                f"{MAX_FILE_BYTES // (1024 * 1024)} MB"
                if MAX_FILE_BYTES >= 1024 * 1024
                else f"{MAX_FILE_BYTES // 1024} KB"
            )
            names = ", ".join(self.too_large[:3])
            left.append(f"{len(self.too_large)} file(s) over {limit} ({names})")
        if left:
            found.append(f"  not copied: {'; '.join(left)}.")
        if self.stale:
            found.append(
                f"  {DESIGN_DIR}/ still holds {len(self.stale)} file(s) this version does not "
                f"({', '.join(self.stale[:3])}): remove them if they are gone for good."
            )
        return found


def _same(a: Path, b: Path) -> bool:
    if a.stat().st_size != b.stat().st_size:
        return False
    return a.read_bytes() == b.read_bytes()


def copy_design(source: Path, project: Path, *, dry_run: bool = False) -> Copied:
    """Copy the design folder ``source`` into ``project/design/`` (see the module docstring).

    With ``dry_run`` nothing is written, and the counts say what would be.
    """
    source = source.resolve()
    target = (project / DESIGN_DIR).resolve()
    if source == target:
        return Copied(target, already_there=True)
    if target.is_relative_to(source):
        raise ValueError(
            f"{source} holds the project itself: copy the design folder on its own, or pass "
            "--no-copy-design."
        )
    result = Copied(target)
    seen: set[str] = set()
    for root, dirs, files in os.walk(source):
        here = Path(root)
        kept = []
        for name in sorted(dirs):
            if name in _SKIP_DIRS:
                result.skipped_dirs.append(name)
            else:
                kept.append(name)
        dirs[:] = kept
        for name in sorted(files):
            if name in _SKIP_FILES:
                continue
            file = here / name
            if not file.is_file():
                continue
            rel = file.relative_to(source).as_posix()
            size = file.stat().st_size
            if size > MAX_FILE_BYTES:
                result.too_large.append(rel)
                continue
            seen.add(rel)
            result.size += size
            out = target / rel
            if out.is_file() and _same(file, out):
                result.unchanged += 1
                continue
            result.copied += 1
            if not dry_run:
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, out)
    if target.is_dir():
        for file in sorted(target.rglob("*")):
            rel = file.relative_to(target).as_posix()
            parts = file.relative_to(target).parts
            if (
                file.is_file()
                and rel not in seen
                and file.name not in _SKIP_FILES
                and not any(part in _SKIP_DIRS for part in parts)
            ):
                result.stale.append(rel)
    return result


def design_label(folder: Path, project: Path) -> str:
    """What a project records for its design folder: ``design`` (any path inside the
    project, relative to it) or, for a folder outside the project, its absolute path."""
    folder = folder.resolve()
    project = project.resolve()
    if folder.is_relative_to(project):
        return folder.relative_to(project).as_posix() or "."
    return folder.as_posix()
